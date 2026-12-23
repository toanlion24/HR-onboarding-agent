from app.rag.semantic_index import IndexRegistry
from app.rag.embeddings import get_embedding_backend
import numpy as np

backend = get_embedding_backend()
idx = IndexRegistry.load_current('hr-pilot', backend=backend)

q = "Smart Classroom tính tỷ lệ chuyên cần thế nào, và xử lý EXCUSED ra sao?"
q_vec = backend.encode_queries([q])[0]

print(f"Total facts in index: {len(idx.fact_records)}, Total entities: {len(idx.entity_records)}")

scores = np.dot(idx.fact_vectors, q_vec)
results = []
for i, rec in enumerate(idx.fact_records):
    score = float(scores[i])
    results.append((score, rec))

results.sort(key=lambda x: x[0], reverse=True)
print("\nTop 15 facts in index by similarity:")
for score, rec in results[:15]:
    cidx = rec.metadata.get('chunk_index')
    text = rec.text.replace('\n', ' ')
    flag = " *** [CHUNK 9/EXCUSED]" if ("EXCUSED" in text or cidx == 9) else ""
    print(f"  score={score:.4f}, identity={rec.identity}, chunk={cidx}{flag} | {text[:120]}")

print("\nAll records referencing chunk 9 or EXCUSED:")
for score, rec in results:
    cidx = rec.metadata.get('chunk_index')
    text = rec.text.replace('\n', ' ')
    if cidx == 9 or "EXCUSED" in text or "chuyên cần" in text.lower():
        print(f"  score={score:.4f}, identity={rec.identity}, chunk={cidx} | {text[:140]}")
