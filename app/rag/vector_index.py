"""Independent, immutable chunk index. Never reads or derives data from Neo4j."""
import hashlib
import json
import os
from datetime import date, datetime, timezone
from pathlib import Path
from time import perf_counter
from uuid import uuid4

import numpy as np

from ..config import settings
from .loaders import DocumentLoader
from .prompts import SUPPORTED_EXTENSIONS


class VectorIndexUnavailable(Exception):
    """Missing, stale, corrupt or incompatible index; rebuild explicitly."""


def sha256(data):
    return hashlib.sha256(data).hexdigest()


def corpus_snapshot(documents_dir):
    root = Path(documents_dir)
    files = sorted(p for p in root.rglob('*') if p.is_file() and
                   (p.suffix.lower() in SUPPORTED_EXTENSIONS or p.name == 'metadata.json'))
    hashes = {p.relative_to(root).as_posix(): sha256(p.read_bytes()) for p in files}
    return {'files': hashes, 'sha256': sha256(json.dumps(hashes, sort_keys=True).encode())}


def normalized_vectors(values):
    values = np.asarray(values, dtype=np.float32)
    if values.ndim != 2 or not np.isfinite(values).all():
        raise ValueError('Embedding vectors must be a finite matrix')
    norms = np.linalg.norm(values, axis=1, keepdims=True)
    if np.any(norms <= 1e-12):
        raise ValueError('Zero embedding vector')
    return values / norms


def collect_chunks(documents_dir, snapshot):
    root = Path(documents_dir)
    manifest_path = root / 'metadata.json'
    manifest = json.loads(manifest_path.read_text(encoding='utf-8-sig')) if manifest_path.exists() else {}
    chunks, skipped = [], []
    today = date.today().isoformat()
    for source, digest in snapshot['files'].items():
        path = root / source
        if path.suffix.lower() not in SUPPORTED_EXTENSIONS:
            continue
        metadata = DocumentLoader.metadata_for(source, manifest)
        if (metadata['status'] != 'approved' or
                (metadata.get('approval_sha256') and metadata['approval_sha256'] != digest) or
                (metadata.get('effective_from') and metadata['effective_from'] > today)):
            skipped.append(source)
            continue
        document = DocumentLoader.load_document(path, {source: metadata}, relative_source=source)
        document_id = sha256(source.encode())
        for index, chunk in enumerate(document.chunks):
            if not chunk.content.strip():
                continue
            # Hard character windows avoid silently embedding only the start of
            # oversized paragraphs returned by the existing loader.
            for offset in range(0, len(chunk.content), 1040):
                text = chunk.content[offset:offset + 1200]
                chunks.append(dict(document_id=document_id,
                    chunk_id=sha256(f'{source}:{digest}:{index}:{offset}'.encode()),
                    chunk_index=index, offset=offset, source=source, title=document.title,
                    citation=chunk.citation, content=text, source_sha256=digest, **metadata))
                if offset + 1200 >= len(chunk.content):
                    break
    return chunks, skipped


def fit_encoder_windows(chunks, backend):
    count = getattr(backend, 'passage_token_count', None)
    if count is None:
        return chunks
    fitted = []
    for chunk in chunks:
        text = chunk['content']
        if count(text) <= backend.max_tokens:
            fitted.append(chunk)
            continue
        offset = 0
        while offset < len(text):
            low, high = 1, len(text) - offset
            while low < high:
                mid = (low + high + 1) // 2
                if count(text[offset:offset + mid]) <= backend.max_tokens:
                    low = mid
                else:
                    high = mid - 1
            part = text[offset:offset + low]
            if count(part) > backend.max_tokens:
                raise ValueError('Encoder token limit is too small for a passage')
            fitted.append({**chunk, 'content': part, 'offset': chunk['offset'] + offset,
                'chunk_id': sha256(f'{chunk["chunk_id"]}:{offset}'.encode())})
            if offset + low >= len(text):
                break
            offset += max(1, low - min(160, low // 4))
    return fitted


class VectorIndex:
    def __init__(self, manifest, chunks, vectors):
        self.manifest, self.chunks, self.vectors = manifest, chunks, vectors

    @classmethod
    def build(cls, backend, documents_dir=None, index_dir=None):
        started = perf_counter()
        documents_dir = Path(documents_dir or settings.documents_dir)
        index_dir = Path(index_dir or settings.rag_index_dir)
        before = corpus_snapshot(documents_dir)
        chunks, skipped = collect_chunks(documents_dir, before)
        if not chunks:
            raise ValueError('No approved, effective chunks to index')
        chunks = fit_encoder_windows(chunks, backend)
        cached = {}
        try:
            previous = cls.load(backend, documents_dir, index_dir)
            cached = {c['content']: v for c, v in zip(previous.chunks, previous.vectors)}
        except VectorIndexUnavailable:
            pass
        missing = list(dict.fromkeys(c['content'] for c in chunks if c['content'] not in cached))
        if missing:
            cached.update(zip(missing, normalized_vectors(backend.encode_passages(missing))))
        vectors = normalized_vectors(np.stack([cached[c['content']] for c in chunks]))
        if vectors.shape != (len(chunks), backend.dimension):
            raise ValueError('Embedding shape does not match chunk count/model')
        if corpus_snapshot(documents_dir) != before:
            raise VectorIndexUnavailable('Corpus changed during build; index was not published')
        build_id = uuid4().hex
        folder = index_dir / build_id
        folder.mkdir(parents=True)
        chunks_bytes = json.dumps(chunks, ensure_ascii=False, sort_keys=True).encode('utf-8')
        (folder / 'chunks.json').write_bytes(chunks_bytes)
        np.save(folder / 'vectors.npy', vectors, allow_pickle=False)
        manifest = dict(format_version=1, build_id=build_id, corpus=before,
            model=backend.model_name, revision=backend.revision, dimension=backend.dimension,
            max_tokens=backend.max_tokens, chunking='loader+1200char-window-overlap160+encoder-limit-v2',
            embedded_new_passages=len(missing), reused_passages=len(chunks)-len(missing),
            chunk_count=len(chunks), document_count=len({c['source'] for c in chunks}),
            skipped_sources=skipped, created_at=datetime.now(timezone.utc).isoformat(),
            build_seconds=round(perf_counter()-started, 3),
            vector_bytes=(folder / 'vectors.npy').stat().st_size, chunks_bytes=len(chunks_bytes),
            chunks_sha256=sha256(chunks_bytes), vectors_sha256=sha256((folder / 'vectors.npy').read_bytes()))
        (folder / 'manifest.json').write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding='utf-8')
        # Readers see either the complete old build or the complete new one.
        pointer = index_dir / f'.current-{build_id}.tmp'
        pointer.write_text(build_id, encoding='ascii')
        os.replace(pointer, index_dir / 'current')
        return cls(manifest, chunks, vectors)

    @classmethod
    def load(cls, backend, documents_dir=None, index_dir=None):
        documents_dir = Path(documents_dir or settings.documents_dir)
        index_dir = Path(index_dir or settings.rag_index_dir)
        try:
            build_id = (index_dir / 'current').read_text(encoding='ascii').strip()
            if len(build_id) != 32 or any(c not in '0123456789abcdef' for c in build_id):
                raise ValueError('Invalid index pointer')
            folder = index_dir / build_id
            manifest = json.loads((folder / 'manifest.json').read_text(encoding='utf-8'))
            if (manifest['format_version'] != 1 or manifest['model'] != backend.model_name or
                    manifest['revision'] != backend.revision or manifest['dimension'] != backend.dimension or
                    manifest['max_tokens'] != backend.max_tokens):
                raise ValueError('Index model/configuration mismatch')
            if manifest['corpus'] != corpus_snapshot(documents_dir):
                raise ValueError('Corpus or approval metadata changed')
            chunks_bytes = (folder / 'chunks.json').read_bytes()
            vectors_bytes = (folder / 'vectors.npy').read_bytes()
            if sha256(chunks_bytes) != manifest['chunks_sha256'] or sha256(vectors_bytes) != manifest['vectors_sha256']:
                raise ValueError('Index checksum mismatch')
            chunks = json.loads(chunks_bytes)
            vectors = np.load(folder / 'vectors.npy', allow_pickle=False)
            if vectors.shape != (len(chunks), backend.dimension) or len(chunks) != manifest['chunk_count']:
                raise ValueError('Index shape mismatch')
            normalized_vectors(vectors)
            return cls(manifest, chunks, vectors)
        except (OSError, ValueError, KeyError, TypeError) as exc:
            raise VectorIndexUnavailable(f'RAG index unavailable: {exc}. Run python -m scripts.build_vector_index') from exc

    def search(self, query, backend, top_k, threshold):
        if not 1 <= top_k <= 100 or not -1 <= threshold <= 1:
            raise ValueError('Invalid search parameters')
        vector = normalized_vectors(backend.encode_queries([query]))[0]
        scores = self.vectors @ vector
        order = np.argsort(-scores, kind='stable')
        hits, seen = [], set()
        for i in order:
            if scores[i] < threshold:
                break
            chunk = self.chunks[int(i)]
            key = (chunk['source'], chunk['content'])
            if key in seen:
                continue
            seen.add(key)
            hits.append({**chunk, 'score': float(scores[i])})
            if len(hits) >= top_k:
                break
        return hits
