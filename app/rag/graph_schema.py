"""Stable graph identities and a deliberately small HR extraction vocabulary."""

import hashlib
import re
import unicodedata

from .aliases import aliases_for

ENTITY_TYPES = frozenset({
    "Organization", "Department", "Role", "Policy", "Procedure", "Benefit",
    "Equipment", "System", "Value",
    "Location", "Skill", "Metric", "Grade", "Activity", "Rule", "Information",
})
RELATIONS = frozenset({
    "APPLIES_TO", "REQUIRES", "PROVIDES", "HAS_STEP", "NEXT_STEP", "MANAGED_BY",
    "INCLUDES", "HAS_LIMIT", "HAS_DURATION", "HAS_AMOUNT", "HAS_RATE",
    "ELIGIBLE_FOR", "SUBMITS_TO", "USES", "LOCATED_AT", "CALCULATED_BY",
    "HAS_SKILL", "HAS_RESPONSIBILITY", "HAS_GRADE", "MEASURED_BY", "COMPLIES_WITH",
    "INSTALLED_ON", "HOSTED_ON", "ROLE_AT", "HAS_PURPOSE", "DISCLOSES",
    "HAS_CONDITION", "PROHIBITS", "RECOMMENDS",
})
RELATION_ALIASES = {
    "HAS_BENEFIT": "PROVIDES", "THỰC_HIỆN": "HAS_STEP",
    "IS_CALCULATED_BY": "CALCULATED_BY", "LOCATED_ON": "LOCATED_AT",
}
# Explicit aliases only: similar role names do not imply identical roles.
ROLE_ALIASES = {"employee": "Employee", "employees": "Employee", "nhân viên": "Employee"}


def normalized(value: str) -> str:
    return " ".join(unicodedata.normalize("NFKC", value).casefold().split())


def stable_id(*parts: str) -> str:
    return hashlib.sha256("\x00".join(parts).encode("utf-8")).hexdigest()


def entity(value: str, label: str, scope: str = "") -> dict:
    if label not in ENTITY_TYPES:
        raise ValueError(f"Unsupported entity type: {label}")
    name = " ".join(value.split())
    if not name or len(name) > 300:
        raise ValueError("Entity name must contain 1–300 characters")
    if label == "Role":
        name = ROLE_ALIASES.get(normalized(name), name)
    aliases = {name, value.strip()}
    aliases.update(aliases_for(name, label))
    if name == "Employee" and label == "Role":
        aliases.update(ROLE_ALIASES)
    identity = stable_id(label, normalized(name), scope) if label == "Value" else stable_id(label, normalized(name))
    return {"id": identity, "name": name,
            "label": label, "aliases": sorted(aliases)}


def relation(value: str) -> str:
    key = re.sub(r"\s+", "_", value.strip().upper())
    key = RELATION_ALIASES.get(key, key)
    if key not in RELATIONS:
        raise ValueError(f"Unsupported relation: {key}")
    return key
