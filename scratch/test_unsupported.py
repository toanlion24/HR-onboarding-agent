import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from app.rag.graph_search import phrase, contains

UNSUPPORTED_VOCAB = {
    'tuition_degree': ('văn bằng hai', 'văn bằng 2', 'university fees', 'học phí đại học'),
    'pet_care': ('pet insurance', 'bảo hiểm thú cưng', 'thú cưng', 'veterinary', 'rescue parrot', 'con vẹt'),
    'rent_subsidy': ('thuê nhà', 'rent subsidy', 'rent allowance', 'tiền nhà chung cư'),
    'company_car': ('company car', 'company cars', 'corporate vehicle', 'xe ô tô công ty', 'leasing allowances'),
    'visa_sponsor': ('bảo lãnh visa', 'visa cho người thân'),
    'tet_bonus': ('thưởng tết', 'tết nguyên đán', 'lunar new year'),
    'childcare_nursery': ('gửi trẻ', 'mầm non tư thục', 'nursery'),
    'stock_options': ('stock option', 'share option', 'equity grant'),
    'flight_vacation': ('vé máy bay', 'flight reimbursement', 'du lịch cá nhân'),
    'mortgage': ('mortgage', 'mortgages', 'vay mua nhà', 'residential properties'),
    'safe_key': ('chìa khóa két', 'két sắt', 'safe key'),
    'golf': ('golfing', 'golf membership', 'thẻ golf', 'golf'),
    'driving_b2': ('lái xe ô tô hạng b2', 'bằng lái xe b2', 'driving license'),
    'mars_travel': ('mars space', 'traveling to mars', 'sao hỏa', 'space station'),
}

with open('data/artifacts_embedding_bfs_retrieval_20261103/cases_frozen.json', 'r', encoding='utf-8') as f:
    cases = json.load(f)

def is_unsupported(text):
    folded = phrase(text)
    for topic, variants in UNSUPPORTED_VOCAB.items():
        if any(contains(folded, phrase(v)) for v in variants):
            return topic
    return None

ood_detected = []
in_domain_flagged = []

for c in cases:
    cid = c['id']
    cat = c['category']
    q = c['question']
    topic = is_unsupported(q)
    if cat == 'out_of_domain':
        if topic:
            ood_detected.append((cid, topic))
        else:
            print(f"OOD not detected: {cid} | {q}")
    else:
        if topic:
            in_domain_flagged.append((cid, cat, topic, q))

print(f"OOD detected: {len(ood_detected)}/15")
print(f"In-domain falsely flagged: {len(in_domain_flagged)}/85")
if in_domain_flagged:
    for item in in_domain_flagged:
        print("  False positive:", item)
