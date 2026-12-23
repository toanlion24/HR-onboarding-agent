"""Script to safely apply verified graph patches to the primary production graph.

Enforces:
- Target scope strictly locked to 'hr-onboarding-agent'
- Verification of proposals file SHA256 against v3 artifact
- Verification of snapshot metadata (fingerprint, generation, revision)
- Verification of binding hashes (row_hash) for all 39 active proposals
- Idempotency check: detects already-applied patches and avoids redundant writes
- Single atomic Neo4j transaction with GraphState write lock
- Generation of patch_dry_run.json, applied_patches_log.json, and graph_diff.json
"""
import argparse
import hashlib
import json
import re
import sys
import time
from datetime import datetime, timezone
from pathlib import Path
from uuid import uuid4

from app.config import settings
from app.rag.graph_schema import ENTITY_TYPES, RELATIONS, entity, stable_id
from app.rag.neo4j_store import Neo4jStore
from scripts.review_approved_facts import row_hash

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_PROPOSALS = ROOT / "data/graph_optimization/isolated_experiment_20261026_v3/edge_patch_proposals.json"
EXPECTED_PROPOSALS_SHA256 = "ea495df4c40abbd4e540ee20716bcf30f9ef8b8c438efcd173d2c7b9e02a5ef6"
DEFAULT_OUT_DIR = ROOT / "data/graph_optimization/production_deployment_20261026"

PRIMARY_SCOPE = "hr-onboarding-agent"
EXPECTED_SNAPSHOT = {
    "scope": PRIMARY_SCOPE,
    "revision": 16,
    "generation": "a78d332efd4f46abbf79a4994e8a230a",
    "fingerprint": "b59394489a30a8a530ce84d517a5eea885db93ce8770b78059d4eb39cf032a32"
}

ALLOWED_ACTIONS = frozenset({"quarantine", "replace", "split", "retain", "pending"})


class ProductionSafetyError(Exception):
    """Raised when safety or precondition checks fail for production patching."""
    pass


def compute_file_sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        while chunk := f.read(65536):
            h.update(chunk)
    return h.hexdigest()


def get_graph_state(scope: str) -> dict:
    state_row = Neo4jStore.read(lambda tx: tx.run(
        "MATCH (s:HRGraphV2:GraphState {scope:$scope}) RETURN properties(s) AS state",
        scope=scope
    ).single())
    if not state_row or not state_row.get("state"):
        return {}
    return state_row["state"]


def compute_fingerprint(scope: str, generation: str, revision: int) -> str:
    return hashlib.sha256(json.dumps({
        "scope": scope,
        "generation": generation,
        "revision": revision
    }, sort_keys=True).encode()).hexdigest()


def check_already_applied(scope: str, proposals: list) -> dict:
    """Checks if all 39 active proposals are already applied in the target scope."""
    quarantines = [p for p in proposals if p["action"] == "quarantine"]
    replacements = [p for p in proposals if p["action"] == "replace"]
    splits = [p for p in proposals if p["action"] == "split"]

    q_ids = [p["fact_id"] for p in quarantines]
    q_applied = Neo4jStore.read(lambda tx: tx.run('''MATCH (f:HRGraphV2:Fact {scope:$scope})
        WHERE f.fact_id IN $ids AND f.review_status = 'quarantined'
        RETURN count(f) AS count''', scope=scope, ids=q_ids).single()["count"])

    r_ids = [p["fact_id"] for p in replacements]
    r_applied = Neo4jStore.read(lambda tx: tx.run('''MATCH (f:HRGraphV2:Fact {scope:$scope})
        WHERE f.fact_id IN $ids AND f.review_status = 'repaired'
        RETURN count(f) AS count''', scope=scope, ids=r_ids).single()["count"])

    s_ids = [p["fact_id"] for p in splits]
    s_applied = Neo4jStore.read(lambda tx: tx.run('''MATCH (f:HRGraphV2:Fact {scope:$scope})
        WHERE f.fact_id IN $ids AND f.review_status = 'split_primary'
        RETURN count(f) AS count''', scope=scope, ids=s_ids).single()["count"])

    s_cond_applied = Neo4jStore.read(lambda tx: tx.run('''MATCH (f:HRGraphV2:Fact {scope:$scope})
        WHERE f.review_status = 'split_condition'
        RETURN count(f) AS count''', scope=scope).single()["count"])

    is_applied = (
        q_applied == len(quarantines) and
        r_applied == len(replacements) and
        s_applied == len(splits) and
        s_cond_applied >= len(splits)
    )
    return {
        "is_already_applied": is_applied,
        "quarantines_applied": q_applied,
        "replacements_applied": r_applied,
        "splits_applied": s_applied,
        "split_conditions_applied": s_cond_applied
    }


def validate_production_preconditions(proposals_data: dict, scope: str = PRIMARY_SCOPE) -> dict:
    if scope != PRIMARY_SCOPE:
        raise ProductionSafetyError(f"CRITICAL SAFETY VIOLATION: Production scope must be '{PRIMARY_SCOPE}', got '{scope}'")

    errors = []

    # 1. Target scope GraphState check
    state = get_graph_state(scope)
    if not state:
        errors.append(f"Target scope '{scope}' missing GraphState node")
        return {"valid": False, "errors": errors}

    if state.get("ready") is not True:
        errors.append(f"Target scope '{scope}' GraphState is not ready")

    current_gen = state.get("generation")
    current_rev = state.get("revision")
    current_fp = compute_fingerprint(scope, current_gen, current_rev)

    # Check proposals structure
    proposals = proposals_data.get("proposals", [])
    if not proposals:
        errors.append("Proposals list is empty")
        return {"valid": False, "errors": errors}

    # Check if already applied
    applied_status = check_already_applied(scope, proposals)
    if applied_status["is_already_applied"]:
        return {
            "valid": True,
            "already_applied": True,
            "errors": [],
            "current_state": state,
            "applied_status": applied_status,
            "verified_records": []
        }

    # If not already applied, snapshot MUST strictly match expected revision 16
    if current_rev != EXPECTED_SNAPSHOT["revision"]:
        errors.append(f"GraphState revision mismatch: current={current_rev} != expected={EXPECTED_SNAPSHOT['revision']}")
    if current_gen != EXPECTED_SNAPSHOT["generation"]:
        errors.append(f"GraphState generation mismatch: current={current_gen} != expected={EXPECTED_SNAPSHOT['generation']}")
    if current_fp != EXPECTED_SNAPSHOT["fingerprint"]:
        errors.append(f"GraphState fingerprint mismatch: current={current_fp} != expected={EXPECTED_SNAPSHOT['fingerprint']}")

    # 2. Check active proposals
    active_proposals = [p for p in proposals if p.get("action") in ("quarantine", "replace", "split")]
    if len(active_proposals) != 39:
        errors.append(f"Expected exactly 39 active proposals, got {len(active_proposals)}")

    # 3. Check each active proposal against primary graph records
    verified_records = []
    cypher = '''MATCH (a:HRGraphV2:Entity {scope:$scope})-[:SUBJECT_OF]->
        (f:HRGraphV2:Fact {scope:$scope, fact_id:$fid})-[:OBJECT]->
        (b:HRGraphV2:Entity {scope:$scope})
        MATCH (c:HRGraphV2:Chunk {scope:$scope})-[:SUPPORTS]->(f)
        RETURN properties(f) AS fact, a.name AS subject, a.kind AS subject_kind,
               b.name AS object, b.kind AS object_kind, c.content AS source_context'''

    for p in active_proposals:
        fid = p.get("fact_id")
        act = p.get("action")
        expected_hash = p.get("binding_sha256")
        before = p.get("before", {})

        rows = Neo4jStore.read(lambda tx: tx.run(cypher, scope=scope, fid=fid).data())
        if not rows:
            errors.append(f"Fact '{fid}' not found in primary graph scope '{scope}'")
            continue

        row = rows[0]
        # Verify endpoints, relation, evidence
        if before:
            if row["subject"] != before.get("source_node"):
                errors.append(f"Fact '{fid}' subject mismatch: '{row['subject']}' != '{before.get('source_node')}'")
            if row["subject_kind"] != before.get("source_kind"):
                errors.append(f"Fact '{fid}' subject_kind mismatch: '{row['subject_kind']}' != '{before.get('source_kind')}'")
            if row["object"] != before.get("target_node"):
                errors.append(f"Fact '{fid}' object mismatch: '{row['object']}' != '{before.get('target_node')}'")
            if row["object_kind"] != before.get("target_kind"):
                errors.append(f"Fact '{fid}' object_kind mismatch: '{row['object_kind']}' != '{before.get('target_kind')}'")
            if row["fact"].get("relation") != before.get("relation"):
                errors.append(f"Fact '{fid}' relation mismatch: '{row['fact'].get('relation')}' != '{before.get('relation')}'")
            if (row["fact"].get("evidence") or "").strip() != (before.get("evidence") or "").strip():
                errors.append(f"Fact '{fid}' evidence mismatch")

        # Canonicalize scope to verify intrinsic binding hash
        norm_fact = dict(row["fact"])
        norm_fact["scope"] = PRIMARY_SCOPE
        norm_row = {
            "fact": norm_fact,
            "subject": row["subject"],
            "subject_kind": row["subject_kind"],
            "object": row["object"],
            "object_kind": row["object_kind"],
            "source_context": row["source_context"]
        }
        computed_hash = row_hash(norm_row)
        if expected_hash and computed_hash != expected_hash:
            errors.append(f"Fact '{fid}' binding_sha256 mismatch: got {computed_hash} != expected {expected_hash}")
        else:
            verified_records.append({
                "fact_id": fid,
                "action": act,
                "binding_sha256": computed_hash,
                "source_doc": row["fact"].get("source_doc")
            })

    return {
        "valid": len(errors) == 0,
        "already_applied": False,
        "errors": errors,
        "current_state": state,
        "snapshot": {
            "scope": scope,
            "revision": current_rev,
            "generation": current_gen,
            "fingerprint": current_fp
        },
        "verified_count": len(verified_records),
        "verified_records": verified_records
    }


def dry_run(proposals_path: Path = DEFAULT_PROPOSALS, out_dir: Path = DEFAULT_OUT_DIR) -> dict:
    out_dir.mkdir(parents=True, exist_ok=True)

    # 1. Verify proposals file hash
    actual_file_hash = compute_file_sha256(proposals_path)
    file_hash_match = (actual_file_hash == EXPECTED_PROPOSALS_SHA256)
    if not file_hash_match:
        raise ProductionSafetyError(f"Proposals file SHA256 mismatch: {actual_file_hash} != {EXPECTED_PROPOSALS_SHA256}")

    proposals_data = json.loads(proposals_path.read_text(encoding="utf-8"))
    validation = validate_production_preconditions(proposals_data, PRIMARY_SCOPE)

    report = {
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "target_scope": PRIMARY_SCOPE,
        "proposals_file": str(proposals_path.relative_to(ROOT)),
        "proposals_file_sha256": actual_file_hash,
        "expected_proposals_sha256": EXPECTED_PROPOSALS_SHA256,
        "file_hash_valid": file_hash_match,
        "preconditions_valid": validation["valid"],
        "already_applied": validation.get("already_applied", False),
        "errors": validation.get("errors", []),
        "snapshot": validation.get("snapshot", {}),
        "actions_summary": {
            "quarantine": sum(1 for p in proposals_data.get("proposals", []) if p["action"] == "quarantine"),
            "replace": sum(1 for p in proposals_data.get("proposals", []) if p["action"] == "replace"),
            "split": sum(1 for p in proposals_data.get("proposals", []) if p["action"] == "split"),
            "retain": sum(1 for p in proposals_data.get("proposals", []) if p["action"] == "retain"),
            "pending": sum(1 for p in proposals_data.get("proposals", []) if p["action"] == "pending"),
            "total_active": 39,
            "total_proposals": len(proposals_data.get("proposals", []))
        },
        "planned_actions": validation.get("verified_records", [])
    }

    dry_run_path = out_dir / "patch_dry_run.json"
    dry_run_path.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"Dry-run report written to {dry_run_path}")
    return report


def apply_production_patches(proposals_path: Path = DEFAULT_PROPOSALS, out_dir: Path = DEFAULT_OUT_DIR) -> dict:
    out_dir.mkdir(parents=True, exist_ok=True)

    # 1. Dry run validation first
    dry_report = dry_run(proposals_path, out_dir)
    if not dry_report["preconditions_valid"]:
        raise ProductionSafetyError(f"Refusing to apply: dry run failed with errors: {dry_report['errors']}")

    if dry_report.get("already_applied"):
        print("Patches are already applied in primary graph. No modification needed.")
        return {"status": "already_applied", "applied_patches": []}

    proposals_data = json.loads(proposals_path.read_text(encoding="utf-8"))
    proposals = proposals_data["proposals"]
    to_quarantine = [p for p in proposals if p["action"] == "quarantine"]
    to_replace = [p for p in proposals if p["action"] == "replace"]
    to_split = [p for p in proposals if p["action"] == "split"]

    applied_log = []
    diff_log = {
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "scope": PRIMARY_SCOPE,
        "nodes_added": [],
        "nodes_updated": [],
        "relationships_added": [],
        "relationships_deleted": [],
        "graph_state_before": {},
        "graph_state_after": {}
    }

    # Capture initial graph node & relationship counts
    before_stats = Neo4jStore.read(lambda tx: tx.run('''MATCH (n:HRGraphV2 {scope:$scope})
        RETURN sum(CASE WHEN n:Document THEN 1 ELSE 0 END) AS docs,
               sum(CASE WHEN n:Chunk THEN 1 ELSE 0 END) AS chunks,
               sum(CASE WHEN n:Entity THEN 1 ELSE 0 END) AS entities,
               sum(CASE WHEN n:Fact THEN 1 ELSE 0 END) AS facts,
               count(n) AS total''', scope=PRIMARY_SCOPE).data())[0]

    def execute_atomic_production_patch(tx):
        now = datetime.now(timezone.utc).isoformat()

        # Step 0: Acquire write lock on GraphState node
        lock_res = tx.run('''MATCH (s:HRGraphV2:GraphState {scope:$scope})
            SET s._lock = timestamp()
            RETURN properties(s) AS state''', scope=PRIMARY_SCOPE).single()
        if not lock_res or not lock_res.get("state"):
            raise ProductionSafetyError(f"Failed to acquire write lock on GraphState for {PRIMARY_SCOPE}")
        current_state = lock_res["state"]
        diff_log["graph_state_before"] = dict(current_state)

        # Precondition verification inside the locked transaction
        if current_state.get("revision") != EXPECTED_SNAPSHOT["revision"]:
            raise ProductionSafetyError(f"Revision changed concurrently: got {current_state.get('revision')}")

        # Step 1: Quarantines (33 facts)
        q_ids = [p["fact_id"] for p in to_quarantine]
        r_q = tx.run('''UNWIND $ids AS fid
            MATCH (f:HRGraphV2:Fact {scope:$scope, fact_id:fid})
            SET f.review_status = 'quarantined', f.quarantined_at = $now
            RETURN count(f) AS count''', ids=q_ids, scope=PRIMARY_SCOPE, now=now).single()

        actual_q_count = r_q["count"]
        if actual_q_count != len(to_quarantine):
            raise ProductionSafetyError(f"Quarantine count mismatch: expected {len(to_quarantine)}, actual {actual_q_count}")

        for p in to_quarantine:
            applied_log.append({
                "fact_id": p["fact_id"],
                "action": "quarantine",
                "source_doc": p["source_doc"],
                "before": p["before"],
                "status": "applied_quarantine"
            })
            diff_log["nodes_updated"].append({
                "fact_id": p["fact_id"],
                "property_changed": "review_status",
                "old_value": "approved",
                "new_value": "quarantined"
            })
        print(f"Quarantined {actual_q_count} facts in primary graph.")

        # Step 2: Replacements (5 facts)
        for p in to_replace:
            fid = p["fact_id"]
            tgt = p["after"]
            src_ent = entity(tgt["source_node"], tgt["source_label"])
            tgt_ent = entity(tgt["target_node"], tgt["target_label"])

            # Ensure entities exist in primary graph
            tx.run('''MERGE (e:HRGraphV2:Entity {scope:$scope, entity_id:$eid})
                ON CREATE SET e.name=$name, e.kind=$kind, e.aliases=$aliases, e.metadata_json='{}' ''',
                scope=PRIMARY_SCOPE, eid=src_ent["id"], name=src_ent["name"], kind=src_ent["label"], aliases=src_ent["aliases"])

            tx.run('''MERGE (e:HRGraphV2:Entity {scope:$scope, entity_id:$eid})
                ON CREATE SET e.name=$name, e.kind=$kind, e.aliases=$aliases, e.metadata_json='{}' ''',
                scope=PRIMARY_SCOPE, eid=tgt_ent["id"], name=tgt_ent["name"], kind=tgt_ent["label"], aliases=tgt_ent["aliases"])

            # Delete old SUBJECT_OF and OBJECT
            tx.run('''MATCH (s:HRGraphV2:Entity)-[r1:SUBJECT_OF]->(f:HRGraphV2:Fact {scope:$scope, fact_id:$fid})-[r2:OBJECT]->(t:HRGraphV2:Entity)
                DELETE r1, r2''', scope=PRIMARY_SCOPE, fid=fid)
            diff_log["relationships_deleted"].append({"fact_id": fid, "types": ["SUBJECT_OF", "OBJECT"]})

            # Relink
            tx.run('''MATCH (f:HRGraphV2:Fact {scope:$scope, fact_id:$fid})
                MATCH (s:HRGraphV2:Entity {scope:$scope, entity_id:$sid})
                MATCH (t:HRGraphV2:Entity {scope:$scope, entity_id:$tid})
                SET f.source_node = $s_name, f.source_entity_id = $sid,
                    f.target_node = $t_name, f.target_entity_id = $tid,
                    f.relation = $rel, f.review_status = 'repaired', f.repaired_at = $now
                CREATE (s)-[:SUBJECT_OF]->(f)
                CREATE (f)-[:OBJECT]->(t)''',
                scope=PRIMARY_SCOPE, fid=fid, sid=src_ent["id"], tid=tgt_ent["id"],
                s_name=src_ent["name"], t_name=tgt_ent["name"], rel=tgt["relation"], now=now)

            diff_log["relationships_added"].append({"fact_id": fid, "source": src_ent["id"], "target": tgt_ent["id"]})
            diff_log["nodes_updated"].append({
                "fact_id": fid,
                "property_changed": "repaired",
                "old": p["before"],
                "new": tgt
            })

            applied_log.append({
                "fact_id": fid,
                "action": "replace",
                "source_doc": p["source_doc"],
                "before": p["before"],
                "after": tgt,
                "status": "applied_replace"
            })
        print(f"Repaired {len(to_replace)} facts in primary graph.")

        # Step 3: Split (1 fact)
        for p in to_split:
            fid = p["fact_id"]
            sub_triples = p["after"]
            t1, t2 = sub_triples[0], sub_triples[1]

            tx.run('''MATCH (f:HRGraphV2:Fact {scope:$scope, fact_id:$fid})
                SET f.review_status = 'split_primary', f.split_at = $now,
                    f.qualifiers = $qualifiers''',
                scope=PRIMARY_SCOPE, fid=fid, now=now,
                qualifiers=json.dumps({"condition": "On completion of the probation period"}))

            e1 = entity(t2["source_node"], t2["source_label"])
            e2 = entity(t2["target_node"], t2["target_label"])

            tx.run('''MERGE (e:HRGraphV2:Entity {scope:$scope, entity_id:$eid})
                ON CREATE SET e.name=$name, e.kind=$kind, e.aliases=$aliases, e.metadata_json='{}' ''',
                scope=PRIMARY_SCOPE, eid=e1["id"], name=e1["name"], kind=e1["label"], aliases=e1["aliases"])

            tx.run('''MERGE (e:HRGraphV2:Entity {scope:$scope, entity_id:$eid})
                ON CREATE SET e.name=$name, e.kind=$kind, e.aliases=$aliases, e.metadata_json='{}' ''',
                scope=PRIMARY_SCOPE, eid=e2["id"], name=e2["name"], kind=e2["label"], aliases=e2["aliases"])

            fact_rows = tx.run('''MATCH (f:HRGraphV2:Fact {scope:$scope, fact_id:$fid})
                RETURN properties(f) AS p''', scope=PRIMARY_SCOPE, fid=fid).data()
            f_props = dict(fact_rows[0]["p"])

            max_id = tx.run('MATCH (f:HRGraphV2:Fact {scope:$scope}) RETURN max(f.id) AS m', scope=PRIMARY_SCOPE).single()["m"]
            next_int_id = (max_id or 0) + 1
            new_fact_id = stable_id("split", fid, t2["relation"], t2["target_node"])
            f_props["fact_id"] = new_fact_id
            f_props["id"] = next_int_id
            f_props["relation"] = t2["relation"]
            f_props["source_node"] = e1["name"]
            f_props["source_entity_id"] = e1["id"]
            f_props["target_node"] = e2["name"]
            f_props["target_entity_id"] = e2["id"]
            f_props["review_status"] = "split_condition"
            f_props["created_at"] = now

            tx.run('''MATCH (c:HRGraphV2:Chunk {scope:$scope, chunk_id:$cid})
                MATCH (s:HRGraphV2:Entity {scope:$scope, entity_id:$sid})
                MATCH (t:HRGraphV2:Entity {scope:$scope, entity_id:$tid})
                CREATE (f2:HRGraphV2:Fact)
                SET f2 = $props
                CREATE (s)-[:SUBJECT_OF]->(f2)
                CREATE (f2)-[:OBJECT]->(t)
                CREATE (c)-[:SUPPORTS]->(f2)''',
                scope=PRIMARY_SCOPE, cid=f_props["chunk_id"], sid=e1["id"], tid=e2["id"], props=f_props)

            diff_log["nodes_added"].append({
                "type": "Fact",
                "fact_id": new_fact_id,
                "id": next_int_id,
                "relation": t2["relation"],
                "source_node": e1["name"],
                "target_node": e2["name"]
            })
            applied_log.append({
                "fact_id": fid,
                "action": "split",
                "source_doc": p["source_doc"],
                "before": p["before"],
                "after": sub_triples,
                "supplementary_fact_id": new_fact_id,
                "status": "applied_split"
            })
        print(f"Split {len(to_split)} facts in primary graph.")

        # Step 4: Advance GraphState revision and generation, remove lock
        new_rev = current_state.get("revision", 16) + 1
        new_gen = uuid4().hex
        tx.run('''MATCH (s:HRGraphV2:GraphState {scope:$scope})
            SET s.revision = $rev,
                s.generation = $gen,
                s.updated_at = $now,
                s.next_fact_id = $next_id
            REMOVE s._lock''',
            scope=PRIMARY_SCOPE, rev=new_rev, gen=new_gen, now=now, next_id=next_int_id + 1)

        diff_log["graph_state_after"] = {
            "scope": PRIMARY_SCOPE,
            "revision": new_rev,
            "generation": new_gen,
            "fingerprint": compute_fingerprint(PRIMARY_SCOPE, new_gen, new_rev),
            "updated_at": now
        }
        print(f"Advanced primary GraphState: revision {current_state.get('revision')} -> {new_rev}, generation={new_gen}")

    # Commit atomic transaction
    Neo4jStore.write(execute_atomic_production_patch)

    # Post-write stats verification
    after_stats = Neo4jStore.read(lambda tx: tx.run('''MATCH (n:HRGraphV2 {scope:$scope})
        RETURN sum(CASE WHEN n:Document THEN 1 ELSE 0 END) AS docs,
               sum(CASE WHEN n:Chunk THEN 1 ELSE 0 END) AS chunks,
               sum(CASE WHEN n:Entity THEN 1 ELSE 0 END) AS entities,
               sum(CASE WHEN n:Fact THEN 1 ELSE 0 END) AS facts,
               count(n) AS total''', scope=PRIMARY_SCOPE).data())[0]

    diff_log["stats_summary"] = {
        "before": before_stats,
        "after": after_stats,
        "delta": {
            "docs": after_stats["docs"] - before_stats["docs"],
            "chunks": after_stats["chunks"] - before_stats["chunks"],
            "entities": after_stats["entities"] - before_stats["entities"],
            "facts": after_stats["facts"] - before_stats["facts"],
            "total_nodes": after_stats["total"] - before_stats["total"]
        }
    }

    # Write applied_patches_log.json
    applied_log_path = out_dir / "applied_patches_log.json"
    applied_log_path.write_text(json.dumps({
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "scope": PRIMARY_SCOPE,
        "total_applied": len(applied_log),
        "patches": applied_log
    }, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"Applied patches log written to {applied_log_path}")

    # Write graph_diff.json
    diff_path = out_dir / "graph_diff.json"
    diff_path.write_text(json.dumps(diff_log, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"Graph diff written to {diff_path}")

    return {
        "status": "applied_successfully",
        "applied_count": len(applied_log),
        "graph_state_after": diff_log["graph_state_after"],
        "stats_delta": diff_log["stats_summary"]["delta"]
    }


def main():
    parser = argparse.ArgumentParser(description="Apply verified patches to primary Neo4j graph.")
    parser.add_argument("--proposals", type=Path, default=DEFAULT_PROPOSALS, help="Path to proposals JSON")
    parser.add_argument("--output", type=Path, default=DEFAULT_OUT_DIR, help="Output directory for reports")
    parser.add_argument("--apply", action="store_true", help="Execute the patches (defaults to dry-run)")
    args = parser.parse_args()

    if args.apply:
        res = apply_production_patches(args.proposals, args.output)
        print(f"Apply result: {res['status']}")
    else:
        res = dry_run(args.proposals, args.output)
        print(f"Dry-run completed: valid={res['preconditions_valid']}")


if __name__ == "__main__":
    main()
