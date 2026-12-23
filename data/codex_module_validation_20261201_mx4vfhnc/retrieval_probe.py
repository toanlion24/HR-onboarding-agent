import json,time
from collections import defaultdict
from pathlib import Path
import httpx

out=Path(__file__).parent
gold=[{**c,"dataset":p.stem} for p in sorted(Path("tests/fixtures").glob("*.json")) for c in json.loads(p.read_text(encoding="utf-8-sig")) if c["kind"]=="supported"]
def fold(s): return " ".join(str(s or "").casefold().split())
rows=[]
with httpx.Client(base_url="http://127.0.0.1:18764",timeout=18) as api:
    for c in gold:
        started=time.perf_counter()
        row={k:c[k] for k in ("id","dataset","language","document")}
        try:
            r=api.get("/api/graph/search",params={"q":c["question"],"limit":10})
            payload=r.json()
            row.update(http_status=r.status_code, ms=round((time.perf_counter()-started)*1000,1))
            if r.is_success:
                facts=payload["facts"]
                quote=fold(c.get("source_quote"))
                row["source_rank"]=next((i for i,f in enumerate(facts,1) if f["source_doc"]==c["document"]),None)
                row["full_quote_rank"]=next((i for i,f in enumerate(facts,1) if f["source_doc"]==c["document"] and quote and any(quote in fold(f.get(k)) for k in ("evidence","chunk_context"))),None)
                row["sources"]=[f["source_doc"] for f in facts]
            else:
                row.update(code=payload.get("code"),detail=payload.get("detail"))
        except httpx.HTTPError as exc:
            row["error"]=type(exc).__name__
        rows.append(row)
        (out/"retrieval-98.json").write_text(json.dumps(rows,ensure_ascii=False,indent=2),encoding="utf-8")
print(f"Collected {len(rows)} rows.")
