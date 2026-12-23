import json
from pathlib import Path
import httpx
from app.rag.graph_search import phrase
from app.rag.models import GraphFact
from app.rag.policy_support import fallback_candidates
from app.rag.retrieval_plan import Requirement

out=Path(__file__).parent
results={}
def add(case,passed,detail,layer="contract"):
    results[case]={"status":"PASS" if passed else "FAIL","observed":detail,"layer":layer}
same=["Xin nghỉ phép trên 10 ngày thì phải báo trước bao lâu?","Xin nghi phep tren 10 ngay thi phai bao truoc bao lau?"]
norm=[phrase(v) for v in same]
add("PLAN-04",norm[0]==norm[1] and "tren 10 ngay" in norm[0],f"Chuẩn hóa đồng nhất và giữ qualifier: {norm}")
holiday=GraphFact("Annual leave","RECORDED_IN","HiBob","benefits/taking_holiday.md","Taking Holiday",
    evidence="Ensure that the holiday is placed into HiBob.",chunk_id="holiday",score=.85)
sick=GraphFact("Sick leave","RECORDED_IN","DMS","guides/welfare/sick_leave.md","Sick Leave",
    evidence="Refer to the Absence Policy in DMS for sick leave.",chunk_id="sick",score=.98)
selected=[x.source_doc for x in fallback_candidates([sick,holiday],[Requirement("h","What system do I use to book annual leave?")])]
add("CTX-04",selected==["benefits/taking_holiday.md"],f"DMS có retrieval score cao hơn nhưng fallback chọn {selected}.")
with httpx.Client(base_url="http://127.0.0.1:18764",timeout=30) as c:
    queries=("Who operates the workplace pension scheme?","Đơn vị nào vận hành chương trình hưu trí nội bộ?","pension_scheme.md")
    hits=[]
    for query in queries:
        r=c.get("/api/graph/search",params={"q":query,"limit":10})
        facts=r.json().get("facts",[])
        rank=next((i for i,f in enumerate(facts,1) if f["source_doc"]=="benefits/pension_scheme.md"),None)
        hits.append((r.status_code,rank,facts[rank-1].get("retrieval_path") if rank else None))
    outside=c.post("/api/chat",json={"message":"Does the handbook guarantee a company-funded cruise to Antarctica for retired workers?"})
    body=outside.json()
    got=body.get("answer","")
    refusal=(not body.get("sources") and any(v in got.casefold() for v in ("chưa tìm","không có","không tìm","no evidence","không thể")))
    if outside.is_success and all(h[0]==200 for h in hits):
        add("SEARCH-03",all(h[1] for h in hits) and refusal,
            f"EN, VI, tên tệp (HTTP, rank, path)={hits}; ngoài phạm vi: {got}","integration")
    else:
        results["SEARCH-03"]={"status":"BLOCKED","observed":f"HTTP probe variants={hits}; ngoài phạm vi trả {outside.status_code}.","layer":"integration"}
    data={"message":"Cái đó áp dụng khi nào?","history":[
        {"role":"user","content":"Chế độ hưu trí và chế độ hỗ trợ mua xe đạp đều có điều kiện tham gia phải không?"},
        {"role":"assistant","content":"Đúng, đây là hai chương trình có quy định riêng."}]}
    r=c.post("/api/chat",json=data); b=r.json()
    if r.is_success:
        t=b.get("retrieval",{})
        dialog=t.get("dialogue_resolution") or {}
        got=b.get("answer","")
        add("DIALOG-03",dialog.get("action")=="clarify" or (not b.get("sources") and "?" in got and ("nào" in got or "which" in got.casefold())),
            f"Action={dialog.get('action')}, phản hồi: {got}","e2e")
    else:
        results["DIALOG-03"]={"status":"BLOCKED","observed":f"API trả {r.status_code}, code={b.get('code')}.","layer":"e2e"}
(out/"final-probes.json").write_text(json.dumps(results,ensure_ascii=False,indent=2),encoding="utf-8")

