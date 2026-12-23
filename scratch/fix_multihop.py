with open('app/rag/multihop.py', 'r', encoding='utf-8') as f:
    text = f.read()

target = (
    "        if bfs_enabled is not None:\n"
    "            self.bfs_enabled = bfs_enabled\n"
    "        else:\n"
    "            try:\n"
    "                from ..config import settings\n"
    "                self.bfs_enabled = getattr(settings, \"graph_bfs_enabled\", False)\n"
    "            except Exception:\n"
    "                self.bfs_enabled = False"
)

replacement = (
    "        if bfs_enabled is not None:\n"
    "            self.bfs_enabled = bfs_enabled\n"
    "        elif adjacency_fn is not None:\n"
    "            self.bfs_enabled = True\n"
    "        else:\n"
    "            self.bfs_enabled = False"
)

text_crlf = text.replace('\r\n', '\n')
assert target in text_crlf, "target not found"
text_crlf = text_crlf.replace(target, replacement, 1)
with open('app/rag/multihop.py', 'w', encoding='utf-8', newline='\r\n') as f:
    f.write(text_crlf.replace('\n', '\r\n'))
print("Successfully updated multihop.py")
