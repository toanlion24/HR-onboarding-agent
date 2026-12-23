"""Tests for production patch deployment, post-deployment graph state, and service health."""
import json
import os
import unittest
import urllib.request
from pathlib import Path

from app.config import settings
from app.rag.graph_search import GraphSearch
from app.rag.neo4j_store import Neo4jStore
from scripts.apply_production_patches import apply_production_patches, check_already_applied

ROOT = Path(__file__).resolve().parents[1]
DEPLOY_DIR = ROOT / "data/graph_optimization/production_deployment_20261026"


@unittest.skipUnless(os.getenv("RUN_NEO4J_TESTS") == "1", "Requires Neo4j connection")
class ProductionDeploymentTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.scope = "hr-onboarding-agent"

    def test_post_deployment_graph_state_and_node_count(self):
        """Verifies primary graph is at revision 17 with expected generation and node count."""
        state = Neo4jStore.state()
        self.assertEqual(state["scope"], self.scope)
        self.assertEqual(state["revision"], 17)
        self.assertEqual(state["generation"], "0444f6d3edca4be4bc65704191c023bb")
        self.assertTrue(state["ready"])
        self.assertEqual(Neo4jStore.fingerprint(), "57feea083cb4b99462a0c59326ad44b91d63b9936d2691f28ee5d7cac92188cc")

        total_nodes = Neo4jStore.read(lambda tx: tx.run(
            "MATCH (n:HRGraphV2 {scope:$scope}) RETURN count(n) AS c",
            scope=self.scope
        ).single()["c"])
        self.assertEqual(total_nodes, 15373)

    def test_33_quarantined_facts_status(self):
        """Verifies that all 33 target facts are set to review_status='quarantined'."""
        applied_log = json.loads((DEPLOY_DIR / "applied_patches_log.json").read_text(encoding="utf-8"))
        q_ids = [p["fact_id"] for p in applied_log["patches"] if p["action"] == "quarantine"]
        self.assertEqual(len(q_ids), 33)

        res = Neo4jStore.read(lambda tx: tx.run('''MATCH (f:HRGraphV2:Fact {scope:$scope})
            WHERE f.fact_id IN $ids
            RETURN f.review_status AS status, count(f) AS count''', scope=self.scope, ids=q_ids).data())
        self.assertEqual(len(res), 1)
        self.assertEqual(res[0]["status"], "quarantined")
        self.assertEqual(res[0]["count"], 33)

    def test_5_repaired_facts_status(self):
        """Verifies that 5 target facts are repaired with new endpoints."""
        applied_log = json.loads((DEPLOY_DIR / "applied_patches_log.json").read_text(encoding="utf-8"))
        r_ids = [p["fact_id"] for p in applied_log["patches"] if p["action"] == "replace"]
        self.assertEqual(len(r_ids), 5)

        rows = Neo4jStore.read(lambda tx: tx.run('''MATCH (f:HRGraphV2:Fact {scope:$scope})
            WHERE f.fact_id IN $ids
            RETURN f.fact_id AS fid, f.review_status AS status, f.relation AS rel''', scope=self.scope, ids=r_ids).data())
        self.assertEqual(len(rows), 5)
        for r in rows:
            self.assertEqual(r["status"], "repaired")

    def test_1_split_fact_and_condition_created(self):
        """Verifies that split fact has primary and condition fact with qualifiers."""
        rows = Neo4jStore.read(lambda tx: tx.run('''MATCH (f:HRGraphV2:Fact {scope:$scope})
            WHERE f.review_status IN ['split_primary', 'split_condition']
            RETURN f.fact_id AS fid, f.review_status AS status, f.relation AS rel''', scope=self.scope).data())
        statuses = set(r["status"] for r in rows)
        self.assertIn("split_primary", statuses)
        self.assertIn("split_condition", statuses)

    def test_production_patch_idempotency(self):
        """Verifies running apply on already patched graph returns already_applied without modification."""
        import tempfile
        with tempfile.TemporaryDirectory() as tmp_dir:
            proposals_path = ROOT / "data/graph_optimization/isolated_experiment_20261026_v3/edge_patch_proposals.json"
            res = apply_production_patches(proposals_path, Path(tmp_dir))
            self.assertEqual(res["status"], "already_applied")

    def test_app_health_service_endpoint(self):
        """Verifies the running container service reports healthy with revision 17."""
        url = "http://127.0.0.1:8060/api/health"
        req = urllib.request.Request(url, headers={"User-Agent": "test/1.0"})
        with urllib.request.urlopen(req, timeout=5) as response:
            self.assertEqual(response.getcode(), 200)
            data = json.loads(response.read().decode("utf-8"))
            self.assertEqual(data["status"], "healthy")
            self.assertEqual(data["graph_scope"], self.scope)
            self.assertEqual(data["graph_revision"], 17)


if __name__ == "__main__":
    unittest.main()
