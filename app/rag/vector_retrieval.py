"""Dense retrieval over source chunks, with no graph-based enrichment."""
from time import perf_counter

from ..config import settings
from .embeddings import get_embedding_backend
from .vector_index import VectorIndex


def pack_context(hits, max_chars):
    """Same context representation/budget for chunk and graph benchmark evidence.

    Preserve whole evidence passages: never cite text removed by truncation.
    Character budget is explicit; it is not advertised as a token budget.
    """
    blocks, sources, length = [], [], 0
    for hit in hits:
        number = len(sources) + 1
        block = (f'[{number}] {hit["title"]}\nSource: {hit["source"]}; {hit.get("citation", "")}\n'
                 f'Organization: {hit.get("organization", "")}; Country: {hit.get("country", "")}; '
                 f'Policy type: {hit.get("policy_type", "")}\nVerbatim evidence:\n{hit["content"]}')
        if length + len(block) + (2 if blocks else 0) > max_chars:
            continue
        length += len(block) + (2 if blocks else 0)
        blocks.append(block)
        sources.append({**hit, 'citation_id': number, 'evidence': hit['content']})
    return '\n\n'.join(blocks), sources


class VectorRetriever:
    def __init__(self, backend=None):
        self.backend = backend or get_embedding_backend()

    def retrieve(self, question, *, top_k=None, threshold=None, max_chars=None):
        started = perf_counter()
        # Validate content hashes on every request, including approval revocations.
        index = VectorIndex.load(self.backend)
        hits = index.search(question, self.backend,
            top_k if top_k is not None else settings.rag_top_k,
            threshold if threshold is not None else settings.rag_score_threshold)
        context, sources = pack_context(hits, max_chars or settings.rag_context_max_chars)
        return dict(context=context, sources=sources, hits=hits,
            trace=dict(strategy='dense_chunk', elapsed_ms=round((perf_counter()-started)*1000, 2),
                index_build=index.manifest['build_id'], corpus_sha256=index.manifest['corpus']['sha256'],
                model=index.manifest['model'], revision=index.manifest['revision'],
                candidate_count=len(hits), selected_count=len(sources), context_chars=len(context)))
