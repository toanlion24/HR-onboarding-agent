with open('data/artifacts_embedding_bfs_fix_20261103/backups/service.py', 'r', encoding='utf-8') as f:
    backup_text = f.read()

with open('app/rag/service.py', 'r', encoding='utf-8') as f:
    current_text = f.read()

# Extract def _answer_multihop until def list_nodes from backup
start_marker = '    def _answer_multihop('
end_marker = '    def list_nodes('

b_start = backup_text.find(start_marker)
b_end = backup_text.find(end_marker)
backup_multihop = backup_text[b_start:b_end]

c_start = current_text.find(start_marker)
c_end = current_text.find(end_marker)

# Replace multihop implementation with backup
new_text = current_text[:c_start] + backup_multihop + current_text[c_end:]

# Also ensure _resolve_turn guards against missing client
old_resolve = '    def _resolve_turn(self, question, history):\n        """One bounded interpretation call; it cannot generate policy answers or Cypher."""\n        try:'
new_resolve = '    def _resolve_turn(self, question, history):\n        """One bounded interpretation call; it cannot generate policy answers or Cypher."""\n        if not getattr(self, "client", None):\n            return None, {"status": "no_client"}\n        try:'
new_text = new_text.replace(old_resolve, new_resolve)

with open('app/rag/service.py', 'w', encoding='utf-8') as f:
    f.write(new_text)

print('RESTORED_SUCCESSFULLY')
