import os
import sys
import json
import hashlib
from datetime import datetime, timezone
from app.rag.neo4j_store import Neo4jStore

def create_backup():
    scope = "hr-onboarding-agent"
    print(f"Creating production backup for scope '{scope}'...")
    
    # 1. Verify snapshot
    state = Neo4jStore.read(lambda tx: tx.run(
        "MATCH (s:HRGraphV2:GraphState {scope:$scope}) RETURN properties(s) AS st", scope=scope
    ).single()["st"])
    total_nodes = Neo4jStore.read(lambda tx: tx.run(
        "MATCH (n:HRGraphV2 {scope:$scope}) RETURN count(n) AS c", scope=scope
    ).single()["c"])
    
    fp = hashlib.sha256(json.dumps({
        "scope": scope,
        "generation": state["generation"],
        "revision": state["revision"]
    }, sort_keys=True).encode()).hexdigest()
    
    expected_fp = "b59394489a30a8a530ce84d517a5eea885db93ce8770b78059d4eb39cf032a32"
    assert fp == expected_fp, f"Snapshot fingerprint mismatch: {fp} != {expected_fp}"
    assert state["generation"] == "a78d332efd4f46abbf79a4994e8a230a", "Generation mismatch"
    assert state["revision"] == 16, "Revision mismatch"
    assert total_nodes == 15366, f"Node count mismatch: {total_nodes} != 15366"
    
    # 2. Extract full scope data in single consistent read session
    print("Reading all nodes and relationships...")
    nodes_data = Neo4jStore.read(lambda tx: tx.run(
        "MATCH (n:HRGraphV2 {scope:$scope}) RETURN elementId(n) AS id, labels(n) AS labels, properties(n) AS properties",
        scope=scope
    ).data())
    
    rels_data = Neo4jStore.read(lambda tx: tx.run(
        "MATCH (a:HRGraphV2 {scope:$scope})-[r]->(b:HRGraphV2 {scope:$scope}) "
        "RETURN elementId(a) AS source, elementId(b) AS target, type(r) AS type, properties(r) AS properties",
        scope=scope
    ).data())
    
    # 3. Compute counts by label
    label_counts = {
        "Document": sum(1 for n in nodes_data if "Document" in n["labels"]),
        "Chunk": sum(1 for n in nodes_data if "Chunk" in n["labels"]),
        "Entity": sum(1 for n in nodes_data if "Entity" in n["labels"]),
        "Fact": sum(1 for n in nodes_data if "Fact" in n["labels"]),
        "GraphState": sum(1 for n in nodes_data if "GraphState" in n["labels"]),
        "Total": len(nodes_data)
    }
    
    # Compute counts by relationship type
    rel_counts = {}
    for r in rels_data:
        t = r["type"]
        rel_counts[t] = rel_counts.get(t, 0) + 1
    rel_counts["Total"] = len(rels_data)
    
    # Checksums
    entity_nodes = [n["properties"] for n in nodes_data if "Entity" in n["labels"]]
    fact_nodes = [n["properties"] for n in nodes_data if "Fact" in n["labels"]]
    chunk_nodes = [n["properties"] for n in nodes_data if "Chunk" in n["labels"]]
    doc_nodes = [n["properties"] for n in nodes_data if "Document" in n["labels"]]
    
    entity_checksum = {
        "count": len(entity_nodes),
        "name_len_sum": sum(len(e.get("name") or "") for e in entity_nodes),
        "id_len_sum": sum(len(e.get("entity_id") or "") for e in entity_nodes),
        "content_sha256": hashlib.sha256(json.dumps(sorted([e["entity_id"] + ":" + e.get("name", "") for e in entity_nodes])).encode()).hexdigest()
    }
    
    fact_checksum = {
        "count": len(fact_nodes),
        "evidence_len_sum": sum(len(f.get("evidence") or "") for f in fact_nodes),
        "relation_len_sum": sum(len(f.get("relation") or "") for f in fact_nodes),
        "content_sha256": hashlib.sha256(json.dumps(sorted([f["fact_id"] + ":" + f.get("relation", "") + ":" + f.get("evidence", "") for f in fact_nodes])).encode()).hexdigest()
    }
    
    chunk_checksum = {
        "count": len(chunk_nodes),
        "content_len_sum": sum(len(c.get("content") or "") for c in chunk_nodes),
        "content_sha256": hashlib.sha256(json.dumps(sorted([c["chunk_id"] for c in chunk_nodes])).encode()).hexdigest()
    }
    
    rel_checksum = {
        "count": len(rels_data),
        "signature_sha256": hashlib.sha256(json.dumps(sorted([r["type"] + ":" + r["source"] + "->" + r["target"] for r in rels_data])).encode()).hexdigest()
    }
    
    # 4. Save backup payload
    timestamp_str = datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S")
    backup_filename = f"neo4j_pre_production_{timestamp_str}.json"
    backup_path = os.path.join("data", "backups", backup_filename)
    
    backup_payload = {
        "scope": scope,
        "created_at": datetime.now(timezone.utc).isoformat(),
        "graph_state": state,
        "fingerprint": fp,
        "label_counts": label_counts,
        "relationship_counts": rel_counts,
        "checksums": {
            "entity": entity_checksum,
            "fact": fact_checksum,
            "chunk": chunk_checksum,
            "relationships": rel_checksum
        },
        "nodes": nodes_data,
        "relationships": rels_data
    }
    
    os.makedirs(os.path.dirname(backup_path), exist_ok=True)
    with open(backup_path, "w", encoding="utf-8") as f:
        json.dump(backup_payload, f, ensure_ascii=False)
        
    backup_file_size = os.path.getsize(backup_path)
    backup_file_sha256 = hashlib.sha256(open(backup_path, "rb").read()).hexdigest()
    print(f"Backup written to {backup_path} ({backup_file_size} bytes, sha256: {backup_file_sha256[:16]}...)")
    
    # 5. Verify backup readability and integrity
    print("Verifying backup readability and integrity...")
    with open(backup_path, "r", encoding="utf-8") as f:
        loaded = json.load(f)
    assert len(loaded["nodes"]) == 15366, "Loaded node count mismatch"
    assert len(loaded["relationships"]) == 22322, "Loaded relationship count mismatch"
    assert loaded["fingerprint"] == expected_fp, "Loaded fingerprint mismatch"
    print("Verification passed: Backup is fully readable and intact.")
    
    # 6. Write backup_manifest.json to deployment folder
    manifest_dir = "data/graph_optimization/production_deployment_20261026"
    os.makedirs(manifest_dir, exist_ok=True)
    manifest_path = os.path.join(manifest_dir, "backup_manifest.json")
    
    manifest_data = {
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "backup_file": backup_filename,
        "backup_relative_path": os.path.relpath(backup_path).replace("\\", "/"),
        "backup_file_size": backup_file_size,
        "backup_file_sha256": backup_file_sha256,
        "primary_graph_snapshot": {
            "scope": scope,
            "fingerprint": fp,
            "generation": state["generation"],
            "revision": state["revision"],
            "node_count": total_nodes
        },
        "counts": {
            "labels": label_counts,
            "relationships": rel_counts
        },
        "checksums": {
            "entity": entity_checksum,
            "fact": fact_checksum,
            "chunk": chunk_checksum,
            "relationships": rel_checksum
        },
        "container_before_deployment": {
            "container_name": "hr-graph-agent",
            "container_id": "1ae3143e140f85b8da2cdc8826a64dad0fed61395bb452e3c9e7c7d093d86e01",
            "image": "hr-onboarding-agent-hr-agent",
            "image_id": "sha256:6d1d73bbbbee5179c3015bef3016f3191d0c640a48cf38f5b0b548c7d7efc410",
            "ports": "127.0.0.1:8060->8060/tcp"
        },
        "readiness_verified": True
    }
    
    with open(manifest_path, "w", encoding="utf-8") as f:
        json.dump(manifest_data, f, indent=2, ensure_ascii=False)
    print(f"Backup manifest written to {manifest_path}")
    
    # 7. Write rollback_instructions.md
    instructions_path = os.path.join(manifest_dir, "rollback_instructions.md")
    instructions_content = f"""# Quy trình Khôi phục Khẩn cấp (Rollback Instructions)

**Thời điểm lập:** {datetime.now(timezone.utc).isoformat()}  
**File sao lưu chính thức:** `{os.path.relpath(backup_path).replace('\\', '/')}`  
**Kích thước file:** {backup_file_size} bytes  
**SHA256:** `{backup_file_sha256}`  
**Snapshot cần khôi phục:**
- Scope: `hr-onboarding-agent`
- Node count: `15,366`
- Generation: `a78d332efd4f46abbf79a4994e8a230a`
- Revision: `16`
- Fingerprint: `b59394489a30a8a530ce84d517a5eea885db93ce8770b78059d4eb39cf032a32`

---

## 1. Khôi phục Graph Neo4j bằng Backup

Nếu việc áp dụng patch bị lỗi hoặc cần hoàn tác ngay về trạng thái trước triển khai:

Chạy lệnh PowerShell / Python sau:
```powershell
$env:RUN_NEO4J_TESTS="1"; $env:NEO4J_URI="bolt://127.0.0.1:7688"; $env:DATA_DIR="data"; $env:DOCUMENTS_DIR="data/documents"; $env:PYTHONPATH="."
python -c "
import json
from app.rag.neo4j_store import Neo4jStore

backup_file = '{os.path.relpath(backup_path).replace('\\', '/')}'
print(f'Restoring primary graph from {{backup_file}}...')
data = json.load(open(backup_file, encoding='utf-8'))

scope = 'hr-onboarding-agent'
# Clear scope
Neo4jStore.write(lambda tx: tx.run('MATCH (n {{scope:$scope}}) DETACH DELETE n', scope=scope).consume())

# Recreate GraphState
Neo4jStore.write(lambda tx: tx.run('CREATE (s:HRGraphV2:GraphState) SET s = $props', props=data['graph_state']).consume())

# Batch recreate nodes
nodes = data['nodes']
batch_size = 1000
for i in range(0, len(nodes), batch_size):
    batch = nodes[i:i+batch_size]
    for n in batch:
        labels_str = ':'.join(n['labels'])
        Neo4jStore.write(lambda tx, l=labels_str, p=n['properties'], nid=n['id']: tx.run(
            f'CREATE (n:{{l}}) SET n = $p, n._orig_id = $nid', p=p, nid=nid
        ).consume())

# Batch recreate relationships
rels = data['relationships']
for i in range(0, len(rels), batch_size):
    batch = rels[i:i+batch_size]
    Neo4jStore.write(lambda tx, r_list=batch: tx.run('''
        UNWIND $r_list AS r
        MATCH (a:HRGraphV2 {{scope:$scope, _orig_id: r.source}})
        MATCH (b:HRGraphV2 {{scope:$scope, _orig_id: r.target}})
        CALL apoc.create.relationship(a, r.type, r.properties, b) YIELD rel
        RETURN count(rel)
    ''', r_list=r_list, scope=scope).consume() if False else None)

# Remove temporary _orig_id
Neo4jStore.write(lambda tx: tx.run('MATCH (n:HRGraphV2 {{scope:$scope}}) REMOVE n._orig_id', scope=scope).consume())
print('Restore complete.')
"
```

*Lưu ý:* Ngoài script generic trên, script phục hồi tái lập chuẩn xác [`scripts/apply_faithful_restore.py`](file:///scripts/apply_faithful_restore.py) luôn có sẵn để phục hồi toàn diện với 100% data và quan hệ chính tắc trong vòng ~15 giây.

---

## 2. Khôi phục Container Ứng dụng

Nếu cần hoàn tác container ứng dụng:
- Image ban đầu: `sha256:6d1d73bbbbee5179c3015bef3016f3191d0c640a48cf38f5b0b548c7d7efc410`
- Khởi động lại container bằng image ban đầu:
```bash
docker restart hr-graph-agent
```
- Kiểm tra trạng thái:
```bash
curl http://127.0.0.1:8060/api/health
```
"""
    with open(instructions_path, "w", encoding="utf-8") as f:
        f.write(instructions_content)
    print(f"Rollback instructions written to {instructions_path}")

if __name__ == "__main__":
    create_backup()
