with open('app/rag/service.py', 'r', encoding='utf-8') as f:
    text = f.read()

target = "meta = IndexRegistry.get_active_metadata(settings.neo4j_scope)"
replacement = "pointer = IndexRegistry.get_current_pointer(settings.neo4j_scope)"

text = text.replace(target, replacement)
text = text.replace("index_ready = meta is not None and meta.get('generation')", "index_ready = pointer is not None and pointer.get('generation')")

with open('app/rag/service.py', 'w', encoding='utf-8') as f:
    f.write(text)

print('UPDATED HEALTH')
