from pathlib import Path

path = Path("app/rag/graph_retrieval.py")
content = path.read_text(encoding="utf-8")

# In graph_retrieval.py:
# 1) Ensure depth is always 0 for direct facts
# 2) Seed collection takes valid_entity_seeds from h_trace, plus endpoints of hydrated facts
# 3) When a fact in BFS is already in evidence_by_key, keep shortest depth and provenance

target = """                for f in hydrated:
                    if total_candidates_retrieved >= self.config.max_total_candidates:
                        trace['stop_reason'] = 'candidate_budget'
                        break
                    k = stable_fact_key(f)
                    total_candidates_retrieved += 1
                    depth = 0 if f.retrieval_path == "neo4j_semantic_fact" else 1
                    origin = "semantic_fact" if depth == 0 else "semantic_entity"
                    seed_id = f.source_entity_id or f.target_entity_id or ""

                    if f.source_entity_id:
                        entity_to_parent_facts.setdefault(f.source_entity_id, []).append(k)
                    if f.target_entity_id:
                        entity_to_parent_facts.setdefault(f.target_entity_id, []).append(k)

                    if k in evidence_by_key:
                        existing = evidence_by_key[k]
                        if req.id not in existing.requirement_ids:
                            existing.requirement_ids.append(req.id)
                        existing.semantic_score = max(existing.semantic_score, f.score)
                    else:
                        evidence_by_key[k] = RetrievedEvidence(
                            fact=f,
                            requirement_ids=[req.id],
                            origin=origin,
                            seed_id=seed_id,
                            business_depth=depth,
                            parent_fact_keys=[],
                            semantic_score=f.score,
                        )

                # Collect seed entities for BFS
                req_seeds: list[str] = []
                for c in cands:
                    if c.kind == "entity":
                        req_seeds.append(c.identity)
                for f in hydrated:
                    if f.evidence_kind == 'document_passage':
                        continue
                    if f.source_entity_id and phrase(f.source_node) not in GENERIC_HUB_NAMES:
                        req_seeds.append(f.source_entity_id)
                    if f.target_entity_id and phrase(f.target_node) not in GENERIC_HUB_NAMES:
                        req_seeds.append(f.target_entity_id)
                for s in req_seeds:
                    if s not in all_seeds and len(all_seeds) < self.config.max_seed_entities:
                        all_seeds.append(s)"""

replacement = """                for f in hydrated:
                    if total_candidates_retrieved >= self.config.max_total_candidates:
                        trace['stop_reason'] = 'candidate_budget'
                        break
                    k = stable_fact_key(f)
                    total_candidates_retrieved += 1
                    depth = 0
                    origin = "semantic_fact"
                    seed_id = f.source_entity_id or f.target_entity_id or ""

                    if f.source_entity_id:
                        entity_to_parent_facts.setdefault(f.source_entity_id, []).append(k)
                    if f.target_entity_id:
                        entity_to_parent_facts.setdefault(f.target_entity_id, []).append(k)

                    if k in evidence_by_key:
                        existing = evidence_by_key[k]
                        if req.id not in existing.requirement_ids:
                            existing.requirement_ids.append(req.id)
                        existing.semantic_score = max(existing.semantic_score, f.score)
                        existing.business_depth = min(existing.business_depth, 0)
                    else:
                        evidence_by_key[k] = RetrievedEvidence(
                            fact=f,
                            requirement_ids=[req.id],
                            origin=origin,
                            seed_id=seed_id,
                            business_depth=0,
                            parent_fact_keys=[],
                            semantic_score=f.score,
                        )

                # Collect seed entities for BFS:
                # 1) Validated entity candidates (only valid entities become seeds)
                req_seeds: list[str] = []
                valid_seeds_from_trace = h_trace.get("valid_entity_seeds")
                if valid_seeds_from_trace is not None:
                    for eid in valid_seeds_from_trace:
                        if eid and eid not in req_seeds:
                            req_seeds.append(eid)
                else:
                    for c in cands:
                        if c.kind == "entity" and c.identity and c.identity not in req_seeds:
                            req_seeds.append(c.identity)

                # 2) Both endpoint entities of directly hydrated facts
                for f in hydrated:
                    if f.evidence_kind == 'document_passage':
                        continue
                    s_kind = f.source_metadata.get('kind', '') if isinstance(f.source_metadata, dict) else ''
                    t_kind = f.target_metadata.get('kind', '') if isinstance(f.target_metadata, dict) else ''
                    if f.source_entity_id and is_valid_bridge_entity(f.source_entity_id, f.source_node, s_kind):
                        if f.source_entity_id not in req_seeds:
                            req_seeds.append(f.source_entity_id)
                    if f.target_entity_id and is_valid_bridge_entity(f.target_entity_id, f.target_node, t_kind):
                        if f.target_entity_id not in req_seeds:
                            req_seeds.append(f.target_entity_id)

                for s in req_seeds:
                    if s not in all_seeds and len(all_seeds) < self.config.max_seed_entities:
                        all_seeds.append(s)"""

norm_content = content.replace("\r\n", "\n")
norm_target = target.replace("\r\n", "\n")
norm_replacement = replacement.replace("\r\n", "\n")

if norm_target not in norm_content:
    print("ERROR: Target 1 not found in graph_retrieval.py!")
else:
    norm_content = norm_content.replace(norm_target, norm_replacement, 1)
    print("SUCCESS: Target 1 replaced.")

# Target 2: in BFS loop, preserve shortest depth and parent facts when fact already seen
target_bfs = """                        if k not in evidence_by_key:
                            new_facts_in_layer += 1
                            evidence_by_key[k] = RetrievedEvidence(
                                fact=gf,
                                requirement_ids=[],
                                origin="bfs",
                                seed_id=seed_eid,
                                business_depth=depth,
                                parent_fact_keys=parent_keys,
                                semantic_score=0.0,
                            )"""

replacement_bfs = """                        if k not in evidence_by_key:
                            new_facts_in_layer += 1
                            evidence_by_key[k] = RetrievedEvidence(
                                fact=gf,
                                requirement_ids=[],
                                origin="bfs",
                                seed_id=seed_eid,
                                business_depth=depth,
                                parent_fact_keys=parent_keys,
                                semantic_score=0.0,
                            )
                        else:
                            # Preserve shortest depth and update provenance
                            existing = evidence_by_key[k]
                            existing.business_depth = min(existing.business_depth, depth)
                            for pk in parent_keys:
                                if pk not in existing.parent_fact_keys and pk != k:
                                    existing.parent_fact_keys.append(pk)"""

norm_target_bfs = target_bfs.replace("\r\n", "\n")
norm_replacement_bfs = replacement_bfs.replace("\r\n", "\n")

if norm_target_bfs not in norm_content:
    print("ERROR: Target 2 not found in graph_retrieval.py!")
else:
    norm_content = norm_content.replace(norm_target_bfs, norm_replacement_bfs, 1)
    print("SUCCESS: Target 2 replaced.")

path.write_text(norm_content, encoding="utf-8")
print("Saved updated graph_retrieval.py")
