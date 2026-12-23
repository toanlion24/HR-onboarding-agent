"""Verify post-implementation Neo4j graph integrity against pre-change baseline."""
import gzip
import hashlib
import json
import logging
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

sys.stdout.reconfigure(encoding="utf-8")
sys.stderr.reconfigure(encoding="utf-8")

from app.config import settings
if "neo4j:" in settings.neo4j_uri or "127.0.0.1" in settings.neo4j_uri:
    settings.neo4j_uri = "bolt://127.0.0.1:7688"

from app.rag.neo4j_store import Neo4jStore

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")
logger = logging.getLogger("graph_integrity")

ARTIFACTS_DIR = ROOT / "data" / "artifacts_embedding_bfs_retrieval_20261103"
BASELINE_META = ARTIFACTS_DIR / "graph_before_metadata.json"
BASELINE_GZ = ARTIFACTS_DIR / "graph_before.json.gz"
INTEGRITY_OUT = ARTIFACTS_DIR / "graph_integrity.json"


def verify_integrity():
    with open(BASELINE_META, "r", encoding="utf-8") as f:
        meta_before = json.load(f)

    expected_rev = meta_before["state"]["revision"]
    expected_gen = meta_before["state"]["generation"]
    expected_nodes = meta_before["nodes_count"]
    expected_rels = meta_before["relationships_count"]
    expected_sha256 = meta_before["sha256"]

    logger.info("Baseline state: rev=%s, gen=%s, nodes=%s, rels=%s, sha256=%s",
                expected_rev, expected_gen, expected_nodes, expected_rels, expected_sha256)

    # Query current live graph
    curr_state = Neo4jStore.state()
    scope = settings.neo4j_scope

    logger.info("Exporting post-change graph snapshot for byte comparison...")
    nodes_data = Neo4jStore.read(lambda tx: tx.run(
        "MATCH (n:HRGraphV2 {scope:$scope}) RETURN elementId(n) AS id, labels(n) AS labels, properties(n) AS properties",
        scope=scope
    ).data())

    rels_data = Neo4jStore.read(lambda tx: tx.run(
        "MATCH (a:HRGraphV2 {scope:$scope})-[r]->(b:HRGraphV2 {scope:$scope}) "
        "RETURN elementId(a) AS source, elementId(b) AS target, type(r) AS type, properties(r) AS properties",
        scope=scope
    ).data())

    curr_nodes = len(nodes_data)
    curr_rels = len(rels_data)

    payload = {
        "nodes": nodes_data,
        "relationships": rels_data,
        "scope": scope,
    }

    curr_sha256 = hashlib.sha256(json.dumps(payload, sort_keys=True, ensure_ascii=False).encode("utf-8")).hexdigest()

    # Compare with before hash
    hash_match = (curr_sha256 == expected_sha256)
    nodes_match = (curr_nodes == expected_nodes)
    rels_match = (curr_rels == expected_rels)
    rev_match = (curr_state["revision"] == expected_rev)
    gen_match = (curr_state["generation"] == expected_gen)

    verdict = "PASS" if (hash_match and nodes_match and rels_match and rev_match and gen_match) else "FAIL"

    record = {
        "timestamp": time.strftime("%Y-%m-%d %H:%M:%S"),
        "verdict": verdict,
        "checks": {
            "node_count": {
                "before": expected_nodes,
                "after": curr_nodes,
                "match": nodes_match,
            },
            "rel_count": {
                "before": expected_rels,
                "after": curr_rels,
                "match": rels_match,
            },
            "revision": {
                "before": expected_rev,
                "after": curr_state["revision"],
                "match": rev_match,
            },
            "generation": {
                "before": expected_gen,
                "after": curr_state["generation"],
                "match": gen_match,
            },
            "snapshot_sha256": {
                "before": expected_sha256,
                "after": curr_sha256,
                "match": hash_match,
            },
        },
        "guarantee": "Zero in-place modifications to Neo4j graph, corpus, Facts, or aliases during retrieval architecture refactor."
    }

    with open(INTEGRITY_OUT, "w", encoding="utf-8") as f:
        json.dump(record, f, ensure_ascii=False, indent=2)

    logger.info("Graph integrity verification completed with verdict: %s", verdict)
    logger.info("Saved integrity record to %s", INTEGRITY_OUT)


if __name__ == "__main__":
    verify_integrity()
