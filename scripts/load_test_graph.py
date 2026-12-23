"""Bounded live Graph Search concurrency test; never invokes the LLM."""
import argparse
import json
import statistics
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import httpx

ROOT = Path(__file__).resolve().parents[1]


def percentile(times, p):
    return round(sorted(times)[min(len(times)-1, int(p*len(times)))], 2) if times else None


def run(base_url, concurrency=6, output=None):
    cases = []
    for file in ("graph_retrieval_gold.json", "graph_retrieval_holdout.json"):
        cases += json.loads((ROOT / "tests/fixtures" / file).read_text(encoding="utf-8"))
    stop = threading.Event()
    health = []
    with httpx.Client(base_url=base_url, timeout=60) as client:
        def probe():
            while not stop.is_set():
                t = time.perf_counter()
                try:
                    r = client.get("/api/health")
                    health.append({"status":r.status_code,"ms":(time.perf_counter()-t)*1000})
                except httpx.HTTPError:
                    health.append({"status":0,"ms":(time.perf_counter()-t)*1000})
                stop.wait(.2)
        def search(case):
            t = time.perf_counter()
            try:
                r = client.get("/api/graph/search", params={"q":case["question"]})
                body = r.json()
                return {"id":case["id"],"status":r.status_code,"ms":round((time.perf_counter()-t)*1000,2),
                        "facts":len(body.get("facts",[])),"strategy":body.get("strategy")}
            except httpx.HTTPError as exc:
                return {"id":case["id"],"status":0,"error":type(exc).__name__,"ms":round((time.perf_counter()-t)*1000,2)}
        health_thread = threading.Thread(target=probe)
        health_thread.start()
        try:
            with ThreadPoolExecutor(max_workers=concurrency) as pool:
                results = list(pool.map(search,cases))
        finally:
            stop.set()
            health_thread.join()
        smoke = {"health":client.get("/api/health").json(),
                 "compare_removed":client.post("/api/compare",json={"message":"test"}).status_code==404,
                 "strategy_rejected":client.post("/api/chat",json={"message":"test","strategy":"old"}).status_code==422,
                 "node_filter":client.get("/api/graph/nodes",params={"label":"Benefit","tag":"technology"}).json()}
    report = {"requests":len(results),"concurrency":concurrency,
              "errors":sum(r["status"]!=200 or r.get("strategy")!="graph" for r in results),
              "latency_ms_p50":percentile([r["ms"] for r in results],.5),
              "latency_ms_p95":percentile([r["ms"] for r in results],.95),
              "health_errors":sum(r["status"]!=200 for r in health),
              "health_p95_ms":percentile([r["ms"] for r in health],.95),"health_probes":len(health),
              "smoke":smoke,"cases":results}
    output = output or ROOT / "data/graph_optimization/concurrency_neo4j_primary.json"
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(report,ensure_ascii=False,indent=2)+"\n",encoding="utf-8")
    return report


if __name__ == "__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--base-url",default="http://127.0.0.1:8060")
    parser.add_argument("--concurrency",type=int,default=6)
    parser.add_argument("--output",type=Path)
    args=parser.parse_args()
    report=run(args.base_url,args.concurrency,args.output)
    print(json.dumps({k:v for k,v in report.items() if k not in {"cases","smoke"}},ensure_ascii=False,indent=2))
