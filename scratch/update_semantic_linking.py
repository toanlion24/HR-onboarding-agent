from pathlib import Path

path = Path("app/rag/semantic_linking.py")
content = path.read_text(encoding="utf-8")

target = """    # 2. Hydrate Entity adjacency facts
    if entity_ids_to_hydrate:
        entity_rows = tx.run(
            HYDRATE_ENTITIES,
            scope=scope,
            entity_ids=entity_ids_to_hydrate,
            status=status,
            as_of=as_of,
            ambiguous=ambiguous_sources,
            limit=min(200, len(entity_ids_to_hydrate) * 20),
        ).data()

        found_eids = set()
        for r in entity_rows:
            row_data = hydrated_fact_row(r)
            eid = r.get("seed_entity_id")
            found_eids.add(eid)
            sc = candidate_score_by_entity_id.get(eid, 1.0)
            gf = row_to_graph_fact(row_data, score=sc, retrieval_path="neo4j_semantic_entity")
            gf.seed_id = str(eid)
            gf.business_depth = 1
            hydrated_facts.append(gf)

        trace["hydrated_entities_facts"] = len(entity_rows)
        missing_eids = set(entity_ids_to_hydrate) - found_eids
        if missing_eids:
            trace["invalid_or_missing_ids"].extend([f"entity:{eid}" for eid in sorted(missing_eids)])"""

replacement = """    # 2. Validate Entity candidates for BFS seeding (WITHOUT expanding adjacent facts)
    if entity_ids_to_hydrate:
        valid_seeds, v_trace = validate_semantic_entities(
            [c for c in candidates if c.kind == "entity"],
            tx,
            scope=scope,
            as_of=as_of,
            status=status,
            ambiguous_sources=ambiguous_sources,
        )
        trace["valid_entity_seeds"] = valid_seeds
        trace["invalid_or_missing_ids"].extend(v_trace.get("invalid_or_missing_ids", []))"""

# Normalize line endings for replacement
norm_content = content.replace("\r\n", "\n")
norm_target = target.replace("\r\n", "\n")
norm_replacement = replacement.replace("\r\n", "\n")

if norm_target not in norm_content:
    print("ERROR: Target not in content!")
else:
    new_content = norm_content.replace(norm_target, norm_replacement, 1)
    path.write_text(new_content, encoding="utf-8")
    print("SUCCESS: Updated semantic_linking.py successfully!")
