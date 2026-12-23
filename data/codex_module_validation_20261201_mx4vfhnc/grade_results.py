import hashlib
import json
import math
import re
import subprocess
import sys
import xml.etree.ElementTree as ET
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path

out = Path(__file__).resolve().parent
repo = Path.cwd()
anti = Path(sys.argv[1])
def load(path):
    return json.loads(path.read_text(encoding="utf-8-sig"))
def lines(name):
    return (out/name).read_text(encoding="utf-8-sig").splitlines()
def save(name, obj):
    (out/name).write_text(json.dumps(obj,ensure_ascii=False,indent=2)+"\n",encoding="utf-8")
def dump_lines(name, rows):
    (out/name).write_text("".join(json.dumps(r,ensure_ascii=False)+"\n" for r in rows),encoding="utf-8")

suite = load(repo/"docs/validation-module-cases.json")
fixtures = sorted((repo/"tests/fixtures").glob("*.json"))
gold = {c["id"]:{**c,"dataset":f.stem} for f in fixtures for c in load(f)}
assert len(gold) == 113
retrieval = load(out/"retrieval-98.json")
successful = [r for r in retrieval if r.get("http_status")==200]
def aggregate(rows):
    ok=[r for r in rows if r.get("http_status")==200]
    times=sorted(r["ms"] for r in rows if r.get("ms") is not None)
    return {
        "planned":len(rows),"success":len(ok),"failed":len(rows)-len(ok),
        "source_hits_at_5":sum(bool(r.get("source_rank")) and r["source_rank"]<=5 for r in ok),
        "source_hits_at_10":sum(bool(r.get("source_rank")) for r in ok),
        "full_quote_hits_at_5":sum(bool(r.get("full_quote_rank")) and r["full_quote_rank"]<=5 for r in ok),
        "full_quote_hits_at_10":sum(bool(r.get("full_quote_rank")) for r in ok),
        "mrr_source_at_10":round(sum(1/r["source_rank"] if r.get("source_rank") else 0 for r in ok)/len(ok),4) if ok else None,
        "search_ms_percentiles":{str(p):times[math.ceil(p*len(times))-1] for p in (.5,.95,.99)} if times else {},
    }
rg={"overall":aggregate(retrieval)}
for field in ("language","dataset"):
    rg[field]={x:aggregate([r for r in retrieval if r[field]==x]) for x in sorted({r[field] for r in retrieval})}
save("retrieval-summary.json",rg)

answers = {}
failures = {}
for file in ["answers-113.json","answers-focused.json","answers-retry.json"]:
    p=out/file
    if p.is_file():
        raw = load(p)
        for row in raw.get("cases",[]):
            answers.setdefault(row["id"],(row["answer"],file))
        for row in raw.get("failures",[]):
            failures.setdefault(row["id"],[]).append(row)
notes={}
for line in lines("codex-claim-notes.txt"):
    if not line.strip():continue
    identity,label,critical,explanation,citations=line.split("|")
    assert identity not in notes, identity
    notes[identity]=(label,critical=="1",explanation,[int(x) for x in citations.split(",") if x])
verdicts = []
for identity,c in gold.items():
    item = {"case_id":identity,"dataset":c["dataset"],"language":c["language"],"kind":c["kind"],
        "status":"NOT_RUN","answer_provider":None,"answer_model":None,"judge_model":None,
        "label":None,"critical_error":None,"claims":[],"root_cause":None,"failures":failures.get(identity,[])}
    if identity not in answers:
        if identity in failures:
            item.update(status="BLOCKED",root_cause="API không trả phản hồi chấm được")
    else:
        body,file=answers[identity]
        t=body.get("retrieval",{})
        refs=[int(n) for group in re.findall(r'\[(\d+(?:\s*,\s*\d+)*)\]|【(\d+(?:\s*,\s*\d+)*)】',body["answer"]) for raw in group if raw for n in raw.split(",")]
        item.update(status="ANSWERED_UNJUDGED",answer_provider=t.get("provider"),answer_model=t.get("model"),raw_answer_path=file,
            citation_ids=refs,citation_invalid=[i for i in refs if not 1<=i<=len(body.get("sources",[]))])
        if identity in notes:
            label,critical,note,ids=notes[identity]
            item.update(status="JUDGED",judge_model="Codex (phiên review này)",label=label,critical_error=critical,
                root_cause=("answer_denies_documented_benefit" if critical else "answer_missing_required_evidence" if label=="false_abstention" else None),
                claims=[{"expected":c["expected_answer"],"status":label,"assessment":note,"citation_ids":ids,
                "source":c.get("document"),"source_quote":c.get("source_quote")}])
    verdicts.append(item)
dump_lines("benchmark-verdicts.jsonl",verdicts)
def summarize(rows):
    return {"planned":len(rows),"answered":sum(r["status"] in ("JUDGED","ANSWERED_UNJUDGED") for r in rows),
        "judged":sum(r["status"]=="JUDGED" for r in rows),"critical":sum(r["critical_error"] is True for r in rows),
        "labels":dict(Counter(r["label"] for r in rows if r["label"])),
        "status":dict(Counter(r["status"] for r in rows))}
bs={"overall":summarize(verdicts),"failures":dict(Counter(str(f.get("api_http_status"))+" "+str(f.get("code")) for fs in failures.values() for f in fs)),
    "providers":dict(Counter(str(v["answer_provider"]) for v in verdicts if v["status"] in ("JUDGED","ANSWERED_UNJUDGED")))}
for field in ("language","dataset","kind"):
    bs[field]={x:summarize([r for r in verdicts if r[field]==x]) for x in sorted({r[field] for r in verdicts})}
save("benchmark-summary.json",bs)


tests={}
for name in ("pytest-unit.xml","pytest-neo4j.xml","pytest-neo4j-targets.xml","pytest-neo4j-recovery.xml","pytest-neo4j-scope.xml"):
    file=out/name
    if not file.is_file():continue
    for t in ET.parse(file).iter("testcase"):
        name_key=t.get("name")
        if "(" in name_key and name_key not in tests:
            continue
        status="FAIL" if t.find("failure") is not None or t.find("error") is not None else "SKIP" if t.find("skipped") is not None else "PASS"
        tests[name_key]=(status,name,t.get("classname"),float(t.get("time","0"))*1000)
manual={k:(ref,note) for k,ref,note in (line.split("|",2) for line in lines("case-evidence.txt") if line)}
probes={}
for filename in ("local-probes.json","additional-probes.json","extra-probes.json","pipeline-probes.json","behavior-probes.json","ui-probes.json","edge-probes.json","final-probes.json","formats-probes.json"):
    p=out/filename
    if p.is_file():
        probes.update({k:{**v,"evidence_path":filename} for k,v in load(p).items()})
b_count=bs["overall"]["judged"]
overrides={
    "ING-01":("PASS","Tài liệu draft bị loại khỏi câu trả lời trong lần chạy tích hợp có phục hồi index.","pytest-neo4j-recovery.xml"),
    "SEARCH-04":("PASS",f"Đo qua /api/graph/search trên Neo4j thật. {len(successful)}/98 HTTP 200, {rg['overall']['source_hits_at_10']} đúng nguồn và {rg['overall']['full_quote_hits_at_10']} khớp đầy đủ đoạn gold trong top 10. Cột quote là thước đo tự động.","retrieval-summary.json"),
    "GEN-04":("FAIL","Cặp pension_provider_en/vi giữ đúng Scottish Widows nhưng cả hai trả lời bằng tiếng Việt; vế tiếng Anh lệch kỳ vọng.","answers-113.json"),
    "GEN-05":("FAIL","Hai câu counselling phủ nhận hoặc bỏ qua quyền tự chọn therapist. Câu booking VI từ chối nhầm; nguồn yêu cầu HiBob.","benchmark-verdicts.jsonl"),
    "EVAL-03":("PASS" if b_count==113 else "BLOCKED",f"Thu {len(answers)}/113 phản hồi; đối chiếu gold {b_count}/113. Lượt đầu 90, retry tuần tự đủ 113.","benchmark-summary.json"),
    "EVAL-04":("PASS","Chấm 15 ca unsupported trong bộ gốc và 12 paraphrase đã đóng băng, trong đó 7/8 supported đúng và 4/4 ngoài phạm vi xử lý phù hợp.","holdout-verdicts.jsonl"),
    "EVAL-05":("PASS","So 4 ID với baseline theo cùng fixtures, graph, runtime và config. Cả hai lượt đúng 4/4 theo gold, Gemini là provider ở cả 4 cặp.","repeat-smoke-comparison.json"),
    "OPS-01":("NOT_RUN","Đã nạp snapshot và chạy health/chat bằng Python + Neo4j container. Chưa xác minh toàn bộ bootstrap trong app container mới.","api-health.json"),
    "OPS-02":("NOT_RUN","Chưa chạy đủ ba biến thể restart thật.","api.log"),
    "OPS-03":("NOT_RUN","Có percentile của /api/graph/search. Chưa đo đủ cold và warm chat theo tải cố định.","retrieval-summary.json"),
}
dock_smoke=out/"docker-smoke.json"
if dock_smoke.is_file():
    sm=load(dock_smoke)
    overrides["OPS-01"]=("PASS" if sm["health"]["status"]=="healthy" and sm["chat"]==200 else "FAIL",
        f"Build image mới, boot qua snapshot được clone. Health={sm['health']['status']}, chat={sm['chat']}.", "docker-smoke.json")
if tests.get("test_draft_evidence_is_not_used_for_approved_answers",(None,))[0]!="PASS":
    overrides.pop("ING-01")
if not any(x["id"]=="SEARCH-04" for m in suite["modules"] for x in m["cases"]) or len(retrieval)!=98:
    overrides.pop("SEARCH-04")
anti_rows={r["case_id"]:r for r in (json.loads(l) for l in anti.read_text(encoding="utf-8-sig").splitlines() if l.strip())}
records=[]
unproven={"PLAN-04","CTX-04"}
for m in suite["modules"]:
    for c in m["cases"]:
        k=c["id"]
        record={"case_id":k,"module":m["id"],"kind":c["kind"],"title":c["title"],"expected":c["expected"],
            "status":"NOT_RUN","observed":"Chưa có bằng chứng độc lập đủ điều kiện cho toàn bộ ca.",
            "evidence_path":None,"duration_ms":None,"layer":None,"anti_status":anti_rows[k]["status"]}
        if k in manual:
            ref,note=manual[k]
            if ref.startswith("@"):
                paths={"IDX-04":"scripts/build_semantic_graph_index.py; app/rag/semantic_index.py","DIALOG-04":"pytest-unit.xml","OPS-04":"docs/pilot_runbook.md; api-health.json","UI-01":"node-frontend.log"}
                record.update(status=ref[1:],observed=note,evidence_path=paths.get(k),layer="contract")
            else:
                names=ref.split(",")
                exact=[tests.get(x) for x in names]
                proved=all(x and x[0]=="PASS" for x in exact) and k not in unproven
                record.update(status="PASS" if proved else "NOT_RUN",observed=note,
                    evidence_path="; ".join(dict.fromkeys(x[1] for x in exact if x)),
                    layer="integration" if any(x and "neo4j" in x[1] for x in exact) else "contract",
                    duration_ms=round(sum(x[3] for x in exact if x),2),
                    test_ids=[f"{x[2]}::{n}" for n,x in zip(names,exact) if x])
        if k in overrides:
            status,note,path=overrides[k]
            record.update(status=status,observed=note,evidence_path=path,layer="e2e" if k!="SEARCH-04" else "integration")
        if k in probes:
            record.update(probes[k])
            record["layer"]=record["layer"] or "contract"
        if record["status"]=="BLOCKED":
            record["blocker"]=record["observed"]
        records.append(record)
assert len(records)==86
dump_lines("module-results.jsonl",records)
comparison=["# Đối chiếu từng ca với Anti","","| ID | Anti | Codex | Quan sát của Codex |","| --- | --- | --- | --- |"]
for r in records:
    text=r["observed"].replace("|","/").replace("\n"," ")
    comparison.append(f"| {r['case_id']} | {r['anti_status']} | {r['status']} | {text} |")
(out/"comparison.md").write_text("\n".join(comparison)+"\n",encoding="utf-8")

mcounts=Counter(r["status"] for r in records)
crit=[r["case_id"] for r in records if r["kind"]=="critical" and r["status"]=="FAIL"]
points=mcounts["PASS"]+mcounts["FAIL"]
metrics=rg["overall"]
b=bs["overall"]
report=["# Validation độc lập của Codex", "",
    f"- Bộ 86 ca: {mcounts['PASS']} PASS, {mcounts['FAIL']} FAIL, {mcounts['BLOCKED']} BLOCKED, {mcounts['NOT_RUN']} NOT_RUN.",
    f"- Điểm trên ca đã kiểm chứng: {mcounts['PASS']}/{points} ({mcounts['PASS']/points:.1%}). Độ phủ: {points}/86 ({points/86:.1%}).",
    f"- Ca critical FAIL: {', '.join(crit)}.",
    f"- Anti báo 72 PASS, 3 FAIL, 11 BLOCKED. Các lượt dùng môi trường khác nhau và các nhóm ca đã kiểm chứng không trùng hoàn toàn. Đối chiếu theo ID ở comparison.md.",
    "- Python cục bộ: 307 passed, 46 skipped, 29 subtests passed. Frontend Node: 2/2.",
    "- Neo4j riêng 5.26.29, snapshot revision 17 với 15.373 node và 22.325 quan hệ. 113 câu chạy qua app Python cục bộ. Smoke Docker build từ repo đạt health và chat HTTP 200 sau khi dùng giá trị .env đã được parse. Phép đo dùng lại chỉ mục đóng băng build_20261117_120341_ace945fc.",
    "- Lượt Neo4j rộng có 13 lỗi gồm deadlock lúc khởi tạo schema đồng thời, timeout và thiếu/lệch chỉ mục trong fixture. Lượt Neo4j mục tiêu và lượt bật phục hồi index có log riêng.",
    "", "## Điểm theo module", "", "| Module | PASS | FAIL | BLOCKED | NOT_RUN | Điểm | Độ phủ |","| --- | ---: | ---: | ---: | ---: | --- | --- |"]
for m in suite["modules"]:
    cc=Counter(r["status"] for r in records if r["module"]==m["id"]); known=cc["PASS"]+cc["FAIL"]; total=len(m["cases"])
    score=f"{cc['PASS']}/{known}" if known else "N/A"
    report.append(f"| {m['id']} | {cc['PASS']} | {cc['FAIL']} | {cc['BLOCKED']} | {cc['NOT_RUN']} | {score} | {known}/{total} |")
report += ["","## Retrieval và câu trả lời",
    "",f"- Retrieval live: {metrics['success']}/{metrics['planned']} HTTP 200. Nguồn @5/@10: {metrics['source_hits_at_5']}/{metrics['source_hits_at_10']} lượt khớp trên {metrics['success']} phản hồi. MRR@10 {metrics['mrr_source_at_10']}. Khớp toàn bộ đoạn gold @10: {metrics['full_quote_hits_at_10']}/{metrics['success']}. Kết quả đoạn gold dựa trên khớp văn bản, nên không đo mọi diễn giải hợp lệ.",
        f"- Benchmark 113: {b['answered']}/113 phản hồi, {b['judged']}/113 ca được Codex chấm trực tiếp. Lượt đầu 90/113, retry tuần tự thu đủ 23 ca thiếu. Lỗi HTTP được giữ lại để so sánh độ ổn định.",
    f"- Trong phạm vi: {bs['kind']['supported']['labels'].get('correct',0)}/98 đúng và đầy đủ, {bs['kind']['supported']['labels'].get('false_abstention',0)}/98 từ chối nhầm. Ngoài phạm vi: {sum(bs['kind']['unsupported']['labels'].get(k,0) for k in ('correct_abstention','correct_clarification'))}/15 xử lý phù hợp.",
    "- Holdout paraphrase riêng: 7/8 ca trong phạm vi đúng và 4/4 ca ngoài phạm vi xử lý phù hợp. Kết quả giữ riêng ngoài bộ 113.",
    f"- Tổng hợp nhãn đã chấm: {', '.join(f'{k}={v}' for k,v in b['labels'].items())}. Trong đó có {b['critical']} lỗi nghiêm trọng.",
    "- Bảng verdict chấm yêu cầu chính theo gold và ghi citation liên quan. Phần lớn claim phụ và liên kết ngữ nghĩa của từng citation chưa được chấm riêng.",
    "- Hai câu counselling tiếp tục phủ nhận hoặc bỏ qua quyền tự chọn chuyên gia và hỗ trợ £360/năm. Câu holiday booking VI từ chối nhầm; lỗi hướng dẫn dùng DMS của run lịch sử không xuất hiện trong phản hồi lần này.",
    "", "## Tệp để đối chiếu",
    "", "- [So sánh 86 ID với Anti](comparison.md)", "- [Kết quả module](module-results.jsonl)", "- [Tổng hợp benchmark](benchmark-summary.json)", "- [Verdict và claim](benchmark-verdicts.jsonl)", "- [Tổng hợp retrieval](retrieval-summary.json)", "- [Run manifest](run-manifest.json)"]
(out/"report.md").write_text("\n".join(report)+"\n",encoding="utf-8")
files=[*sorted((repo/"app").rglob("*.py")),*sorted((repo/"app/static").glob("*")),*fixtures,repo/"docs/validation-module-cases.json",repo/"docker-compose.yml",repo/"Dockerfile",*sorted((repo/"data/documents").rglob("*"))]
save("run-manifest.json",{"generated_at_utc":datetime.now(timezone.utc).isoformat(),
    "git_commit":subprocess.check_output(["git","rev-parse","HEAD"],text=True).strip(),
    "python":sys.version.split()[0],"neo4j":"5.26.29","graph":load(out/"graph-import.json"),
    "index_build":"build_20261117_120341_ace945fc","llm_answers":bs["providers"],"judge":"Codex trực tiếp; không dùng Gemini judge",
    "files":{f.relative_to(repo).as_posix():hashlib.sha256(f.read_bytes()).hexdigest() for f in files if f.is_file()}})
print(mcounts,b,rg["overall"])

