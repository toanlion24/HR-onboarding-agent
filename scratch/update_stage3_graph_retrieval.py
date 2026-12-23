from pathlib import Path

path = Path("app/rag/graph_retrieval.py")
content = path.read_text(encoding="utf-8")

# 1. Update BATCH_ENTITY_ADJACENCY
target_cypher = """# Parameterized batch adjacency Cypher query for BFS expansion
BATCH_ENTITY_ADJACENCY = \"\"\"
UNWIND $entity_ids AS eid
MATCH (e:HRGraphV2:Entity {scope:$scope, entity_id:eid})
CALL (e) {
  MATCH (e)-[:SUBJECT_OF]->(f:HRGraphV2:Fact {scope:$scope})
  RETURN f, 'forward' AS direction
  UNION
  MATCH (e)<-[:OBJECT]-(f:HRGraphV2:Fact {scope:$scope})
  RETURN f, 'reverse' AS direction
}
WITH DISTINCT f, e, direction
MATCH (d:HRGraphV2:Document {scope:$scope})-[:CONTAINS]->(c:HRGraphV2:Chunk {scope:$scope})-[:SUPPORTS]->(f)
MATCH (s:HRGraphV2:Entity {scope:$scope})-[:SUBJECT_OF]->(f)-[:OBJECT]->(t:HRGraphV2:Entity {scope:$scope})
WHERE f.status=$status AND c.status=$status AND d.status=$status
  AND coalesce(f.review_status,'')<>'quarantined'
  AND coalesce(d.effective_from,'')<=$as_of AND coalesce(c.effective_from,'')<=$as_of
  AND coalesce(f.evidence,'')<>'' AND coalesce(f.chunk_id,'')<>''
  AND f.chunk_id=c.chunk_id AND f.source_doc=c.source AND f.version=c.version
  AND f.document_id=d.document_id AND f.version=d.version AND NOT f.source_doc IN $ambiguous
RETURN properties(f) AS row,
       s.entity_id AS s_id, s.name AS s_name, s.kind AS s_kind, s.metadata_json AS s_metadata,
       t.entity_id AS t_id, t.name AS t_name, t.kind AS t_kind, t.metadata_json AS t_metadata,
       c.content AS chunk_context, direction,
       e.entity_id AS seed_entity_id
ORDER BY row.id
LIMIT $limit
\"\"\""""

replacement_cypher = """# Parameterized batch adjacency Cypher query for BFS expansion with per-entity limits and stable ordering
BATCH_ENTITY_ADJACENCY = \"\"\"
UNWIND $entity_ids AS eid
MATCH (e:HRGraphV2:Entity {scope:$scope, entity_id:eid})
CALL (e) {
  MATCH (e)-[:SUBJECT_OF]->(f:HRGraphV2:Fact {scope:$scope})
  RETURN f, 'forward' AS direction
  UNION
  MATCH (e)<-[:OBJECT]-(f:HRGraphV2:Fact {scope:$scope})
  RETURN f, 'reverse' AS direction
}
WITH DISTINCT f, e, direction
MATCH (d:HRGraphV2:Document {scope:$scope})-[:CONTAINS]->(c:HRGraphV2:Chunk {scope:$scope})-[:SUPPORTS]->(f)
MATCH (s:HRGraphV2:Entity {scope:$scope})-[:SUBJECT_OF]->(f)-[:OBJECT]->(t:HRGraphV2:Entity {scope:$scope})
WHERE f.status=$status AND c.status=$status AND d.status=$status
  AND coalesce(f.review_status,'')<>'quarantined'
  AND coalesce(d.effective_from,'')<=$as_of AND coalesce(c.effective_from,'')<=$as_of
  AND coalesce(f.evidence,'')<>'' AND coalesce(f.chunk_id,'')<>''
  AND f.chunk_id=c.chunk_id AND f.source_doc=c.source AND f.version=c.version
  AND f.document_id=d.document_id AND f.version=d.version AND NOT f.source_doc IN $ambiguous
WITH e, f, s, t, c, direction
ORDER BY f.id
WITH e, collect({
  row: properties(f),
  s_id: s.entity_id, s_name: s.name, s_kind: s.kind, s_metadata: s.metadata_json,
  t_id: t.entity_id, t_name: t.name, t_kind: t.kind, t_metadata: t.metadata_json,
  chunk_context: c.content, direction: direction, seed_entity_id: e.entity_id
}) AS all_entity_rows
WITH e, size(all_entity_rows) AS total_entity_facts,
     all_entity_rows[coalesce($entity_offsets[e.entity_id], 0)..coalesce($entity_offsets[e.entity_id], 0) + $per_entity_limit] AS entity_rows
UNWIND entity_rows AS item
RETURN item.row AS row,
       item.s_id AS s_id, item.s_name AS s_name, item.s_kind AS s_kind, item.s_metadata AS s_metadata,
       item.t_id AS t_id, item.t_name AS t_name, item.t_kind AS t_kind, item.t_metadata AS t_metadata,
       item.chunk_context AS chunk_context, item.direction AS direction,
       item.seed_entity_id AS seed_entity_id,
       total_entity_facts
ORDER BY seed_entity_id, row.id
LIMIT $limit
\"\"\""""

norm_content = content.replace("\r\n", "\n")
norm_target_cypher = target_cypher.replace("\r\n", "\n")
norm_rep_cypher = replacement_cypher.replace("\r\n", "\n")

assert norm_target_cypher in norm_content, "Target Cypher not found!"
norm_content = norm_content.replace(norm_target_cypher, norm_rep_cypher, 1)
print("Updated BATCH_ENTITY_ADJACENCY query.")

# 2. Update fair seed allocation and BFS loop with per-entity budget, tracking, cycle avoidance
target_body = """        # 5. Hydrate candidates from Neo4j and perform BFS expansion
        evidence_by_key: dict[str, RetrievedEvidence] = {}
        entity_to_parent_facts: dict[str, list[str]] = {}
        all_seeds: list[str] = []
        visited_entities: set[str] = set()
        adjacency_calls = 0
        total_candidates_retrieved = 0

        # Execute read transaction with remaining deadline
        def _read_transaction(tx):
            nonlocal adjacency_calls, total_candidates_retrieved
            # Pre-hydration: get ambiguous document sources
            ambiguous = get_ambiguous_document_sources(tx, scope=self.scope, status=status, as_of=as_of)
            trace["ambiguous_sources"] = ambiguous

            # Hydrate candidates with unified filters
            for req, cands in req_candidates_list:
                if time.monotonic() >= deadline:
                    trace["stop_reason"] = "deadline"
                    break

                if not cands:
                    continue

                if total_candidates_retrieved >= self.config.max_total_candidates:
                    trace["stop_reason"] = "candidate_budget"
                    break

                hydrated, h_trace = hydrate_semantic_candidates(
                    cands,
                    tx,
                    scope=self.scope,
                    as_of=as_of,
                    status=status,
                    ambiguous_sources=ambiguous,
                )
                trace["queries_executed"].append({
                    "type": "hydration",
                    "requirement_id": req.id,
                    "hydrated_facts": h_trace.get("hydrated_facts", 0),
                    "hydrated_entities_facts": h_trace.get("hydrated_entities_facts", 0),
                })

                for f in hydrated:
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
                        all_seeds.append(s)

            # BFS expansion if enabled
            bfs_start = time.monotonic()
            if active_strategy == "embedding_bfs" and all_seeds and self.config.max_business_depth >= 1:
                frontier = list(all_seeds)[:self.config.max_frontier_entities]
                depth = 1
                while frontier and depth <= self.config.max_business_depth:
                    if time.monotonic() >= deadline:
                        trace["stop_reason"] = "deadline"
                        break
                    if adjacency_calls >= self.config.max_adjacency_calls:
                        trace["stop_reason"] = "query_budget"
                        break
                    if total_candidates_retrieved >= self.config.max_total_candidates:
                        trace["stop_reason"] = "candidate_budget"
                        break

                    # Entities to expand in this round
                    expand_batch = [eid for eid in frontier if eid not in visited_entities]
                    if not expand_batch:
                        break

                    for eid in expand_batch:
                        visited_entities.add(eid)

                    rem_limit = min(
                        self.config.max_candidates_per_entity * len(expand_batch),
                        self.config.max_total_candidates - total_candidates_retrieved,
                    )
                    adj_start = time.monotonic()
                    raw_adj_rows = tx.run(
                        BATCH_ENTITY_ADJACENCY,
                        scope=self.scope,
                        entity_ids=expand_batch,
                        status=status,
                        as_of=as_of,
                        ambiguous=ambiguous,
                        limit=rem_limit,
                    ).data()
                    adjacency_calls += 1
                    adj_elapsed_ms = round((time.monotonic() - adj_start) * 1000, 2)
                    trace["queries_executed"].append({
                        "type": "batch_adjacency",
                        "depth": depth,
                        "entity_ids": expand_batch,
                        "results_count": len(raw_adj_rows),
                        "elapsed_ms": adj_elapsed_ms,
                    })

                    next_frontier: list[str] = []
                    new_facts_in_layer = 0

                    for r in raw_adj_rows:
                        total_candidates_retrieved += 1
                        row_data = hydrated_fact_row(r)
                        gf = row_to_graph_fact(row_data, score=0.0, retrieval_path="neo4j_bfs")
                        gf.business_depth = depth
                        seed_eid = r.get("seed_entity_id", "")
                        gf.seed_id = seed_eid
                        k = stable_fact_key(gf)

                        seed_parents = entity_to_parent_facts.get(seed_eid, [])
                        parent_keys = list(dict.fromkeys(pk for pk in seed_parents if pk != k))

                        if k not in evidence_by_key:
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
                                    existing.parent_fact_keys.append(pk)

                        # Check bridge entity on the other end
                        if gf.evidence_kind == 'document_passage':
                            continue
                        s_id, s_name, s_kind = r.get("s_id", ""), r.get("s_name", ""), r.get("s_kind", "")
                        t_id, t_name, t_kind = r.get("t_id", ""), r.get("t_name", ""), r.get("t_kind", "")
                        bridge_id, b_name, b_kind = (t_id, t_name, t_kind) if s_id == seed_eid else (s_id, s_name, s_kind)

                        if (
                            bridge_id
                            and bridge_id not in visited_entities
                            and is_valid_bridge_entity(bridge_id, b_name, b_kind)
                            and bridge_id not in next_frontier
                        ):
                            next_frontier.append(bridge_id)
                            entity_to_parent_facts.setdefault(bridge_id, []).append(k)

                    trace["depth_reached"] = max(trace["depth_reached"], depth)
                    if not raw_adj_rows and not next_frontier:
                        trace["stop_reason"] = "no_new_admissible_evidence"
                        break

                    if not next_frontier:
                        trace["stop_reason"] = "frontier_exhausted"
                        break

                    depth += 1
                    frontier = next_frontier[:self.config.max_frontier_entities]

                if depth > self.config.max_business_depth:
                    trace["stop_reason"] = "max_depth"
                trace["bfs_elapsed_ms"] = round((time.monotonic() - bfs_start) * 1000, 2)"""

replacement_body = """        # 5. Hydrate candidates from Neo4j and perform BFS expansion
        evidence_by_key: dict[str, RetrievedEvidence] = {}
        entity_to_parent_facts: dict[str, list[str]] = {}
        all_seeds: list[str] = []
        visited_entities: set[str] = set()
        fully_explored_entities: set[str] = set()
        partially_explored_entities: set[str] = set()
        entity_offsets: dict[str, int] = {}
        adjacency_calls = 0
        total_candidates_retrieved = 0
        db_rows_read = 0
        duplicate_facts_count = 0

        # Execute read transaction with remaining deadline
        def _read_transaction(tx):
            nonlocal adjacency_calls, total_candidates_retrieved, db_rows_read, duplicate_facts_count
            # Pre-hydration: get ambiguous document sources
            ambiguous = get_ambiguous_document_sources(tx, scope=self.scope, status=status, as_of=as_of)
            trace["ambiguous_sources"] = ambiguous

            # Hydrate candidates with unified filters
            req_seeds_by_id: dict[str, list[str]] = {}
            for req, cands in req_candidates_list:
                if time.monotonic() >= deadline:
                    trace["stop_reason"] = "deadline"
                    break

                if not cands:
                    continue

                if total_candidates_retrieved >= self.config.max_total_candidates:
                    trace["stop_reason"] = "candidate_budget"
                    break

                hydrated, h_trace = hydrate_semantic_candidates(
                    cands,
                    tx,
                    scope=self.scope,
                    as_of=as_of,
                    status=status,
                    ambiguous_sources=ambiguous,
                )
                db_rows_read += h_trace.get("hydrated_facts", 0)
                trace["queries_executed"].append({
                    "type": "hydration",
                    "requirement_id": req.id,
                    "hydrated_facts": h_trace.get("hydrated_facts", 0),
                    "hydrated_entities_facts": h_trace.get("hydrated_entities_facts", 0),
                })

                for f in hydrated:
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
                        duplicate_facts_count += 1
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

                # Collect seed entities for BFS per requirement
                req_seeds: list[str] = []
                # 1) Validated entity candidates (only valid entities become seeds)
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

                req_seeds_by_id[req.id] = req_seeds

            # Fair round-robin seed allocation across requirements up to max_seed_entities
            max_seeds = self.config.max_seed_entities
            active_req_ids = [r.id for r in requirements if req_seeds_by_id.get(r.id)]
            while active_req_ids and len(all_seeds) < max_seeds:
                next_active = []
                for rid in active_req_ids:
                    seeds_list = req_seeds_by_id[rid]
                    while seeds_list:
                        s = seeds_list.pop(0)
                        if s not in all_seeds:
                            all_seeds.append(s)
                            break
                    if seeds_list and len(all_seeds) < max_seeds:
                        next_active.append(rid)
                    if len(all_seeds) >= max_seeds:
                        break
                active_req_ids = next_active

            # BFS expansion if enabled
            bfs_start = time.monotonic()
            if active_strategy == "embedding_bfs" and all_seeds and self.config.max_business_depth >= 1:
                frontier = list(all_seeds)[:self.config.max_frontier_entities]
                depth = 1
                while frontier and depth <= self.config.max_business_depth:
                    if time.monotonic() >= deadline:
                        trace["stop_reason"] = "deadline"
                        break
                    if adjacency_calls >= self.config.max_adjacency_calls:
                        trace["stop_reason"] = "query_budget"
                        break
                    if total_candidates_retrieved >= self.config.max_total_candidates:
                        trace["stop_reason"] = "candidate_budget"
                        break

                    # Entities to expand in this round
                    expand_batch = [eid for eid in frontier if eid not in visited_entities and eid not in fully_explored_entities]
                    if not expand_batch:
                        break

                    # Budget calculation: ensure per-entity fairness before batching
                    rem_candidates = max(0, self.config.max_total_candidates - total_candidates_retrieved)
                    if rem_candidates <= 0:
                        trace["stop_reason"] = "candidate_budget"
                        break

                    # Per-entity limit divides available candidate budget fairly among entities
                    per_entity_limit = min(
                        self.config.max_candidates_per_entity,
                        max(1, rem_candidates // len(expand_batch)),
                    )
                    rem_limit = min(per_entity_limit * len(expand_batch), rem_candidates)

                    adj_start = time.monotonic()
                    raw_adj_rows = tx.run(
                        BATCH_ENTITY_ADJACENCY,
                        scope=self.scope,
                        entity_ids=expand_batch,
                        status=status,
                        as_of=as_of,
                        ambiguous=ambiguous,
                        per_entity_limit=per_entity_limit,
                        entity_offsets=entity_offsets,
                        limit=rem_limit,
                    ).data()
                    adjacency_calls += 1
                    adj_elapsed_ms = round((time.monotonic() - adj_start) * 1000, 2)
                    trace["queries_executed"].append({
                        "type": "batch_adjacency",
                        "depth": depth,
                        "entity_ids": expand_batch,
                        "results_count": len(raw_adj_rows),
                        "per_entity_limit": per_entity_limit,
                        "elapsed_ms": adj_elapsed_ms,
                    })

                    db_rows_read += len(raw_adj_rows)

                    # Group rows by seed entity for per-entity fairness and offset tracking
                    rows_by_seed: dict[str, list[dict]] = {}
                    for r in raw_adj_rows:
                        sid = r.get("seed_entity_id") or ""
                        rows_by_seed.setdefault(sid, []).append(r)

                    fair_adj_rows: list[dict] = []
                    for eid in expand_batch:
                        entity_rows = rows_by_seed.get(eid, [])
                        sliced = entity_rows[:per_entity_limit]
                        fair_adj_rows.extend(sliced)

                        total_facts_avail = entity_rows[0].get("total_entity_facts") if entity_rows else None
                        if total_facts_avail is not None:
                            curr_offset = entity_offsets.get(eid, 0) + len(sliced)
                            if curr_offset < total_facts_avail:
                                partially_explored_entities.add(eid)
                                entity_offsets[eid] = curr_offset
                            else:
                                fully_explored_entities.add(eid)
                                visited_entities.add(eid)
                                partially_explored_entities.discard(eid)
                        else:
                            # Mock or legacy row without total_entity_facts
                            if len(entity_rows) >= per_entity_limit:
                                partially_explored_entities.add(eid)
                                entity_offsets[eid] = entity_offsets.get(eid, 0) + len(sliced)
                            else:
                                fully_explored_entities.add(eid)
                                visited_entities.add(eid)
                                partially_explored_entities.discard(eid)

                    next_frontier: list[str] = []
                    new_facts_in_layer = 0

                    for r in fair_adj_rows:
                        if total_candidates_retrieved >= self.config.max_total_candidates:
                            trace["stop_reason"] = "candidate_budget"
                            break

                        total_candidates_retrieved += 1
                        row_data = hydrated_fact_row(r)
                        gf = row_to_graph_fact(row_data, score=0.0, retrieval_path="neo4j_bfs")
                        gf.business_depth = depth
                        seed_eid = r.get("seed_entity_id", "")
                        gf.seed_id = seed_eid
                        k = stable_fact_key(gf)

                        seed_parents = entity_to_parent_facts.get(seed_eid, [])
                        parent_keys = list(dict.fromkeys(pk for pk in seed_parents if pk != k))

                        if k not in evidence_by_key:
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
                            duplicate_facts_count += 1
                            # Preserve shortest depth and update provenance
                            existing = evidence_by_key[k]
                            existing.business_depth = min(existing.business_depth, depth)
                            for pk in parent_keys:
                                if pk not in existing.parent_fact_keys and pk != k:
                                    existing.parent_fact_keys.append(pk)

                        # Check bridge entity on the other end (with cycle prevention)
                        if gf.evidence_kind == 'document_passage':
                            continue
                        s_id, s_name, s_kind = r.get("s_id", ""), r.get("s_name", ""), r.get("s_kind", "")
                        t_id, t_name, t_kind = r.get("t_id", ""), r.get("t_name", ""), r.get("t_kind", "")
                        bridge_id, b_name, b_kind = (t_id, t_name, t_kind) if s_id == seed_eid else (s_id, s_name, s_kind)

                        # Prevent loops: skip if already visited, fully explored, or already a known seed
                        if (
                            bridge_id
                            and bridge_id not in visited_entities
                            and bridge_id not in fully_explored_entities
                            and bridge_id not in all_seeds
                            and is_valid_bridge_entity(bridge_id, b_name, b_kind)
                            and bridge_id not in next_frontier
                        ):
                            next_frontier.append(bridge_id)
                            entity_to_parent_facts.setdefault(bridge_id, []).append(k)

                    trace["depth_reached"] = max(trace["depth_reached"], depth)
                    if not fair_adj_rows and not next_frontier:
                        trace["stop_reason"] = "no_new_admissible_evidence"
                        break

                    if not next_frontier:
                        trace["stop_reason"] = "frontier_exhausted"
                        break

                    depth += 1
                    frontier = next_frontier[:self.config.max_frontier_entities]

                if depth > self.config.max_business_depth:
                    trace["stop_reason"] = "max_depth"
                trace["bfs_elapsed_ms"] = round((time.monotonic() - bfs_start) * 1000, 2)
            trace["db_rows_read"] = db_rows_read
            trace["unique_facts_admitted"] = len(evidence_by_key)
            trace["duplicate_facts_count"] = duplicate_facts_count
            trace["fully_explored_entities"] = list(fully_explored_entities)
            trace["partially_explored_entities"] = list(partially_explored_entities)"""

norm_target_body = target_body.replace("\r\n", "\n")
norm_rep_body = replacement_body.replace("\r\n", "\n")

assert norm_target_body in norm_content, "Target body not found in graph_retrieval.py!"
norm_content = norm_content.replace(norm_target_body, norm_rep_body, 1)
print("Updated BFS body with per-entity budget, fairness, and cycle prevention.")

path.write_text(norm_content, encoding="utf-8")
print("Saved graph_retrieval.py successfully!")
