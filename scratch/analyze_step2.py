import sys
sys.stdout.reconfigure(encoding='utf-8')
import json

with open("scratch/step2_search_results.json", encoding="utf-8") as f:
    results = json.load(f)

for r in results:
    print(f"\n==========================================")
    print(f"[{r['id']}] {r['query']}")
    print(f"Expected: {r['expected']} ({r['expected_loc']})")
    print(f"Server execution: {r['server_execution_ms']}ms | HTTP client: {r['http_client_ms']}ms | Facts returned: {r['total_facts_returned']}")
    
    first_correct_rank = None
    for f in r["facts"]:
        rank = f["rank"]
        doc = f["source_doc"]
        chunk = f["chunk_index"]
        score = f["score"]
        path = f["retrieval_path"]
        depth = f["business_depth"]
        ev = f["evidence"]
        
        # Check if fact answers the question
        is_match = False
        if r["id"] == "Q1" and "7,5" in ev and "S001" in ev:
            is_match = True
        elif r["id"] == "Q2" and ("BR07" in ev or ("received_at" in ev and "10 phút" in ev and "PRESENT" in ev)):
            is_match = True
        elif r["id"] == "Q3" and ("chuyên cần" in ev.lower() and "roster" in ev.lower()):
            is_match = True
        elif r["id"] == "Q4" and ("BR12" in ev or ("PUBLISHED" in ev and "APPROVED" in ev) or ("điểm nháp" in ev and "công bố" in ev.lower())):
            is_match = True
            
        if is_match and first_correct_rank is None:
            first_correct_rank = rank
            
        mark = " *** [CORRECT ANSWER]" if is_match else ""
        print(f"  Rank {rank}: score={score:.4f}, doc={doc}, chunk={chunk}, depth={depth}, path={path}{mark}")
        print(f"    Snippet: {ev[:140].replace(chr(10), ' ')}")

    if r["in_domain"]:
        print(f"--> FIRST CORRECT PASSAGE RANK: {first_correct_rank} (Top 10)")
    else:
        # Out of domain check
        print(f"--> OUT OF DOMAIN QUERY: Returned {len(r['facts'])} candidates.")
        orchid_found = any("orchid" in (f["source_doc"] or "").lower() or "orchid" in (f["evidence"] or "").lower() for f in r["facts"])
        print(f"    Orchid doc leaked in search results? {'YES (FAIL)' if orchid_found else 'NO (PASS)'}")
