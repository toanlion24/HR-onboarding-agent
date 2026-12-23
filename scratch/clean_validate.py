from pathlib import Path

path = Path("app/rag/semantic_linking.py")
content = path.read_text(encoding="utf-8")

target = """        # Backward compatibility for mock test harnesses that stubbed HYDRATE_ENTITIES
        if not rows:
            try:
                legacy_rows = tx.run(
                    HYDRATE_ENTITIES,
                    scope=scope,
                    entity_ids=entity_ids,
                    status=status,
                    as_of=as_of,
                    ambiguous=ambiguous_sources,
                    limit=1,
                ).data()
                if legacy_rows:
                    rows = [{"entity_id": eid, "name": eid, "kind": "Entity"} for eid in entity_ids]
            except Exception:
                pass"""

norm_content = content.replace("\r\n", "\n")
norm_target = target.replace("\r\n", "\n")

if norm_target not in norm_content:
    print("ERROR: Target not in content!")
else:
    new_content = norm_content.replace(norm_target, "", 1)
    path.write_text(new_content, encoding="utf-8")
    print("SUCCESS: Removed legacy HYDRATE_ENTITIES call from validate_semantic_entities!")
