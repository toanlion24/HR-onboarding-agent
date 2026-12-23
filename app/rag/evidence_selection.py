"""Bounded source rendering of evidence already admitted by retrieval."""
import re
import json
from collections import defaultdict
from dataclasses import dataclass
from typing import Optional

from .models import GraphFact

from .citation_registry import stable_fact_key
from .text import phrase

NO_EVIDENCE = 'Chưa xác định được đoạn nguồn đủ liên quan để trả lời. Vui lòng làm rõ câu hỏi hoặc liên hệ HR.'


def chunk_key(fact):
    # Never merge contexts across versions or sources, even if IDs/text collide.
    return (fact.source_doc, fact.version, fact.chunk_id or fact.chunk_context or fact.evidence)


def document_groups(facts, question):
    groups = defaultdict(list)
    for index, fact in enumerate(facts, 1):
        groups[(fact.source_doc, fact.version)].append((index, fact))
    # Admitted facts from semantic + BFS retrieval are preserved without lexical gate
    return set(groups.keys()), set()


@dataclass
class Passage:
    index: int
    doc: str
    version: str
    chunk: tuple
    text: str
    score: float


def select_passages(facts, question='', *, max_passages=8, max_chars=7000):
    """Quote already-admitted retrieval evidence in order, without query re-ranking.

    Admission/relevance belongs to retrieval. Keep complete source chunks so
    conditions and exceptions cannot be detached by a keyword-based fallback.
    """
    selected, seen = [], set()
    size = 0
    omitted = []
    for index, fact in enumerate(facts, 1):
        if fact.status != 'approved' or fact.review_status == 'quarantined':
            continue
        text = (fact.chunk_context or fact.evidence).strip()
        key = (fact.source_doc, fact.version, text)
        if not text or key in seen:
            continue
        seen.add(key)
        citation = re.fullmatch(r'\[(\d+)\]', fact.citation or '')
        citation_id = int(citation[1]) if citation else index
        if len(selected) >= max_passages or size + len(text) > max_chars:
            omitted.append(citation_id)
            continue
        selected.append(Passage(citation_id, fact.source_doc, fact.version,
                                chunk_key(fact), text, fact.score))
        size += len(text)
    trace = {'method': 'retrieval_order_source_quotes', 'abstained': not selected,
             'selected_chars': size, 'budget_omitted_citation_ids': omitted,
             'selected': [{'citation_id': p.index, 'source': p.doc, 'version': p.version,
                           'text': p.text} for p in selected]}
    return selected, trace


def excerpt(facts, question, prefix):
    selected, trace = select_passages(facts, question)
    if not selected:
        return NO_EVIDENCE, trace
    return prefix + '\n\n' + '\n\n'.join(
        '> ' + p.text.replace('\n', '\n> ') + f' [{p.index}]' for p in selected), trace


def build_context(facts, question='', max_chars=20000):
    allowed, _ = document_groups(facts, question)
    selected, _ = select_passages(facts, question)
    if question and not selected:
        return '', {'included_citation_ids': [], 'budget_omitted_citation_ids': [],
                    'irrelevant_citation_ids': [i for i, f in enumerate(facts, 1)],
                    'context_chars': 0, 'max_chars': max_chars, 'chunks': 0}
    priority = {p.chunk: i for i, p in reversed(list(enumerate(selected)))}
    groups = defaultdict(list)
    for index, fact in enumerate(facts, 1):
        if (fact.source_doc, fact.version) in allowed:
            groups[chunk_key(fact)].append((index, fact))
    blocks, included, omitted = [], [], []
    size = 0
    for key, rows in sorted(groups.items(), key=lambda kv: (priority.get(kv[0], 999), kv[1][0][0])):
        f = rows[0][1]
        lines = [f'File: {f.source_doc}', f'Version: {f.version}; Status: {f.status}',
                 f'Country: {f.country}; Language: {f.language}; policy_type={f.policy_type}; legal_review_status={f.legal_review_status}',
                 f'Organization: {f.organization}; evidence_kind={f.evidence_kind}; review_status={f.review_status}',
                 f'Rule basis: {f.rule_basis or "unclassified"} (statutory_reference is not independently certified)']
        for index, fact in rows:
            triple = fact.fact if fact.review_status not in {'approved', 'needs_review'} else '[Unreviewed extraction; use verbatim source, not the triple]'
            lines.append(f'[{index}] Fact: {triple}\nCitation: {fact.citation}\nQualifiers: {json.dumps(fact.qualifiers, ensure_ascii=False)}\nVerbatim evidence: {fact.evidence}')
        # Exact context once per chunk, never concatenate another version's text.
        lines.append('Surrounding source context (same chunk, retain conditions): ' + f.chunk_context)
        block = '\n'.join(lines)
        if size + len(block) + (2 if blocks else 0) > max_chars:
            omitted.extend(i for i, _ in rows)
            continue
        blocks.append(block)
        size += len(block) + (2 if len(blocks) > 1 else 0)
        included.extend(i for i, _ in rows)
    return '\n\n'.join(blocks), {'included_citation_ids': included, 'budget_omitted_citation_ids': omitted,
        'irrelevant_citation_ids': [i for i, f in enumerate(facts, 1) if (f.source_doc, f.version) not in allowed],
        'context_chars': size, 'max_chars': max_chars, 'chunks': len(blocks)}


def adjacent_facts(facts, question, *, query, max_added=6):
    """Read immediate source neighbours only, preserving existing graph facts.

    No synthetic triple, file-system fallback, unapproved version or graph write.
    The caller supplies the store's scoped read function so this is replayable.
    """
    from dataclasses import replace
    from datetime import date
    allowed, _ = document_groups(facts, question)
    seeds = []
    seen = set()
    templates = {}
    for f in facts:
        key = chunk_key(f)
        if key in seen or (f.source_doc, f.version) not in allowed or not (f.document_id and f.chunk_id):
            continue
        seen.add(key)
        templates[(f.source_doc, f.version)] = f
        seeds.append({'document_id': f.document_id, 'source': f.source_doc,
                      'version': f.version, 'chunk_index': f.chunk_index})
    if not seeds:
        return list(facts), {'added': [], 'neighbour_limit': max_added}
    rows = query('''UNWIND $seeds AS seed
        MATCH (d:HRGraphV2:Document {scope:$scope,document_id:seed.document_id})-[:CONTAINS]->
              (c:HRGraphV2:Chunk {scope:$scope})-[:SUPPORTS]->(f:HRGraphV2:Fact {scope:$scope})
        WHERE d.source=seed.source AND d.version=seed.version AND c.version=d.version AND f.version=d.version
          AND d.status='approved' AND c.status='approved' AND f.status='approved'
          AND coalesce(f.review_status,'')<>'quarantined'
          AND coalesce(d.effective_from,'')<=$as_of AND coalesce(c.effective_from,'')<=$as_of
          AND abs(c.chunk_index-seed.chunk_index)<=1 AND NOT c.chunk_id IN $existing
        WITH DISTINCT f,c,d ORDER BY d.source,c.chunk_index,f.fact_id
        WITH c,d,collect(f)[0] AS f
        RETURN properties(f) AS fact,c.content AS content,d.source AS source,d.version AS version
        ORDER BY source,c.chunk_index LIMIT $limit''', seeds=seeds,
        existing=[f.chunk_id for f in facts], as_of=date.today().isoformat(), limit=max_added)
    result = list(facts)
    added = []
    existing = {(f.source_doc, f.version, f.chunk_id) for f in facts}
    for row in rows:
        props = row['fact']
        template = templates.get((row['source'], row['version']))
        key = (row['source'], row['version'], props['chunk_id'])
        if template is None or key in existing:
            continue
        fields = {name: props[name] for name in (
            'source_node', 'target_node', 'relation', 'document_id', 'chunk_id', 'chunk_index',
            'citation', 'evidence', 'review_status', 'evidence_kind', 'source_entity_id', 'target_entity_id') if name in props}
        qualifiers = props.get('qualifiers', '{}')
        fields.update(qualifiers=json.loads(qualifiers) if isinstance(qualifiers, str) else qualifiers,
                      chunk_context=row['content'], source_metadata={}, target_metadata={},
                      retrieval_path='neo4j_adjacent_source_context',
                      fact=f"({props['source_node']}) --[{props['relation']}]--> ({props['target_node']})")
        result.append(replace(template, **fields))
        existing.add(key)
        added.append({'citation_id': len(result), 'source': row['source'], 'chunk_id': props['chunk_id']})
    return result, {'added': added, 'neighbour_limit': max_added}


def render_chunk_block(
    c_facts: list[GraphFact],
    citation_map: Optional[dict[str, str]] = None,
    context_override: Optional[str] = None,
    compact_header: bool = False,
) -> str:
    f0 = c_facts[0]
    if compact_header:
        lines = [
            f'File: {f0.source_doc} (v{f0.version}; status={f0.status})',
        ]
    else:
        lines = [
            f'File: {f0.source_doc}',
            f'Version: {f0.version}; Status: {f0.status}',
            f'Country: {f0.country}; Language: {f0.language}; policy_type={f0.policy_type}; legal_review_status={f0.legal_review_status}',
            f'Organization: {f0.organization}; evidence_kind={f0.evidence_kind}; review_status={f0.review_status}',
            f'Rule basis: {f0.rule_basis or "unclassified"} (statutory_reference is not independently certified)',
        ]
    for idx, f in enumerate(c_facts, 1):
        c_label = citation_map.get(stable_fact_key(f)) if citation_map else (f.citation or f"[{idx}]")
        triple = f.fact if f.review_status not in {'approved', 'needs_review'} else '[Unreviewed extraction; use verbatim source, not the triple]'
        q_str = json.dumps(f.qualifiers, ensure_ascii=False) if isinstance(f.qualifiers, dict) else str(f.qualifiers)
        lines.append(f'{c_label} Fact: {triple}\nCitation: {c_label}\nQualifiers: {q_str}\nVerbatim evidence: {f.evidence}')

    ctx = context_override if context_override is not None else f0.chunk_context
    lines.append('Surrounding source context (same chunk, retain conditions): ' + ctx)
    return '\n'.join(lines)


def compact_context_sentence(context: str, facts: list[GraphFact], max_allowed: int) -> Optional[str]:
    """Keep complete source context or omit it; sentence boundaries aren't rule boundaries.

    Conditions may precede the evidence or exceptions may follow it. Without a
    validated rule-span annotation, shortening can silently change eligibility.
    """
    return context if len(context) <= max_allowed else None


def build_multihop_context(
    facts_by_requirement: dict,
    requirements: list,
    registry,
    max_chars: int = 20000,
):
    """Build unified multi-requirement context with fair allocation and strict budgeting.

    Passages are measured using actual rendered block size including headers, metadata,
    qualifiers, verbatim evidence, and surrounding context.
    Context length is guaranteed to be <= max_chars.
    """
    from .citation_registry import stable_fact_key

    active_reqs = [
        r for r in requirements
        if facts_by_requirement.get(r.id.casefold()) or facts_by_requirement.get(r.id)
    ]
    if not active_reqs:
        trace = {
            'included_citation_ids': [],
            'budget_omitted_by_requirement': {},
            'irrelevant_by_requirement': {},
            'context_chars': 0,
            'max_chars': max_chars,
            'chunks': 0,
            'total_final_facts': 0,
        }
        return '', trace, []

    num_reqs = len(active_reqs)
    fair_share = max_chars // num_reqs
    compact_mode = max_chars < 600

    admitted_chunk_facts: dict[str, list[GraphFact]] = {}
    context_overrides: dict[str, str] = {}
    budget_omitted_by_req: dict[str, list[str]] = {}
    irrelevant_by_req: dict[str, list[str]] = {}

    def total_rendered_size(chunks_dict: dict[str, list[GraphFact]], overrides: dict[str, str]) -> int:
        if not chunks_dict:
            return 0
        blks = [render_chunk_block(cf, context_override=overrides.get(k), compact_header=compact_mode) for k, cf in chunks_dict.items()]
        return sum(len(b) for b in blks) + 2 * (len(blks) - 1)

    # Prepare candidates per requirement
    req_candidate_chunks = {}
    for req in active_reqs:
        r_facts = facts_by_requirement.get(req.id.casefold()) or facts_by_requirement.get(req.id, [])
        r_allowed, _ = document_groups(r_facts, req.query)
        r_selected, _ = select_passages(r_facts, req.query, max_chars=fair_share)

        priority = {p.chunk: i for i, p in reversed(list(enumerate(r_selected)))}
        groups = defaultdict(list)
        for index, fact in enumerate(r_facts, 1):
            if (fact.source_doc, fact.version) in r_allowed:
                groups[chunk_key(fact)].append((index, fact))
            else:
                irrelevant_by_req.setdefault(req.id, []).append(fact.source_doc)

        sorted_chunks = []
        for key, rows in sorted(groups.items(), key=lambda kv: (priority.get(kv[0], 999), kv[1][0][0])):
            sorted_chunks.append((key, [f for _, f in rows]))
        req_candidate_chunks[req.id] = sorted_chunks

    def try_admit_chunk(c_key: str, chunk_facts: list[GraphFact], max_total_allowed: int) -> bool:
        if c_key in admitted_chunk_facts:
            test_dict = {k: list(v) for k, v in admitted_chunk_facts.items()}
            existing_keys = {stable_fact_key(f) for f in test_dict[c_key]}
            for f in chunk_facts:
                if stable_fact_key(f) not in existing_keys:
                    test_dict[c_key].append(f)
            if total_rendered_size(test_dict, context_overrides) <= max_total_allowed:
                admitted_chunk_facts[c_key] = test_dict[c_key]
                return True
            return False

        test_dict = {**admitted_chunk_facts, c_key: chunk_facts}
        if total_rendered_size(test_dict, context_overrides) <= max_total_allowed:
            admitted_chunk_facts[c_key] = list(chunk_facts)
            return True

        current_size = total_rendered_size(admitted_chunk_facts, context_overrides)
        sep_cost = 2 if admitted_chunk_facts else 0
        max_block_chars = max_total_allowed - current_size - sep_cost
        if max_block_chars > 120:
            f0 = chunk_facts[0]
            compacted = compact_context_sentence(f0.chunk_context, chunk_facts, max_block_chars)
            if compacted:
                test_overrides = {**context_overrides, c_key: compacted}
                if total_rendered_size(test_dict, test_overrides) <= max_total_allowed:
                    admitted_chunk_facts[c_key] = list(chunk_facts)
                    context_overrides[c_key] = compacted
                    return True
        return False

    # Pass 1: Fair allocation per requirement (up to fair_share)
    admitted_by_req = defaultdict(set)
    for req in active_reqs:
        req_start_size = total_rendered_size(admitted_chunk_facts, context_overrides)
        for c_key, c_facts in req_candidate_chunks.get(req.id, []):
            cost_limit = min(max_chars, req_start_size + fair_share)
            if try_admit_chunk(c_key, c_facts, cost_limit):
                admitted_by_req[req.id].add(c_key)
                break

    # Pass 2: Allocate remaining budget across requirements
    for req in active_reqs:
        for c_key, c_facts in req_candidate_chunks.get(req.id, []):
            if c_key in admitted_by_req[req.id]:
                continue
            if try_admit_chunk(c_key, c_facts, max_chars):
                admitted_by_req[req.id].add(c_key)
            else:
                budget_omitted_by_req.setdefault(req.id, []).extend(f.fact for f in c_facts)

    # Collect admitted facts and finalize citations
    admitted_facts = []
    seen_keys = set()
    for c_facts in admitted_chunk_facts.values():
        for f in c_facts:
            k = stable_fact_key(f)
            if k not in seen_keys:
                seen_keys.add(k)
                admitted_facts.append(f)

    if not admitted_facts:
        trace = {
            'included_citation_ids': [],
            'budget_omitted_by_requirement': budget_omitted_by_req,
            'irrelevant_by_requirement': irrelevant_by_req,
            'context_chars': 0,
            'max_chars': max_chars,
            'chunks': 0,
            'total_final_facts': 0,
        }
        return '', trace, []

    final_facts = registry.finalize_citations(admitted_facts)
    citation_map = {stable_fact_key(f): f.citation for f in final_facts}

    chunk_groups = defaultdict(list)
    for f in final_facts:
        chunk_groups[chunk_key(f)].append(f)

    blocks = []
    for c_key, c_facts in list(chunk_groups.items()):
        block = render_chunk_block(c_facts, citation_map, context_override=context_overrides.get(c_key), compact_header=compact_mode)
        blocks.append(block)

    # Strict hard-cap enforcement
    while '\n\n'.join(blocks) and len('\n\n'.join(blocks)) > max_chars:
        # Drop last block if slightly over budget
        dropped_key = list(chunk_groups.keys())[-1]
        del chunk_groups[dropped_key]
        if dropped_key in admitted_chunk_facts:
            del admitted_chunk_facts[dropped_key]
        admitted_facts = [f for cf in chunk_groups.values() for f in cf]
        if not admitted_facts:
            blocks = []
            final_facts = registry.finalize_citations([])
            break
        final_facts = registry.finalize_citations(admitted_facts)
        citation_map = {stable_fact_key(f): f.citation for f in final_facts}
        blocks = [
            render_chunk_block(cf, citation_map, context_override=context_overrides.get(ck), compact_header=compact_mode)
            for ck, cf in chunk_groups.items()
        ]

    final_context = '\n\n'.join(blocks)

    # Trace omitted requirements
    final_sources = {f.source_doc for f in final_facts}
    for req in active_reqs:
        orig_sources = {f.source_doc for f in (facts_by_requirement.get(req.id.casefold()) or facts_by_requirement.get(req.id, []))}
        if orig_sources and not (orig_sources & final_sources):
            if req.id not in budget_omitted_by_req:
                budget_omitted_by_req[req.id] = [
                    f.fact for f in (facts_by_requirement.get(req.id.casefold()) or facts_by_requirement.get(req.id, []))
                ]

    trace = {
        'included_citation_ids': sorted(registry.valid_citation_ids()),
        'budget_omitted_by_requirement': budget_omitted_by_req,
        'irrelevant_by_requirement': irrelevant_by_req,
        'context_chars': len(final_context),
        'max_chars': max_chars,
        'chunks': len(blocks),
        'total_final_facts': len(final_facts),
    }

    return final_context, trace, final_facts


def multihop_excerpt(final_facts: list, prefix: str) -> tuple:
    """Format grounded excerpt fallback using strictly the finalized citations."""
    if not final_facts:
        return NO_EVIDENCE, {"selected": []}
    lines = []
    selected_trace = []
    for f in final_facts[:5]:
        lines.append(f"> {f.evidence} {f.citation}")
        selected_trace.append({"source": f.source_doc, "citation": f.citation, "evidence": f.evidence})
    text = prefix + '\n\n' + '\n\n'.join(lines)
    return text, {"method": "multihop_final_excerpt", "selected": selected_trace}
