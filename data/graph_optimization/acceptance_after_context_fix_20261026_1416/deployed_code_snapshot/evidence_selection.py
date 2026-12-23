"""Bounded, extractive evidence selection. Lexical coverage is not entailment."""
import re
import json
from collections import defaultdict
from dataclasses import dataclass

from .graph_search import BUSINESS_TOPICS, concepts, contains, passage_terms, phrase, terms

# Vocabulary only: no policy values, source paths or benchmark question IDs.
FOCUS_GROUPS = {
    'housing': ('housing', 'rent subsidy', 'rent allowance', 'thuê nhà', 'tiền nhà'),
    'tuition': ('tuition', 'học phí', 'university fees', 'course fees'),
    'railcard': ('railcard', 'railcards', 'thẻ giảm giá tàu'),
    'work_ready': ('work ready', 'work-ready'),
    'techscheme': ('techscheme', 'help to buy tech'),
    'season_ticket': ('season ticket', 'vé mùa', 'vay vé đi lại'),
    'cycle': ('cyclescheme', 'cycle to work', 'xe đạp'),
    'pet': ('pet insurance', 'bảo hiểm thú cưng'),
    'flexible_working': ('flexible working', 'làm việc linh hoạt'),
}
FACETS = {
    'salary': ('salary', 'lương'),
    'bonus': ('bonus', 'thưởng'),
    'pension': ('pension', 'hưu trí', 'lương hưu'),
    'eligible': ('eligible', 'eligibility', 'đủ điều kiện', 'được thanh toán', 'được duyệt'),
    'excluded': ('ineligible', 'not eligible', 'cannot', 'not allowed', 'không đủ điều kiện', 'bị cấm', 'không được'),
    'notice': ('notice', 'báo trước'),
    'repay': ('repay', 'repaid', 'repayment', 'trả nợ', 'trả góp'),
    'exit': ('leaving', 'leave the company', 'final salary', 'nghỉ việc', 'rời công ty'),
    'conditions': ('condition', 'prerequisite', 'prerequisites', 'điều kiện', 'thử việc', 'probation',
                   'only after', 'must complete', 'before using', 'before utilising', 'subject to'),
    'limit': ('limit', 'maximum', 'hạn mức', 'tối đa', 'budget', 'ngân sách'),
    'recording': ('notes', 'record', 'schedule', 'ghi chú', 'ghi lịch', 'công cụ', 'which tool', 'ở đâu'),
    'purpose': ('purpose', 'used for', 'reviews', 'promotions', 'dùng làm gì', 'để làm gì'),
    'duration': ('minimum', 'how long', 'how much time', 'bao lâu', 'tối thiểu', 'bao nhiêu thời gian'),
}
GENERIC = set(('made tech company employee employees policy handbook benefit benefits support supported '
               'cong ty chinh sach nhan vien ho tro ap dung thong tin hien co theo quy dinh '
               'can toi muon vui long tai lieu hien tai cho duoc giup mot voi ve thanh toan '
               'nam thang ngay tien dong trieu monthly annually provide provides available').split())
GENERIC_CONCEPTS = {'employee', 'support', 'day', 'month', 'week', 'year', 'duration',
                    'first', 'minimum', 'limit', 'record', 'personal', 'client'}
NO_EVIDENCE = 'Chưa xác định được đoạn nguồn đủ liên quan để trả lời. Vui lòng làm rõ câu hỏi hoặc liên hệ HR.'


def labels(text, vocabulary):
    folded = phrase(text)
    return {key for key, variants in vocabulary.items() if any(contains(folded, phrase(v)) for v in variants)}


def meaningful(text):
    return {t for t in terms(text) if not t.isdigit() and t not in GENERIC
            and (not t.startswith('@') or t[1:] not in GENERIC_CONCEPTS)}


def chunk_key(fact):
    # Never merge contexts across versions or sources, even if IDs/text collide.
    return (fact.source_doc, fact.version, fact.chunk_id or fact.chunk_context or fact.evidence)


def document_groups(facts, question):
    groups = defaultdict(list)
    for index, fact in enumerate(facts, 1):
        groups[(fact.source_doc, fact.version)].append((index, fact))
    focus = labels(question, FOCUS_GROUPS)
    topics = concepts(question) & BUSINESS_TOPICS
    wanted = meaningful(question)
    allowed = set()
    for key, rows in groups.items():
        text = '\n'.join(f.evidence + '\n' + f.chunk_context for _, f in rows)
        # A related expense/benefit is not evidence for a named subject.
        if focus and not (focus & labels(text, FOCUS_GROUPS)):
            continue
        shared_topics = topics & concepts(text)
        lexical = {t for t in wanted & meaningful(text) if not t.startswith('@')}
        if not question or focus or shared_topics or lexical or any(
                t.startswith('@') and t[1:] not in BUSINESS_TOPICS for t in wanted & meaningful(text)):
            allowed.add(key)
    return allowed, focus


def spans(text):
    """Keep source paragraphs/lists with their heading or conditional lead-in."""
    pending = ''
    for block in re.split(r'\n\s*\n', text):
        block = block.strip()
        if not block or block.startswith(('> Phạm vi:', '<a ')):
            continue
        is_heading = '\n' not in block and (block.startswith('#') or
                     (block.startswith('**') and block.endswith('**')))
        if is_heading or block.endswith(':'):
            pending = (pending + '\n\n' + block).strip()
            continue
        yield (pending + '\n\n' + block).strip() if pending else block
        pending = ''


@dataclass
class Passage:
    index: int
    doc: str
    version: str
    chunk: tuple
    text: str
    score: float
    coverage: set
    facets: set


def select_passages(facts, question='', *, max_passages=8, max_chars=7000):
    allowed, focus = document_groups(facts, question)
    wanted = meaningful(question)
    requested = labels(question, FACETS)
    if requested & {'eligible', 'excluded', 'limit'}:
        requested.add('conditions')
    duration = 'duration' in requested
    candidates = []
    for index, fact in enumerate(facts, 1):
        if (fact.source_doc, fact.version) not in allowed:
            continue
        for text in dict.fromkeys((fact.chunk_context, fact.evidence)):
            for span in spans(text):
                overlap = wanted & meaningful(span)
                facets = labels(span, FACETS)
                # A relevant document may contain necessary secondary clauses:
                # use their facet overlap, not just repeated subject names.
                score = len(overlap) + 2 * len(requested & facets)
                if duration and re.search(r'\b\d+\s+(?:hours?|minutes?|days?|weeks?|months?)\b', span, re.I):
                    score += 3
                if requested & {'recording', 'purpose'} and re.search(r'\b(notes?|schedule|reviews|promotions)\b', span, re.I):
                    score += 3
                if labels(span, FOCUS_GROUPS) & focus:
                    score += 3
                if not question or score > 0:
                    candidates.append(Passage(index, fact.source_doc, fact.version, chunk_key(fact),
                                              span, score, overlap, facets & requested))
    # Prefer complete source spans over isolated subclauses, preserving conditions.
    unique = []
    for item in sorted(candidates, key=lambda p: (-len(p.text), p.index)):
        norm = phrase(item.text)
        if any(item.doc == p.doc and item.version == p.version and norm in phrase(p.text) for p in unique):
            continue
        unique.append(item)
    selected = []
    covered, covered_facets = set(), set()
    size = 0
    while unique and len(selected) < max_passages:
        item = max(unique, key=lambda p: (5 * len(p.facets - covered_facets) +
                   2 * len(p.coverage - covered) + p.score, -p.index))
        unique.remove(item)
        if selected and not (item.facets - covered_facets) and not (item.coverage - covered):
            break
        if size + len(item.text) > max_chars:
            continue  # Never cut a condition or quote in the middle to fit a budget.
        selected.append(item)
        covered |= item.coverage
        covered_facets |= item.facets
        size += len(item.text)
    trace = {'method': 'lexical_facet_coverage_not_semantic_verification',
             'focus': sorted(focus), 'requested_facets': sorted(requested),
             'uncovered_facets': sorted(requested - covered_facets),
             'abstained': not selected, 'selected_chars': size,
             'selected': [{'citation_id': p.index, 'source': p.doc, 'version': p.version,
                           'text': p.text, 'matched_facets': sorted(p.facets)} for p in selected]}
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
