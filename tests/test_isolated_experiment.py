"""Tests for isolated graph experiment: validation loopholes, real transaction rollback, and condition checks."""
import hashlib
import json
import os
import unittest
from datetime import date
from pathlib import Path
from unittest.mock import patch
from uuid import uuid4

from app.config import settings
from app.rag.graph_schema import entity, stable_id
from app.rag.graph_search import GraphSearch
from app.rag.models import DocumentContent, GraphFact, LoadedChunk
from app.rag.neo4j_store import Neo4jStore, prepare_payload
from app.rag.prompts import DEFAULT_METADATA
from scripts.run_isolated_experiment import (
    HISTORICAL_PROPOSALS,
    PreconditionError,
    ScopeSafetyError,
    apply_patches_in_test_scope,
    check_season_ticket_conditions,
    dry_run_patches,
    validate_preconditions,
)


@unittest.skipUnless(os.getenv("RUN_NEO4J_TESTS") == "1", "Requires isolated Neo4j connection")
class IsolatedExperimentTests(unittest.TestCase):
    def setUp(self):
        self.main_scope = settings.neo4j_scope
        self.test_scope = f"hr-test-unit-{uuid4().hex[:8]}"
        self.proposals_data = json.loads(HISTORICAL_PROPOSALS.read_text(encoding="utf-8"))

    def tearDown(self):
        # Always clean up test scope
        Neo4jStore.write(lambda tx: tx.run(
            "MATCH (n:HRGraphV2 {scope:$scope}) DETACH DELETE n",
            scope=self.test_scope
        ).consume())
        settings.neo4j_scope = self.main_scope
        GraphSearch.clear()

    def test_scope_isolation_prevents_main_graph_contamination(self):
        """Verifies that operations in an isolated test scope never affect primary graph."""
        main_count_before = Neo4jStore.read(lambda tx: tx.run(
            "MATCH (n:HRGraphV2 {scope:$scope}) RETURN count(n) AS c",
            scope=self.main_scope
        ).single()["c"])
        main_fp_before = Neo4jStore.fingerprint()

        # Write dummy nodes in test scope
        Neo4jStore.write(lambda tx: tx.run(
            "CREATE (n:HRGraphV2:Entity {scope:$scope, entity_id:'test_e1', name:'TestEntity'})",
            scope=self.test_scope
        ).consume())

        # Verify test scope contains node
        test_count = Neo4jStore.read(lambda tx: tx.run(
            "MATCH (n:HRGraphV2 {scope:$scope}) RETURN count(n) AS c",
            scope=self.test_scope
        ).single()["c"])
        self.assertEqual(test_count, 1)

        # Verify main graph is 100% untouched
        main_count_after = Neo4jStore.read(lambda tx: tx.run(
            "MATCH (n:HRGraphV2 {scope:$scope}) RETURN count(n) AS c",
            scope=self.main_scope
        ).single()["c"])
        main_fp_after = Neo4jStore.fingerprint()

        self.assertEqual(main_count_before, main_count_after)
        self.assertEqual(main_fp_before, main_fp_after)

    def test_validation_passes_valid_data(self):
        """Verifies that validate_preconditions passes for exact snapshot and valid record bindings."""
        with patch.object(settings, "neo4j_scope", self.test_scope):
            text1 = "Validation test clause 1."
            source = "test/val_test.md"
            m = {**DEFAULT_METADATA, "status": "approved", "approved_by": "Reviewer", "version": "v1", "effective_from": "2026-01-01"}
            c1 = LoadedChunk(text1, "document")
            d = DocumentContent("Val Test", "md", m, [c1])
            did = stable_id(source)
            cid1 = stable_id(did, "v1", "1", text1)
            f1 = {
                "source": entity("Val Policy", "Policy"),
                "target": entity("Val Target", "Rule", cid1),
                "relation": "REQUIRES",
                "document_id": did,
                "chunk_id": cid1,
                "chunk_index": 1,
                "citation": "document",
                "evidence": text1,
                "qualifiers": {}
            }
            payload = prepare_payload([(source, d, [f1])], {})
            Neo4jStore.publish(payload)
            fid1 = payload["facts"][0]["fact_id"]

            state_before = Neo4jStore.state()
            current_fp = hashlib.sha256(json.dumps({
                "scope": "hr-onboarding-agent",
                "generation": state_before["generation"],
                "revision": state_before["revision"]
            }, sort_keys=True).encode()).hexdigest()

            cypher = '''MATCH (a:HRGraphV2:Entity {scope:$scope})-[:SUBJECT_OF]->
                (f:HRGraphV2:Fact {scope:$scope, fact_id:$fid})-[:OBJECT]->
                (b:HRGraphV2:Entity {scope:$scope})
                MATCH (c:HRGraphV2:Chunk {scope:$scope})-[:SUPPORTS]->(f)
                RETURN properties(f) AS fact, a.name AS subject, a.kind AS subject_kind,
                       b.name AS object, b.kind AS object_kind, c.content AS source_context'''
            row = Neo4jStore.read(lambda tx: tx.run(cypher, scope=self.test_scope, fid=fid1).data())[0]
            from scripts.review_approved_facts import row_hash
            norm_fact = dict(row["fact"])
            norm_fact["scope"] = "hr-onboarding-agent"
            h1 = row_hash({
                "fact": norm_fact,
                "subject": row["subject"],
                "subject_kind": row["subject_kind"],
                "object": row["object"],
                "object_kind": row["object_kind"],
                "source_context": row["source_context"]
            })

            valid_proposals = {
                "graph_fingerprint": current_fp,
                "generation": state_before["generation"],
                "revision": state_before["revision"],
                "proposals": [
                    {
                        "fact_id": fid1,
                        "action": "quarantine",
                        "binding_sha256": h1,
                        "source_doc": source,
                        "before": {
                            "source_node": "Val Policy",
                            "source_kind": "Policy",
                            "relation": "REQUIRES",
                            "target_node": "Val Target",
                            "target_kind": "Rule",
                            "evidence": text1
                        }
                    }
                ]
            }

            res = validate_preconditions(self.test_scope, valid_proposals, canonical_scope="hr-onboarding-agent")
            self.assertTrue(res["valid"])
            self.assertEqual(len(res["errors"]), 0)
            self.assertEqual(res["verified_count"], 1)

    def test_validation_requires_snapshot_and_binding(self):
        """Verifies that missing, null, empty, or wrong-type snapshot or binding_sha256 are rejected."""
        # 1. Missing or null graph_fingerprint
        bad_fp = dict(self.proposals_data)
        del bad_fp["graph_fingerprint"]
        r = validate_preconditions(self.main_scope, bad_fp)
        self.assertFalse(r["valid"])
        self.assertTrue(any("graph_fingerprint" in e for e in r["errors"]))

        bad_fp["graph_fingerprint"] = None
        r = validate_preconditions(self.main_scope, bad_fp)
        self.assertFalse(r["valid"])

        bad_fp["graph_fingerprint"] = "   "
        r = validate_preconditions(self.main_scope, bad_fp)
        self.assertFalse(r["valid"])

        # 2. Missing or null generation
        bad_gen = dict(self.proposals_data)
        bad_gen["generation"] = ""
        r = validate_preconditions(self.main_scope, bad_gen)
        self.assertFalse(r["valid"])
        self.assertTrue(any("generation" in e for e in r["errors"]))

        # 3. Revision must be integer, not boolean or string
        bad_rev = dict(self.proposals_data)
        bad_rev["revision"] = True  # bool is subclass of int in Python, must be explicitly rejected
        r = validate_preconditions(self.main_scope, bad_rev)
        self.assertFalse(r["valid"])
        self.assertTrue(any("revision" in e for e in r["errors"]))

        bad_rev["revision"] = "16"  # string should be rejected
        r = validate_preconditions(self.main_scope, bad_rev)
        self.assertFalse(r["valid"])

        # 4. Active proposal missing, null, or empty binding_sha256
        bad_prop = dict(self.proposals_data)
        bad_prop["proposals"] = [dict(p) for p in self.proposals_data["proposals"]]
        # Remove binding_sha256 from first active proposal
        for p in bad_prop["proposals"]:
            if p["action"] == "quarantine":
                p["binding_sha256"] = None
                break
        r = validate_preconditions(self.main_scope, bad_prop)
        self.assertFalse(r["valid"])
        self.assertTrue(any("binding_sha256" in e for e in r["errors"]))

    def test_validation_rejects_wrong_binding_hash(self):
        """Verifies that an altered or corrupt binding_sha256 triggers validation failure."""
        bad_prop = dict(self.proposals_data)
        bad_prop["proposals"] = [dict(p) for p in self.proposals_data["proposals"]]
        for p in bad_prop["proposals"]:
            if p["action"] == "quarantine":
                p["binding_sha256"] = "a" * 64
                break
        r = validate_preconditions(self.main_scope, bad_prop)
        self.assertFalse(r["valid"])
        self.assertTrue(any("binding_sha256 mismatch" in e for e in r["errors"]))

    def test_validation_rejects_duplicate_fact_ids(self):
        """Verifies that duplicate fact_ids are rejected, even with the same action."""
        # Duplicate with SAME action
        first_p = self.proposals_data["proposals"][0]
        bad_prop_same = dict(self.proposals_data)
        bad_prop_same["proposals"] = [dict(first_p), dict(first_p)]
        r1 = validate_preconditions(self.main_scope, bad_prop_same)
        self.assertFalse(r1["valid"])
        self.assertTrue(any("Duplicate proposal" in e for e in r1["errors"]))

        # Duplicate with DIFFERENT action
        second_p = dict(first_p, action="replace" if first_p["action"] != "replace" else "quarantine")
        bad_prop_diff = dict(self.proposals_data)
        bad_prop_diff["proposals"] = [dict(first_p), second_p]
        r2 = validate_preconditions(self.main_scope, bad_prop_diff)
        self.assertFalse(r2["valid"])
        self.assertTrue(any("Duplicate proposal" in e for e in r2["errors"]))

    def test_validation_rejects_scope_without_ready_graphstate(self):
        """Verifies that scope missing GraphState or with ready!=True is rejected without fallback."""
        # Unpopulated scope has no GraphState
        r = validate_preconditions(self.test_scope, self.proposals_data)
        self.assertFalse(r["valid"])
        self.assertTrue(any("missing GraphState" in e for e in r["errors"]))

        # Scope with ready=False
        Neo4jStore.write(lambda tx: tx.run(
            "CREATE (s:HRGraphV2:GraphState {scope:$scope, ready:false, generation:'gen1', revision:1})",
            scope=self.test_scope
        ).consume())
        r2 = validate_preconditions(self.test_scope, self.proposals_data)
        self.assertFalse(r2["valid"])
        self.assertTrue(any("not ready" in e for e in r2["errors"]))

    def test_validation_failure_prevents_any_graph_modification(self):
        """Verifies that apply_patches_in_test_scope aborts before any write if validation fails."""
        # Seed test_scope with valid GraphState and 1 fact
        Neo4jStore.write(lambda tx: tx.run(
            "CREATE (s:HRGraphV2:GraphState {scope:$scope, ready:true, generation:'a78d332efd4f46abbf79a4994e8a230a', revision:16})",
            scope=self.test_scope
        ).consume())
        Neo4jStore.write(lambda tx: tx.run(
            "CREATE (f:HRGraphV2:Fact {scope:$scope, fact_id:'f1', review_status:'approved'})",
            scope=self.test_scope
        ).consume())

        # Invalid proposals: duplicate fact ID
        invalid_proposals = dict(self.proposals_data)
        p1 = dict(self.proposals_data["proposals"][0])
        invalid_proposals["proposals"] = [dict(p1), dict(p1)]

        with self.assertRaises(PreconditionError):
            apply_patches_in_test_scope(self.test_scope, invalid_proposals)

        # Fact in test scope must remain unchanged
        st = Neo4jStore.read(lambda tx: tx.run(
            "MATCH (f:HRGraphV2:Fact {scope:$scope, fact_id:'f1'}) RETURN f.review_status AS st",
            scope=self.test_scope
        ).single()["st"])
        self.assertEqual(st, "approved")

    def test_real_transaction_rollback_reverts_partial_edits(self):
        """Verifies that an error inside Neo4jStore.write transaction rolls back all mutations cleanly."""
        with patch.object(settings, "neo4j_scope", self.test_scope):
            text1 = "Rollback test clause 1."
            text2 = "Rollback test clause 2."
            source = "test/rollback_test.md"
            m = {**DEFAULT_METADATA, "status": "approved", "approved_by": "Reviewer", "version": "v1", "effective_from": "2026-01-01"}
            c1 = LoadedChunk(text1, "document")
            c2 = LoadedChunk(text2, "document")
            d = DocumentContent("Rollback Test", "md", m, [c1, c2])
            did = stable_id(source)
            cid1 = stable_id(did, "v1", "1", text1)
            cid2 = stable_id(did, "v1", "2", text2)
            f1 = {
                "source": entity("Rollback Policy A", "Policy"),
                "target": entity("Rollback Target A", "Rule", cid1),
                "relation": "REQUIRES",
                "document_id": did,
                "chunk_id": cid1,
                "chunk_index": 1,
                "citation": "document",
                "evidence": text1,
                "qualifiers": {}
            }
            f2 = {
                "source": entity("Rollback Policy B", "Policy"),
                "target": entity("Rollback Target B", "Rule", cid2),
                "relation": "REQUIRES",
                "document_id": did,
                "chunk_id": cid2,
                "chunk_index": 2,
                "citation": "document",
                "evidence": text2,
                "qualifiers": {}
            }
            payload = prepare_payload([(source, d, [f1, f2])], {})
            Neo4jStore.publish(payload)
            fid1 = payload["facts"][0]["fact_id"]
            fid2 = payload["facts"][1]["fact_id"]

            # Ensure initial status is 'approved'
            Neo4jStore.write(lambda tx: tx.run(
                "MATCH (f:HRGraphV2:Fact {scope:$scope}) WHERE f.fact_id IN [$fid1, $fid2] SET f.review_status = 'approved'",
                scope=self.test_scope, fid1=fid1, fid2=fid2
            ).consume())

            state_before = Neo4jStore.state()
            current_fp = hashlib.sha256(json.dumps({
                "scope": "hr-onboarding-agent",
                "generation": state_before["generation"],
                "revision": state_before["revision"]
            }, sort_keys=True).encode()).hexdigest()

            # Compute actual binding hashes
            cypher = '''MATCH (a:HRGraphV2:Entity {scope:$scope})-[:SUBJECT_OF]->
                (f:HRGraphV2:Fact {scope:$scope, fact_id:$fid})-[:OBJECT]->
                (b:HRGraphV2:Entity {scope:$scope})
                MATCH (c:HRGraphV2:Chunk {scope:$scope})-[:SUPPORTS]->(f)
                RETURN properties(f) AS fact, a.name AS subject, a.kind AS subject_kind,
                       b.name AS object, b.kind AS object_kind, c.content AS source_context'''

            row1 = Neo4jStore.read(lambda tx: tx.run(cypher, scope=self.test_scope, fid=fid1).data())[0]
            row2 = Neo4jStore.read(lambda tx: tx.run(cypher, scope=self.test_scope, fid=fid2).data())[0]

            def hash_row(r):
                nf = dict(r["fact"], scope="hr-onboarding-agent")
                nr = dict(r, fact=nf)
                import scripts.review_approved_facts as raf
                return raf.row_hash(nr)

            h1 = hash_row(row1)
            h2 = hash_row(row2)

            test_proposals = {
                "graph_fingerprint": current_fp,
                "generation": state_before["generation"],
                "revision": state_before["revision"],
                "proposals": [
                    {
                        "fact_id": fid1,
                        "action": "quarantine",
                        "binding_sha256": h1,
                        "source_doc": source,
                        "before": {
                            "source_node": "Rollback Policy A",
                            "source_kind": "Policy",
                            "relation": "REQUIRES",
                            "target_node": "Rollback Target A",
                            "target_kind": "Rule",
                            "evidence": text1
                        }
                    },
                    {
                        "fact_id": fid2,
                        "action": "quarantine",
                        "binding_sha256": h2,
                        "source_doc": source,
                        "before": {
                            "source_node": "Rollback Policy B",
                            "source_kind": "Policy",
                            "relation": "REQUIRES",
                            "target_node": "Rollback Target B",
                            "target_kind": "Rule",
                            "evidence": text2
                        }
                    }
                ]
            }


            # Call apply with fault injection triggered inside the real transaction after quarantine
            with self.assertRaises(RuntimeError) as ctx:
                apply_patches_in_test_scope(self.test_scope, test_proposals, _fault_injection="after_quarantine")
            self.assertIn("Injected test fault", str(ctx.exception))

            # Verify that Fact 1 was NOT quarantined (transaction rolled back in database)
            f1_status = Neo4jStore.read(lambda tx: tx.run(
                "MATCH (f:HRGraphV2:Fact {scope:$scope, fact_id:$fid}) RETURN f.review_status AS st",
                scope=self.test_scope, fid=fid1
            ).single()["st"])
            self.assertNotEqual(f1_status, "quarantined")
            self.assertEqual(f1_status, "approved")

            # Verify GraphState revision did not increment
            state_after = Neo4jStore.state()
            self.assertEqual(state_before["revision"], state_after["revision"])
            self.assertEqual(state_before["generation"], state_after["generation"])

    def test_refuse_primary_scope_or_non_test_scope(self):
        """Verifies that apply_patches_in_test_scope strictly refuses primary scope or invalid test scope."""
        with self.assertRaises(ScopeSafetyError) as ctx1:
            apply_patches_in_test_scope("hr-onboarding-agent", self.proposals_data)
        self.assertIn("CRITICAL SAFETY VIOLATION", str(ctx1.exception))

        with self.assertRaises(ScopeSafetyError) as ctx2:
            apply_patches_in_test_scope("production", self.proposals_data)
        self.assertIn("CRITICAL SAFETY VIOLATION", str(ctx2.exception))

        with self.assertRaises(ScopeSafetyError) as ctx3:
            apply_patches_in_test_scope("arbitrary-scope-name", self.proposals_data)
        self.assertIn("CRITICAL SAFETY VIOLATION", str(ctx3.exception))

    def test_negative_test_probation_document_without_season_ticket_loan_fails(self):
        """Verifies that generic probation documents without Season Ticket Loan do NOT pass condition check."""
        with patch.object(settings, "neo4j_scope", self.test_scope):
            text = "During probation, line managers conduct weekly check-ins and performance reviews."
            source = "guides/line-management/probation.md"
            m = {**DEFAULT_METADATA, "status": "approved", "approved_by": "Reviewer", "version": "v1", "effective_from": "2026-01-01"}
            c = LoadedChunk(text, "document")
            d = DocumentContent("Probation Guidance", "md", m, [c])
            did = stable_id(source)
            cid = stable_id(did, "v1", "1", text)
            f = {
                "source": entity("Probation Guidance", "Policy"),
                "target": entity("Weekly Check-ins", "Procedure", cid),
                "relation": "INCLUDES",
                "document_id": did,
                "chunk_id": cid,
                "chunk_index": 1,
                "citation": "document",
                "evidence": text,
                "qualifiers": {}
            }
            payload = prepare_payload([(source, d, [f])], {})
            Neo4jStore.publish(payload)

            # Run condition check against this scope
            res = check_season_ticket_conditions(self.test_scope)
            # Find explicit question: "What are the eligibility conditions for the season ticket loan?"
            check_q = next(c for c in res["checks"] if c["id"] == "q5_english_eligibility_conditions")
            self.assertFalse(check_q["season_ticket_in_top15"])
            self.assertFalse(check_q["condition_preserved"])
            self.assertEqual(check_q["condition_status"], "benefit_not_retrieved")

    def test_main_graph_remains_strictly_unchanged(self):
        """Verifies that primary graph node count, fingerprint, generation, and revision are identical."""
        count = Neo4jStore.read(lambda tx: tx.run(
            "MATCH (n:HRGraphV2 {scope:$scope}) RETURN count(n) AS c",
            scope=self.main_scope
        ).single()["c"])
        self.assertEqual(count, 15373)
        state = Neo4jStore.state()
        self.assertEqual(state["generation"], "0444f6d3edca4be4bc65704191c023bb")
        self.assertEqual(state["revision"], 17)
        self.assertEqual(Neo4jStore.fingerprint(), "57feea083cb4b99462a0c59326ad44b91d63b9936d2691f28ee5d7cac92188cc")


if __name__ == "__main__":
    unittest.main()
