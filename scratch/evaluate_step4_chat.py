import urllib.request
import json
import time
import sys
sys.stdout.reconfigure(encoding='utf-8')

BASE_URL = "http://127.0.0.1:8061/api/chat"

def call_chat(message: str, history: list = None) -> dict:
    payload = {"message": message}
    if history:
        payload["history"] = history
    data_bytes = json.dumps(payload, ensure_ascii=False).encode("utf-8")
    req = urllib.request.Request(
        BASE_URL,
        data=data_bytes,
        headers={"Content-Type": "application/json"}
    )
    t0 = time.perf_counter()
    with urllib.request.urlopen(req) as resp:
        elapsed = time.perf_counter() - t0
        body = json.loads(resp.read().decode("utf-8"))
        body["client_elapsed_sec"] = round(elapsed, 2)
        return body

print("=== 1. CHAT EVALUATION: EX-01 ===")
q1 = "Trong bài thi demo EX-01, phiếu S001 chọn A, C, C, D được bao nhiêu điểm?"
res1 = call_chat(q1)
print(f"Latency: {res1.get('client_elapsed_sec')}s")
print(f"Answer: {res1.get('answer')}")
print(f"Citations: {res1.get('citations')}")
print(f"Facts used ({len(res1.get('facts', []))}):")
for f in res1.get('facts', [])[:3]:
    print(f"  - cit={f.get('citation')}, score={f.get('score')}, path={f.get('retrieval_path')}")
    print(f"    evidence: {f.get('evidence')[:120]}")

print("\n=== 2. CHAT EVALUATION: LATE 08:10 ===")
q2 = "Buổi học bắt đầu 08:00, server nhận lượt quét đúng 08:10 thì có bị tính đi muộn không?"
res2 = call_chat(q2)
print(f"Latency: {res2.get('client_elapsed_sec')}s")
print(f"Answer: {res2.get('answer')}")
print(f"Citations: {res2.get('citations')}")
for f in res2.get('facts', [])[:3]:
    print(f"  - cit={f.get('citation')}, score={f.get('score')}, path={f.get('retrieval_path')}")
    print(f"    evidence: {f.get('evidence')[:120]}")

print("\n=== 3. CHAT EVALUATION: OUT OF DOMAIN (Nghỉ phép) ===")
q5 = "Theo báo cáo Smart Classroom, nhân viên được nghỉ phép bao nhiêu ngày mỗi năm?"
res5 = call_chat(q5)
print(f"Latency: {res5.get('client_elapsed_sec')}s")
print(f"Answer: {res5.get('answer')}")
print(f"Citations: {res5.get('citations')}")
print(f"Facts returned: {len(res5.get('facts', []))}")
for f in res5.get('facts', [])[:3]:
    print(f"  - cit={f.get('citation')}, score={f.get('score')}, path={f.get('retrieval_path')}")
    print(f"    evidence: {f.get('evidence')[:120]}")

print("\n=== 4. CHAT EVALUATION: MULTI-TURN FOLLOW-UP ===")
# Turn 1
print("--- Turn 1: EX-01 ---")
q_turn1 = "Trong bài thi demo EX-01, phiếu S001 chọn A, C, C, D được bao nhiêu điểm?"
res_turn1 = call_chat(q_turn1)
print(f"Turn 1 Answer: {res_turn1.get('answer')[:150]}...")

# Turn 2
print("--- Turn 2: 'Vậy sinh viên thấy điểm đó ngay không?' ---")
history = [
    {"role": "user", "content": q_turn1},
    {"role": "assistant", "content": res_turn1.get("answer", "")}
]
q_turn2 = "Vậy sinh viên thấy điểm đó ngay không?"
res_turn2 = call_chat(q_turn2, history=history)
print(f"Latency: {res_turn2.get('client_elapsed_sec')}s")
print(f"Turn 2 Answer: {res_turn2.get('answer')}")
print(f"Citations: {res_turn2.get('citations')}")
for f in res_turn2.get('facts', [])[:3]:
    print(f"  - cit={f.get('citation')}, score={f.get('score')}, path={f.get('retrieval_path')}")
    print(f"    evidence: {f.get('evidence')[:120]}")

# Also test Q3 & Q4
print("\n=== 5. CHAT EVALUATION: Q3 (Attendance / EXCUSED) ===")
q3 = "Smart Classroom tính tỷ lệ chuyên cần thế nào, và xử lý EXCUSED ra sao?"
res3 = call_chat(q3)
print(f"Latency: {res3.get('client_elapsed_sec')}s")
print(f"Answer: {res3.get('answer')}")
print(f"Citations: {res3.get('citations')}")

print("\n=== 6. CHAT EVALUATION: Q4 (Công bố điểm OCR) ===")
q4 = "Điểm OCR của sinh viên có được công bố ngay sau khi chấm nháp không?"
res4 = call_chat(q4)
print(f"Latency: {res4.get('client_elapsed_sec')}s")
print(f"Answer: {res4.get('answer')}")
print(f"Citations: {res4.get('citations')}")

# Save full results
all_chat_results = {
    "q1": res1,
    "q2": res2,
    "q5_out_of_domain": res5,
    "multi_turn": {
        "turn1": res_turn1,
        "turn2": res_turn2
    },
    "q3": res3,
    "q4": res4
}

with open("scratch/step4_chat_results.json", "w", encoding="utf-8") as f:
    json.dump(all_chat_results, f, ensure_ascii=False, indent=2)

print("\nAll chat results saved to scratch/step4_chat_results.json")
