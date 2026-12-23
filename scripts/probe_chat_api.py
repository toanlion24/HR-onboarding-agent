"""Probe real chat calls without an additional LLM judge."""
import argparse
import json
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path
from time import perf_counter

import httpx

ROOT = Path(__file__).resolve().parents[1]


def run(base_url, output):
    selected = {"holiday_long_vi", "pension_provider_vi", "pension_defer_en",
                "cycle_limit_en", "holiday_entitlement_vi", "pension_grade_en"}
    fixtures = json.loads((ROOT / "tests/fixtures/graph_retrieval_gold.json").read_text(encoding="utf-8"))
    cases = [c for c in fixtures if c["id"] in selected]
    results = []
    with httpx.Client(base_url=base_url, timeout=100) as client:
        client.get("/api/health").raise_for_status()
        def probe(case):
            started = perf_counter()
            try:
                response = client.post("/api/chat", json={"message": case["question"]})
                body = response.json()
                row = {"id": case["id"], "http_status": response.status_code,
                       "seconds": round(perf_counter() - started, 2),
                       "answer_received": bool(body.get("answer"))}
                if response.is_success:
                    row["timing"] = {key: body.get("retrieval", {}).get(key)
                                     for key in ("graph_ms", "llm_ms", "attempts", "request_id")}
                else:
                    row.update({key: body.get(key) for key in
                                ("code", "attempts", "provider_status", "request_id")})
                return row
            except (httpx.HTTPError, ValueError) as exc:
                return {"id": case["id"], "error_type": type(exc).__name__,
                        "seconds": round(perf_counter() - started, 2)}
        with ThreadPoolExecutor(max_workers=2) as pool:
            for future in as_completed([pool.submit(probe, case) for case in cases]):
                row = future.result()
                results.append(row)
                print(json.dumps(row), flush=True)
                output.parent.mkdir(parents=True, exist_ok=True)
                output.write_text(json.dumps({"concurrency": 2, "cases": results}, indent=2) + "\n", encoding="utf-8")
    return results


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--base-url", default="http://127.0.0.1:8060")
    parser.add_argument("--output", type=Path, default=ROOT / "data/graph_optimization/api_stability.json")
    args = parser.parse_args()
    run(args.base_url, args.output)
