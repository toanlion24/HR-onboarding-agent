import urllib.request
import urllib.parse
import json
import time

QUERIES = [
    {
        "id": "Q1",
        "query": "Trong bài thi demo EX-01, phiếu S001 chọn A, C, C, D được bao nhiêu điểm?",
        "expected_answer": "7,5/10 điểm nháp",
        "expected_doc": "bao-cao-smart-classroom (1).pdf",
        "expected_page_or_chunk": "Trang 30 (chunk index 50)",
        "in_domain": True,
    },
    {
        "id": "Q2",
        "query": "Buổi học bắt đầu 08:00, server nhận lượt quét đúng 08:10 thì có bị tính đi muộn không?",
        "expected_answer": "PRESENT. Chỉ muộn khi vượt mốc 10 phút theo quy ước demo BR07",
        "expected_doc": "bao-cao-smart-classroom (1).pdf",
        "expected_page_or_chunk": "Trang 6 (chunk index 11, BR06/BR07)",
        "in_domain": True,
    },
    {
        "id": "Q3",
        "query": "Smart Classroom tính tỷ lệ chuyên cần thế nào, và xử lý EXCUSED ra sao?",
        "expected_answer": "(PRESENT + LATE) / số buổi CLOSED có sinh viên trong roster, loại EXCUSED khỏi mẫu số",
        "expected_doc": "bao-cao-smart-classroom (1).pdf",
        "expected_page_or_chunk": "Trang 5 (chunk index 9)",
        "in_domain": True,
    },
    {
        "id": "Q4",
        "query": "Điểm OCR của sinh viên có được công bố ngay sau khi chấm nháp không?",
        "expected_answer": "Chưa. AI chỉ tạo dữ liệu nhận dạng và điểm nháp; điểm chính thức sau APPROVED, sinh viên chỉ thấy khi PUBLISHED (BR12/D08)",
        "expected_doc": "bao-cao-smart-classroom (1).pdf",
        "expected_page_or_chunk": "Trang 6 hoặc 8 (chunk index 11 hoặc 15, BR12/D08)",
        "in_domain": True,
    },
    {
        "id": "Q5",
        "query": "Theo báo cáo Smart Classroom, nhân viên được nghỉ phép bao nhiêu ngày mỗi năm?",
        "expected_answer": "Không có bằng chứng trong tài liệu",
        "expected_doc": None,
        "expected_page_or_chunk": None,
        "in_domain": False,
    }
]

BASE_URL = "http://127.0.0.1:8061/api/graph/search"

results = []

for q_item in QUERIES:
    q = q_item["query"]
    url = f"{BASE_URL}?{urllib.parse.urlencode({'q': q, 'limit': 10})}"
    t0 = time.perf_counter()
    req = urllib.request.Request(url)
    with urllib.request.urlopen(req) as resp:
        duration_ms = (time.perf_counter() - t0) * 1000
        raw_body = resp.read().decode("utf-8")
        data = json.loads(raw_body)
    
    server_ms = data.get("execution_ms", 0.0)
    facts = data.get("facts", [])
    
    q_result = {
        "id": q_item["id"],
        "query": q,
        "in_domain": q_item["in_domain"],
        "expected": q_item["expected_answer"],
        "expected_loc": q_item["expected_page_or_chunk"],
        "http_client_ms": round(duration_ms, 2),
        "server_execution_ms": server_ms,
        "total_facts_returned": len(facts),
        "facts": []
    }
    
    for idx, f in enumerate(facts, 1):
        q_result["facts"].append({
            "rank": idx,
            "id": f.get("id"),
            "source_doc": f.get("source_doc"),
            "chunk_index": f.get("chunk_index"),
            "evidence": f.get("evidence"),
            "score": round(f.get("score") or 0.0, 4),
            "retrieval_path": f.get("retrieval_path"),
            "business_depth": f.get("business_depth")
        })
        
    results.append(q_result)

with open("scratch/step2_search_results.json", "w", encoding="utf-8") as out:
    json.dump(results, out, ensure_ascii=False, indent=2)

print("Finished evaluating 5 queries via HTTP /api/graph/search. Saved to scratch/step2_search_results.json")
