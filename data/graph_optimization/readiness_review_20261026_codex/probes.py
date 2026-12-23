"""Read-only, mocked probes for the readiness review; no live LLM requests."""
import json
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, patch

from app.rag.answer_checks import answer_issues
from app.rag.conversation import parse_resolution
from app.rag.models import GraphFact
from app.rag.neo4j_store import Neo4jStore
from app.rag.service import HRKnowledgeBase

out = Path(__file__).resolve().parent
fact = GraphFact('Work Ready', 'HAS_AMOUNT', 'GBP250', 'policy.md', 'Work Ready budget',
                 evidence='Work Ready allowance is £250.', chunk_context='Work Ready allowance is £250.')
currency = []
for text in ('Ngân sách Work Ready là 250 VND [1].',
             'Ngân sách Work Ready là 250 đồng [1].',
             'Ngân sách Work Ready là 250 bảng Anh [1].'):
    currency.append({'answer': text, 'issues': answer_issues(text, [fact])})
history = [{'role': 'user', 'content': 'Season Ticket Loan?'}]
plan = {'action': 'clarify', 'query': '',
        'reply': 'Nhân viên chưa qua thử việc vẫn được vay. Bạn muốn đăng ký không?'}
parsed = parse_resolution(json.dumps(plan, ensure_ascii=False), 'Không hiểu ý tôi à?', history)
kb = HRKnowledgeBase.__new__(HRKnowledgeBase)
kb.client = Mock()
kb.search_graph = Mock(side_effect=AssertionError('Would need graph evidence'))
raw = SimpleNamespace(choices=[SimpleNamespace(message=SimpleNamespace(content=json.dumps(plan, ensure_ascii=False)))])
with patch('app.rag.service.complete', return_value=(raw, {})):
    reply = kb.answer('Không hiểu ý tôi à?', history=history)
static = []
for q in ('Công ty có cho nhân viên vay tiền không?', 'How much money can I spend on equipment?'):
    kb = HRKnowledgeBase.__new__(HRKnowledgeBase)
    result = kb.answer(q)
    static.append({'question': q, 'answer': result['answer'], 'sources': result['sources']})
result = {'method': 'Mocked adversarial model output tests a missing validation boundary; not an observed live hallucination.',
          'currency_checks': currency, 'planner_parsed_policy_reply': parsed,
          'planner_service_response': reply, 'planner_search_calls': 0,
          'uncited_static_clarification': static,
          'graph_fingerprint': Neo4jStore.fingerprint(), 'graph_state': Neo4jStore.state(),
          'live_llm_calls': 0, 'graph_writes': 0}
(out / 'probes.json').write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding='utf-8')
print(json.dumps({'currency': currency, 'planner_search_calls': 0, 'planner_answer': reply['answer']}, ensure_ascii=False))
Neo4jStore.close()
