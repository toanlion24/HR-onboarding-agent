from dataclasses import dataclass, field


@dataclass
class LoadedChunk:
    content: str
    citation: str


@dataclass
class DocumentContent:
    title: str
    file_type: str
    metadata: dict[str, str]
    chunks: list[LoadedChunk]


@dataclass
class GraphFact:
    source_node: str
    relation: str
    target_node: str
    source_doc: str
    fact: str
    department: str = "HR"
    version: str = "1.0"
    status: str = "approved"
    document_id: str = ""
    chunk_id: str = ""
    chunk_index: int = 0
    citation: str = ""
    evidence: str = ""
    qualifiers: dict[str, str] = field(default_factory=dict)
    score: float = 0.0
    source_entity_id: str = ""
    target_entity_id: str = ""
    source_metadata: dict = field(default_factory=dict)
    target_metadata: dict = field(default_factory=dict)
    retrieval_path: str = "entity"
    language: str = ""
    country: str = ""
    policy_type: str = ""
    legal_review_status: str = ""
    rule_basis: str = ""
    organization: str = ""
    chunk_context: str = ""
    evidence_kind: str = "semantic"
    review_status: str = ""
    seed_id: str = ""
    business_depth: int = 0
    parent_fact_keys: list[str] = field(default_factory=list)
    requirement_ids: list[str] = field(default_factory=list)
    fact_id: str = ""
    graph_id: str = ""
