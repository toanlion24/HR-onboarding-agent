"""Intrinsic entity metadata; approval/version/eligibility remain on evidence."""
import json
import re

from .graph_schema import ENTITY_TYPES, normalized

EDITABLE_FIELDS = {"display_name_vi", "display_name_en", "description", "external_id", "tags"}
TAG_PATTERN = re.compile(r"[a-z][a-z0-9_]{0,49}\Z")


def validate_manifest(raw):
    if not isinstance(raw, dict) or set(raw) != {"entities"} or not isinstance(raw["entities"], list):
        raise ValueError("Entity metadata manifest must contain an entities array")
    manifest = {}
    for entry in raw["entities"]:
        if not isinstance(entry, dict) or set(entry) != {"name", "label", "metadata"}:
            raise ValueError("Each entity metadata entry requires name, label and metadata")
        name, label, metadata = entry["name"], entry["label"], entry["metadata"]
        if not isinstance(name, str) or not name.strip() or len(name) > 300:
            raise ValueError("Entity metadata name must contain 1–300 characters")
        if not isinstance(label, str) or label not in ENTITY_TYPES:
            raise ValueError("Unknown entity type in metadata manifest")
        if not isinstance(metadata, dict) or set(metadata) - EDITABLE_FIELDS:
            raise ValueError("Unsupported entity metadata fields; document approval/version/scope belong to evidence")
        values = {}
        for key, value in metadata.items():
            if key == "tags":
                if (not isinstance(value, list) or len(value) > 20
                        or any(not isinstance(tag, str) or not TAG_PATTERN.fullmatch(tag) for tag in value)):
                    raise ValueError("tags must be up to 20 lowercase snake_case identifiers")
                values[key] = sorted(set(value))
            else:
                max_length = 2000 if key == "description" else 300
                if not isinstance(value, str) or len(value) > max_length:
                    raise ValueError(f"{key} must be a string with at most {max_length} characters")
                values[key] = value.strip()
        selector = (normalized(name), label)
        if selector in manifest:
            raise ValueError(f"Duplicate entity metadata selector: {name}/{label}")
        manifest[selector] = values
    return manifest


def for_entity(name, label, manifest):
    return {"schema_version": 1, "normalized_name": normalized(name), "tags": [],
            **manifest.get((normalized(name), label), {})}


def refresh_metadata(manifest, apply=False):
    from .neo4j_store import Neo4jStore
    return Neo4jStore.refresh_entities(manifest,apply)
