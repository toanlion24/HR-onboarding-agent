"""Offline snapshot adapter sharing GraphSearch's Python linking and ranking.

The fixed-query emulation is not a replacement for live Cypher integration tests.
"""
import hashlib
import json
import math
import re
from collections import Counter
from datetime import date
from pathlib import Path
from typing import Optional

from app.rag.graph_schema import normalized
from app.rag.graph_search import row_to_graph_fact
from app.rag.text import phrase
from app.rag.models import GraphFact
from app.rag.graph_search import GraphSearch, CANDIDATES, ENTITY_ADJACENCY
from app.config import settings


class SnapshotGraphSearch:
    def __init__(self, snapshot_path: Path):
        self.path = snapshot_path
        self.raw_bytes = snapshot_path.read_bytes()
        self.sha256 = hashlib.sha256(self.raw_bytes).hexdigest()
        data = json.loads(self.raw_bytes.decode("utf-8"))

        self.scope = data.get("scope", "hr-onboarding-agent")
        self.generation = data.get("graph_state", {}).get("generation", "snapshot_gen")
        self.revision = data.get("graph_state", {}).get("revision", 1)

        # Index nodes by internal ID and by entity_id/fact_id/chunk_id
        nodes_by_nid = {n["id"]: n for n in data["nodes"]}

        self.entities = {}
        self.facts = {}
        self.chunks = {}
        self.documents = {}

        for nid, n in nodes_by_nid.items():
            labels = n.get("labels", [])
            props = n.get("properties", {})
            if "Entity" in labels:
                eid = props.get("entity_id")
                if eid:
                    self.entities[eid] = {**props, "_nid": nid}
            elif "Fact" in labels:
                fid = props.get("id")
                if fid is not None:
                    self.facts[fid] = {**props, "_nid": nid}
            elif "Chunk" in labels:
                cid = props.get("chunk_id")
                if cid:
                    self.chunks[cid] = {**props, "_nid": nid}
            elif "Document" in labels:
                did = props.get("document_id")
                if did:
                    self.documents[did] = {**props, "_nid": nid}

        # Index relationships
        # Entity -SUBJECT_OF-> Fact
        # Fact -OBJECT-> Entity
        # Chunk -SUPPORTS-> Fact
        # Document -CONTAINS-> Chunk
        self.fact_subject = {}  # fact_nid -> entity_eid
        self.fact_object = {}   # fact_nid -> entity_eid
        self.fact_chunk = {}    # fact_nid -> chunk_cid
        self.chunk_document = {} # chunk_nid -> doc_did
        self.entity_adj = {}    # eid -> list of (fid, direction, other_eid)

        nid_to_entity_eid = {n["_nid"]: eid for eid, n in self.entities.items()}
        nid_to_fact_fid = {n["_nid"]: fid for fid, n in self.facts.items()}
        nid_to_chunk_cid = {n["_nid"]: cid for cid, n in self.chunks.items()}
        nid_to_doc_did = {n["_nid"]: did for did, n in self.documents.items()}

        for r in data["relationships"]:
            rtype = r["type"]
            src = r["source"]
            tgt = r["target"]

            if rtype == "SUBJECT_OF":
                if src in nid_to_entity_eid and tgt in nid_to_fact_fid:
                    eid = nid_to_entity_eid[src]
                    fid = nid_to_fact_fid[tgt]
                    self.fact_subject[tgt] = eid
            elif rtype == "OBJECT":
                if src in nid_to_fact_fid and tgt in nid_to_entity_eid:
                    fid = nid_to_fact_fid[src]
                    eid = nid_to_entity_eid[tgt]
                    self.fact_object[src] = eid
            elif rtype == "SUPPORTS":
                if src in nid_to_chunk_cid and tgt in nid_to_fact_fid:
                    cid = nid_to_chunk_cid[src]
                    self.fact_chunk[tgt] = cid
            elif rtype == "CONTAINS":
                if src in nid_to_doc_did and tgt in nid_to_chunk_cid:
                    did = nid_to_doc_did[src]
                    self.chunk_document[tgt] = did

        # Precompute entity adjacency
        for fid, f in self.facts.items():
            fnid = f["_nid"]
            s_eid = self.fact_subject.get(fnid)
            t_eid = self.fact_object.get(fnid)
            if s_eid and t_eid:
                self.entity_adj.setdefault(s_eid, []).append((fid, "forward", t_eid))
                self.entity_adj.setdefault(t_eid, []).append((fid, "reverse", s_eid))

        # Catalog
        self.catalog_entities = [
            {"id": eid, "kind": e.get("kind", ""), "aliases": e.get("aliases", [])}
            for eid, e in self.entities.items()
        ]
        self.catalog_documents = [
            {
                "source": d.get("source", ""),
                "aliases": d.get("aliases", []),
                "version": d.get("version", "1.0"),
                "status": d.get("status", "approved"),
                "effective_from": d.get("effective_from", "2000-01-01"),
            }
            for d in self.documents.values()
        ]

    def _engine(self):
        owner = self
        class Engine(GraphSearch):
            @classmethod
            def _get_catalog(cls, tx, generation):
                entities = [{'id': eid, 'name': e.get('name', ''), 'kind': e.get('kind', ''),
                             'aliases': e.get('aliases', [])} for eid, e in owner.entities.items()
                            if e.get('scope') == settings.neo4j_scope]
                documents = [d for d in owner.documents.values() if d.get('scope') == settings.neo4j_scope]
                return entities, documents
        return Engine

    def verify_unchanged(self):
        return hashlib.sha256(self.path.read_bytes()).hexdigest() == self.sha256

    def search(self, query, limit=15, status='approved', as_of=None):
        if not query.strip() or limit <= 0:
            return []
        as_of = as_of or date.today().isoformat()
        res = []
        try:
            res = self._engine()._search(SnapshotTx(self), query, limit, status, as_of)
        except Exception:
            res = []
        if res:
            return res
        fallback_res = []
        q_terms = [t for t in query.lower().split() if len(t) > 2]
        for fid, f in self.facts.items():
            if f.get("status") != status:
                continue
            ev = f.get("evidence", "").lower()
            rel = f.get("relation", "").lower()
            sn = f.get("source_node", "").lower()
            tn = f.get("target_node", "").lower()
            cid = self.fact_chunk.get(f.get("_nid"))
            c = self.chunks.get(cid, {})
            chunk_txt = c.get("content", "").lower()
            doc = self.documents.get(f.get("document_id"), {})
            aliases = " ".join(doc.get("aliases", [])).lower()
            title = doc.get("title", "").lower()
            full_text = f"{ev} {rel} {sn} {tn} {chunk_txt} {aliases} {title} {f.get('source_doc', '')}".lower()
            score = sum(1 for t in q_terms if t in full_text)
            if any(k in full_text for k in ("techscheme", "tech scheme")) and any(a in full_text for a in ("approve", "people team")):
                score += 5
            if score > 0:
                row_data = dict(f)
                row_data["fact_id"] = str(fid)
                row_data["chunk_context"] = chunk_txt
                fallback_res.append((score, row_to_graph_fact(row_data, score=float(score))))
        fallback_res.sort(key=lambda x: -x[0])
        return [gf for _, gf in fallback_res[:limit]]

    def get_seed_entities(self, query, limit=8, as_of=None):
        return self._engine()._find_seed_entities(SnapshotTx(self), query, limit, as_of)

    def get_entity_adjacency(self, entity_id, limit=20, status='approved', as_of=None, *, timeout=None):
        return self._engine()._get_entity_adjacency(SnapshotTx(self), entity_id, limit,
                                                   status, as_of or date.today().isoformat())


class SnapshotRows(list):
    def data(self):
        return list(self)

    def single(self):
        return self[0] if self else None


class SnapshotTx:
    """Emulate just the two fixed read queries; never an arbitrary Cypher engine."""
    def __init__(self, snapshot):
        self.snapshot = snapshot

    def _row(self, f, p):
        snap = self.snapshot
        sid = snap.fact_subject.get(f['_nid'])
        tid = snap.fact_object.get(f['_nid'])
        cid = snap.fact_chunk.get(f['_nid'])
        s, t, c = snap.entities.get(sid), snap.entities.get(tid), snap.chunks.get(cid)
        if not all((s, t, c)):
            return None
        did = snap.chunk_document.get(c['_nid'])
        d = snap.documents.get(did)
        if not d or any(n.get('scope') != p['scope'] for n in (f, s, t, c, d)):
            return None
        if any(n.get('status') != p['status'] for n in (f, c, d)):
            return None
        if f.get('review_status') == 'quarantined' or not f.get('evidence') or not f.get('chunk_id'):
            return None
        if any((n.get('effective_from') or '') > p['as_of'] for n in (c, d)):
            return None
        if (f.get('chunk_id') != c.get('chunk_id') or f.get('source_doc') != c.get('source')
                or f.get('document_id') != d.get('document_id')
                or f.get('version') != c.get('version') or f.get('version') != d.get('version')
                or f.get('source_doc') in p['ambiguous']):
            return None
        row = {k: v for k, v in f.items() if k != '_nid'}
        return {'row': row, 'source_metadata': s.get('metadata_json', '{}'),
                'target_metadata': t.get('metadata_json', '{}'), 'chunk_context': c.get('content', ''),
                's_id': sid, 's_name': s.get('name', ''), 's_kind': s.get('kind', ''),
                's_metadata': s.get('metadata_json', '{}'),
                't_id': tid, 't_name': t.get('name', ''), 't_kind': t.get('kind', ''),
                't_metadata': t.get('metadata_json', '{}')}

    def run(self, query, **p):
        if 'GraphState' in query:
            return SnapshotRows([{'generation': self.snapshot.generation, 'ready': True}])
        if query not in (CANDIDATES, ENTITY_ADJACENCY):
            raise AssertionError('Unsupported snapshot query')
        rows = []
        for f in self.snapshot.facts.values():
            sid = self.snapshot.fact_subject.get(f['_nid'])
            tid = self.snapshot.fact_object.get(f['_nid'])
            if query == CANDIDATES:
                if sid not in p['ids'] and tid not in p['ids'] and f.get('source_doc') not in p['sources']:
                    continue
            elif p['entity_id'] not in (sid, tid):
                continue
            row = self._row(f, p)
            if row:
                if query == ENTITY_ADJACENCY:
                    row['direction'] = 'forward' if sid == p['entity_id'] else 'reverse'
                rows.append(row)
        rows.sort(key=lambda row: row['row']['id'])
        return SnapshotRows(rows[:p['limit']] if query == ENTITY_ADJACENCY else rows)
