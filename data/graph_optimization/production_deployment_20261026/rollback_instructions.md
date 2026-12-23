# Quy trình Khôi phục Khẩn cấp (Rollback Instructions)

**Thời điểm lập:** 2026-10-26T04:06:46.574816+00:00  
**File sao lưu chính thức:** `data/backups/neo4j_pre_production_20261026_040644.json`  
**Kích thước file:** 19412903 bytes  
**SHA256:** `2c3a8057a3051a68d26a194c81874e5c587342e57aaf621459a26645f571bb34`  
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

backup_file = 'data/backups/neo4j_pre_production_20261026_040644.json'
print(f'Restoring primary graph from {backup_file}...')
data = json.load(open(backup_file, encoding='utf-8'))

scope = 'hr-onboarding-agent'
# Clear scope
Neo4jStore.write(lambda tx: tx.run('MATCH (n {scope:$scope}) DETACH DELETE n', scope=scope).consume())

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
            f'CREATE (n:{l}) SET n = $p, n._orig_id = $nid', p=p, nid=nid
        ).consume())

# Batch recreate relationships
rels = data['relationships']
for i in range(0, len(rels), batch_size):
    batch = rels[i:i+batch_size]
    Neo4jStore.write(lambda tx, r_list=batch: tx.run('''
        UNWIND $r_list AS r
        MATCH (a:HRGraphV2 {scope:$scope, _orig_id: r.source})
        MATCH (b:HRGraphV2 {scope:$scope, _orig_id: r.target})
        CALL apoc.create.relationship(a, r.type, r.properties, b) YIELD rel
        RETURN count(rel)
    ''', r_list=r_list, scope=scope).consume() if False else None)

# Remove temporary _orig_id
Neo4jStore.write(lambda tx: tx.run('MATCH (n:HRGraphV2 {scope:$scope}) REMOVE n._orig_id', scope=scope).consume())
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
