"""Semantic graph search facade and scoped Neo4j hydration helpers."""
import json
import re
import time
from datetime import date
from threading import RLock

from .aliases import aliases_for
from .graph_schema import ENTITY_TYPES, normalized
from .models import GraphFact
from .neo4j_store import Neo4jStore, GraphUnavailable
from ..config import settings

from .text import phrase, contains, terms, passage_terms, FOLDED_STOP


CANDIDATES = """
CALL () {
  UNWIND $ids AS identity
  MATCH (:HRGraphV2:Entity {scope:$scope,entity_id:identity})-[:SUBJECT_OF|OBJECT]-(f:HRGraphV2:Fact {scope:$scope})
  RETURN f
  UNION
  UNWIND $sources AS source
  MATCH (d:HRGraphV2:Document {scope:$scope,source:source})-[:CONTAINS]->(:Chunk)-[:SUPPORTS]->(f:HRGraphV2:Fact {scope:$scope})
  RETURN f
}
WITH DISTINCT f
MATCH (d:HRGraphV2:Document {scope:$scope})-[:CONTAINS]->(c:HRGraphV2:Chunk {scope:$scope})-[:SUPPORTS]->(f)
MATCH (s:HRGraphV2:Entity {scope:$scope})-[:SUBJECT_OF]->(f)-[:OBJECT]->(t:HRGraphV2:Entity {scope:$scope})
WHERE f.status=$status AND c.status=$status AND d.status=$status
  AND coalesce(f.review_status,'')<>'quarantined'
  AND coalesce(d.effective_from,'')<=$as_of AND coalesce(c.effective_from,'')<=$as_of
  AND coalesce(f.evidence,'')<>'' AND coalesce(f.chunk_id,'')<>''
  AND f.chunk_id=c.chunk_id AND f.source_doc=c.source AND f.version=c.version
  AND f.document_id=d.document_id AND f.version=d.version AND NOT f.source_doc IN $ambiguous
RETURN DISTINCT properties(f) AS row,s.metadata_json AS source_metadata,t.metadata_json AS target_metadata,c.content AS chunk_context
ORDER BY row.id
"""


ENTITY_ADJACENCY = """
CALL () {
  MATCH (e:HRGraphV2:Entity {scope:$scope, entity_id:$entity_id})-[:SUBJECT_OF]->(f:HRGraphV2:Fact {scope:$scope})
  RETURN f, 'forward' AS direction
  UNION
  MATCH (e:HRGraphV2:Entity {scope:$scope, entity_id:$entity_id})<-[:OBJECT]-(f:HRGraphV2:Fact {scope:$scope})
  RETURN f, 'reverse' AS direction
}
WITH DISTINCT f, direction
MATCH (d:HRGraphV2:Document {scope:$scope})-[:CONTAINS]->(c:HRGraphV2:Chunk {scope:$scope})-[:SUPPORTS]->(f)
MATCH (s:HRGraphV2:Entity {scope:$scope})-[:SUBJECT_OF]->(f)-[:OBJECT]->(t:HRGraphV2:Entity {scope:$scope})
WHERE f.status=$status AND c.status=$status AND d.status=$status
  AND coalesce(f.review_status,'')<>'quarantined'
  AND coalesce(d.effective_from,'')<=$as_of AND coalesce(c.effective_from,'')<=$as_of
  AND coalesce(f.evidence,'')<>'' AND coalesce(f.chunk_id,'')<>''
  AND f.chunk_id=c.chunk_id AND f.source_doc=c.source AND f.version=c.version
  AND f.document_id=d.document_id AND f.version=d.version AND NOT f.source_doc IN $ambiguous
RETURN properties(f) AS row,
       s.entity_id AS s_id, s.name AS s_name, s.kind AS s_kind, s.metadata_json AS s_metadata,
       t.entity_id AS t_id, t.name AS t_name, t.kind AS t_kind, t.metadata_json AS t_metadata,
       c.content AS chunk_context, direction
ORDER BY row.id
LIMIT $limit
"""


def row_to_graph_fact(row: dict, score: float = 0.0, retrieval_path: str = "neo4j_entity") -> GraphFact:
    def _parse(val):
        if isinstance(val, dict):
            return val
        if isinstance(val, str) and val.strip():
            try:
                return json.loads(val)
            except Exception:
                return {}
        return {}

    qualifiers = _parse(row.get("qualifiers"))
    src_meta = _parse(row.get("source_metadata"))
    tgt_meta = _parse(row.get("target_metadata"))

    return GraphFact(
        source_node=row.get("source_node", ""),
        relation=row.get("relation", ""),
        target_node=row.get("target_node", ""),
        source_doc=row.get("source_doc", ""),
        fact=f"({row.get('source_node', '')}) --[{row.get('relation', '')}]--> ({row.get('target_node', '')})",
        department=row.get("department", "HR"),
        version=row.get("version", "1.0"),
        status=row.get("status", "approved"),
        document_id=row.get("document_id", ""),
        chunk_id=row.get("chunk_id", ""),
        chunk_index=row.get("chunk_index", 0),
        citation=row.get("citation", ""),
        evidence=row.get("evidence", ""),
        qualifiers=qualifiers,
        score=score,
        source_entity_id=row.get("source_entity_id", ""),
        target_entity_id=row.get("target_entity_id", ""),
        source_metadata=src_meta,
        target_metadata=tgt_meta,
        retrieval_path=retrieval_path,
        language=row.get("language", ""),
        country=row.get("country", ""),
        policy_type=row.get("policy_type", ""),
        legal_review_status=row.get("legal_review_status", ""),
        rule_basis=row.get("rule_basis", ""),
        organization=row.get("organization", ""),
        chunk_context=row.get("chunk_context", ""),
        evidence_kind=row.get("evidence_kind", "semantic"),
        review_status=row.get("review_status", ""),
        fact_id=str(row.get("fact_id", row.get("id", ""))),
        graph_id=str(row.get("id", "")),
    )


class GraphSearch:
    _lock = RLock()
    _key = None
    _catalog = None

    @classmethod
    def clear(cls):
        with cls._lock:
            cls._key = cls._catalog = None

    @classmethod
    def _get_catalog(cls, tx, generation):
        key = (settings.neo4j_scope,generation)
        with cls._lock:
            if cls._key != key:
                entities = tx.run('''MATCH (e:HRGraphV2:Entity {scope:$scope})
                    RETURN e.entity_id AS id,e.name AS name,e.kind AS kind,e.aliases AS aliases''',scope=settings.neo4j_scope).data()
                documents = tx.run('''MATCH (d:HRGraphV2:Document {scope:$scope})
                    RETURN d.source AS source,d.aliases AS aliases,d.version AS version,d.status AS status,
                    d.effective_from AS effective_from''',scope=settings.neo4j_scope).data()
                cls._catalog = (entities,documents)
                cls._key = key
            return cls._catalog

    @classmethod
    def _search(cls, tx, query, limit, status, as_of=None, *, semantic_mode=None):
        as_of = as_of or date.today().isoformat()
        scope = settings.neo4j_scope
        if not getattr(settings, "semantic_entry_enabled", True):
            return []
        state = tx.run('MATCH (s:HRGraphV2:GraphState {scope:$scope}) RETURN s.generation AS generation,s.ready AS ready',scope=scope).single()
        if not state or not state['ready']:
            raise GraphUnavailable('Neo4j chưa có graph primary. Không sử dụng dữ liệu thay thế.')
        generation = state['generation']

        from .semantic_index import IndexRegistry
        from .embeddings import get_embedding_backend
        from .semantic_linking import get_semantic_candidates, HYDRATE_FACTS, HYDRATE_ENTITIES, get_ambiguous_document_sources

        backend = get_embedding_backend()
        idx = IndexRegistry.load_current(scope, expected_generation=generation, backend=backend)
        if idx is None:
            try:
                from scripts.build_semantic_graph_index import build_semantic_index
                build_semantic_index(scope=scope)
                idx = IndexRegistry.load_current(scope, expected_generation=generation, backend=backend)
            except Exception:
                pass
        if idx is None:
            raise GraphUnavailable("Semantic index not available for current graph state.")

        mode = semantic_mode or getattr(settings, "semantic_entry_mode", "entity_and_fact")
        cands, _ = get_semantic_candidates(
            query, idx, backend, limit=limit * 2, mode=mode,
            score_threshold=getattr(settings, "graph_semantic_score_threshold", 0.75),
            ambiguity_margin=getattr(settings, "graph_semantic_ambiguity_margin", 0.03),
        )
        if not cands:
            return []

        ambiguous = get_ambiguous_document_sources(tx, scope=scope, status=status, as_of=as_of)

        fact_cands = [c for c in cands if c.kind == "fact"]
        entity_cands = [c for c in cands if c.kind == "entity"]

        results = []
        seen = set()

        if fact_cands:
            fids = [int(c.identity) for c in fact_cands if c.identity.isdigit()]
            fact_rows = tx.run(
                HYDRATE_FACTS,
                scope=scope,
                fact_ids=fids,
                status=status,
                as_of=as_of,
                ambiguous=ambiguous,
            ).data()
            for r in fact_rows:
                fid = r['row'].get('id')
                if fid not in seen:
                    seen.add(fid)
                    sc = next((c.score for c in fact_cands if c.identity == str(fid)), 1.0)
                    results.append(row_to_graph_fact(
                        {**r['row'], 'source_metadata': r.get('source_metadata'),
                         'target_metadata': r.get('target_metadata'), 'chunk_context': r.get('chunk_context', '')},
                        score=sc,
                        retrieval_path="neo4j_semantic_fact"
                    ))

        if entity_cands:
            eids = [c.identity for c in entity_cands]
            entity_rows = tx.run(
                HYDRATE_ENTITIES,
                scope=scope,
                entity_ids=eids,
                status=status,
                as_of=as_of,
                ambiguous=ambiguous,
            ).data()
            for r in entity_rows:
                fid = r['row'].get('id')
                if fid not in seen:
                    seen.add(fid)
                    seed_id = r.get('seed_entity_id')
                    sc = next((c.score for c in entity_cands if c.identity == seed_id), 0.8)
                    gf = row_to_graph_fact(
                        {**r['row'], 'source_metadata': r.get('source_metadata'),
                         'target_metadata': r.get('target_metadata'), 'chunk_context': r.get('chunk_context', '')},
                        score=sc,
                        retrieval_path="neo4j_semantic_entity"
                    )
                    gf.seed_id = seed_id or ""
                    gf.business_depth = 1
                    results.append(gf)

        # Sort by score descending, no lexical gate or bonuses
        results.sort(key=lambda f: (-f.score, f.fact_id or f.source_doc))
        return results[:limit]

    @classmethod
    def _get_entity_adjacency(cls, tx, entity_id, limit, status, as_of):
        scope = settings.neo4j_scope
        state = tx.run('MATCH (s:HRGraphV2:GraphState {scope:$scope}) RETURN s.generation AS generation,s.ready AS ready',scope=scope).single()
        if not state or not state['ready']:
            raise GraphUnavailable('Neo4j chưa có graph primary. Không sử dụng dữ liệu thay thế.')
        generation = state['generation']
        entities, documents = cls._get_catalog(tx, generation)
        versions = {}
        for doc in documents:
            if doc['status'] != status or (doc.get('effective_from') or '') > as_of:
                continue
            if doc['status'] == status:
                versions.setdefault(doc['source'], set()).add(doc['version'])
        ambiguous = [s for s, vs in versions.items() if len(vs) > 1]

        raw_rows = tx.run(
            ENTITY_ADJACENCY,
            scope=scope,
            entity_id=entity_id,
            status=status,
            as_of=as_of,
            ambiguous=ambiguous,
            limit=limit + 1,
        ).data()

        end = tx.run('MATCH (s:GraphState {scope:$scope}) RETURN s.generation AS generation',scope=scope).single()
        if not end or end['generation'] != generation:
            cls.clear()
            return None

        truncated = len(raw_rows) > limit
        rows = raw_rows[:limit]
        results = []
        for r in rows:
            row_data = dict(r['row'])
            row_data['source_entity_id'] = r['s_id']
            row_data['source_node'] = r['s_name']
            row_data['source_metadata'] = r['s_metadata']
            row_data['target_entity_id'] = r['t_id']
            row_data['target_node'] = r['t_name']
            row_data['target_metadata'] = r['t_metadata']
            row_data['chunk_context'] = r.get('chunk_context', '')
            direction = r.get('direction', 'forward')
            other_id = r['t_id'] if direction == 'forward' else r['s_id']
            other_name = r['t_name'] if direction == 'forward' else r['s_name']
            other_kind = r['t_kind'] if direction == 'forward' else r['s_kind']

            fact = row_to_graph_fact(row_data, score=1.0, retrieval_path='neo4j_bfs_adjacency')
            results.append({
                'fact': fact,
                'direction': direction,
                'entity_id': entity_id,
                'other_entity_id': other_id,
                'other_entity_name': other_name,
                'other_entity_kind': other_kind,
            })
        return results, truncated

    @classmethod
    def get_entity_adjacency(cls, entity_id: str, limit: int = 20, status: str = 'approved', as_of: str = None, *, timeout=None):
        if not entity_id or limit <= 0:
            return [], False
        as_of = as_of or date.today().isoformat()
        deadline = time.monotonic() + timeout if timeout is not None else None
        for _ in range(1 if timeout is not None else 2):
            kwargs = {'timeout': max(0.0, deadline - time.monotonic())} if deadline is not None else {}
            result = Neo4jStore.read(lambda tx: cls._get_entity_adjacency(tx, entity_id, limit, status, as_of), **kwargs)
            if result is not None:
                return result
        raise GraphUnavailable('Graph đang được cập nhật. Vui lòng thử lại sau.')

    @classmethod
    def get_seed_entities(cls, query: str, limit: int = 8, as_of: str = None) -> list[str]:
        if not query.strip() or limit <= 0:
            return []
        as_of = as_of or date.today().isoformat()
        scope = settings.neo4j_scope
        try:
            state = Neo4jStore.state()
            gen = state["generation"]
            from .embeddings import get_embedding_backend
            from .semantic_index import IndexRegistry
            from .semantic_linking import get_semantic_candidates
            backend = get_embedding_backend()
            idx = IndexRegistry.load_current(scope, expected_generation=gen, backend=backend)
            if idx is not None:
                cands, _ = get_semantic_candidates(
                    query, idx, backend, limit=limit, mode="entity_only",
                    score_threshold=getattr(settings, "graph_semantic_score_threshold", 0.65),
                )
                return [c.identity for c in cands if c.kind == "entity"][:limit]
        except Exception:
            pass
        return []

    @classmethod
    def search(cls, query, limit=15, status='approved', as_of=None, *, semantic_mode=None):
        if limit <= 0 or not query.strip():
            return []
        as_of = as_of or date.today().isoformat()
        from .graph_retrieval import GraphRetrievalCoordinator, RetrievalConfig
        strategy = ("embedding_only" if semantic_mode in ("entity_only", "fact_only", "off")
                    else "embedding_bfs" if settings.graph_bfs_enabled else "embedding_only")
        coord = GraphRetrievalCoordinator(
            config=RetrievalConfig.from_settings(
                semantic_candidate_limit=limit * 2,
                strategy=strategy,
                result_limit=limit,
            ),
            status=status,
            as_of=as_of,
        )
        res = coord.retrieve(query, status=status, as_of=as_of, strategy=strategy)
        return res.selected_facts[:limit]


