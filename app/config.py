import os
from pathlib import Path

from dotenv import load_dotenv


load_dotenv()


class Settings:
    api_key: str
    llm_base_url: str
    llm_model: str
    llm_reasoning_effort: str
    data_dir: Path
    documents_dir: Path
    neo4j_uri: str
    neo4j_user: str
    neo4j_password: str
    neo4j_database: str
    multihop_enabled: bool
    multihop_max_requirements: int
    multihop_max_expansion_rounds: int
    multihop_max_search_calls: int
    multihop_per_query_limit: int
    multihop_context_max_chars: int
    graph_bfs_enabled: bool
    bfs_max_business_depth: int
    bfs_max_seed_entities: int
    bfs_max_frontier_entities: int
    bfs_max_candidates_per_entity: int
    bfs_max_total_candidates: int
    bfs_max_adjacency_calls: int
    bfs_max_elapsed_ms: int
    semantic_entry_enabled: bool
    semantic_entry_mode: str
    graph_embedding_model: str
    graph_embedding_revision: str
    graph_semantic_index_dir: Path
    graph_semantic_candidate_limit: int
    graph_semantic_score_threshold: float
    graph_semantic_ambiguity_margin: float
    auto_recover_index: bool

    def __init__(self) -> None:
        self.api_key = os.getenv("LLM_API_KEY") or os.getenv("GEMINI_API_KEY") or "local"
        self.llm_base_url = os.getenv(
            "LLM_BASE_URL", "http://127.0.0.1:8000/v1"
        )
        self.llm_model = os.getenv("LLM_MODEL", "hr-qwen3-4b")
        if "generativelanguage.googleapis.com" in self.llm_base_url:
            self.api_key = os.getenv("GEMINI_API_KEY") or self.api_key
        self.llm_fallback_base_url = os.getenv("LLM_FALLBACK_BASE_URL", "").strip()
        self.llm_fallback_model = os.getenv("LLM_FALLBACK_MODEL", "").strip()
        self.llm_fallback_api_key = os.getenv("LLM_FALLBACK_API_KEY", "").strip()
        if "api.groq.com" in self.llm_fallback_base_url:
            self.llm_fallback_api_key = self.llm_fallback_api_key or os.getenv("GROQ_API_KEY", "")
        if any((self.llm_fallback_base_url, self.llm_fallback_model, self.llm_fallback_api_key)) and not all(
                (self.llm_fallback_base_url, self.llm_fallback_model, self.llm_fallback_api_key)):
            raise ValueError("Fallback requires base URL, model and API key")
        self.llm_reasoning_effort = os.getenv("LLM_REASONING_EFFORT", "low")
        if self.llm_reasoning_effort not in {"low", "medium", "high"}:
            raise ValueError("LLM_REASONING_EFFORT must be low, medium or high")
        self.llm_request_timeout = float(os.getenv("LLM_REQUEST_TIMEOUT", "20"))
        self.llm_total_timeout = float(os.getenv("LLM_TOTAL_TIMEOUT", "60"))
        self.llm_queue_timeout = float(os.getenv("LLM_QUEUE_TIMEOUT", "3"))
        self.llm_max_retries = int(os.getenv("LLM_MAX_RETRIES", "2"))
        self.llm_max_concurrency = int(os.getenv("LLM_MAX_CONCURRENCY", "2"))
        if (not 1 <= self.llm_request_timeout <= 120 or not 1 <= self.llm_total_timeout <= 180
                or not 0 <= self.llm_queue_timeout <= 10 or not 0 <= self.llm_max_retries <= 3
                or not 1 <= self.llm_max_concurrency <= 8):
            raise ValueError("Invalid LLM timeout, retry or concurrency limits")

        self.multihop_enabled = os.getenv("MULTIHOP_ENABLED", "false").lower() in ("true", "1", "yes")
        self.multihop_max_requirements = int(os.getenv("MULTIHOP_MAX_REQUIREMENTS", "3"))
        self.multihop_max_expansion_rounds = int(os.getenv("MULTIHOP_MAX_EXPANSION_ROUNDS", "1"))
        self.multihop_max_search_calls = int(os.getenv("MULTIHOP_MAX_SEARCH_CALLS", "4"))
        self.multihop_per_query_limit = int(os.getenv("MULTIHOP_PER_QUERY_LIMIT", "8"))
        self.multihop_context_max_chars = int(os.getenv("MULTIHOP_CONTEXT_MAX_CHARS", "20000"))
        if (not 1 <= self.multihop_max_requirements <= 5
                or not 0 <= self.multihop_max_expansion_rounds <= 2
                or not 1 <= self.multihop_max_search_calls <= 10
                or not 1 <= self.multihop_per_query_limit <= 30
                or not 1000 <= self.multihop_context_max_chars <= 50000):
            raise ValueError("Invalid multihop limits configuration")

        self.graph_bfs_enabled = os.getenv("GRAPH_BFS_ENABLED", "true").lower() in ("true", "1", "yes")
        self.bfs_max_business_depth = int(os.getenv("GRAPH_BFS_MAX_DEPTH", "2"))
        self.bfs_max_seed_entities = int(os.getenv("GRAPH_BFS_MAX_SEEDS", "8"))
        self.bfs_max_frontier_entities = int(os.getenv("GRAPH_BFS_MAX_FRONTIER", "12"))
        self.bfs_max_candidates_per_entity = int(os.getenv("GRAPH_BFS_MAX_CANDIDATES_PER_ENTITY", "20"))
        self.bfs_max_total_candidates = int(os.getenv("GRAPH_BFS_MAX_TOTAL_CANDIDATES", "120"))
        self.bfs_max_adjacency_calls = int(os.getenv("GRAPH_BFS_MAX_ADJACENCY_CALLS", "4"))
        self.bfs_max_elapsed_ms = int(os.getenv("GRAPH_BFS_MAX_ELAPSED_MS", "1500"))
        if (not 1 <= self.bfs_max_business_depth <= 3
                or not 1 <= self.bfs_max_seed_entities <= 15
                or not 1 <= self.bfs_max_frontier_entities <= 30
                or not 1 <= self.bfs_max_candidates_per_entity <= 50
                or not 10 <= self.bfs_max_total_candidates <= 300
                or not 1 <= self.bfs_max_adjacency_calls <= 10
                or not 100 <= self.bfs_max_elapsed_ms <= 10000):
            raise ValueError("Invalid graph BFS limits configuration")

        self.semantic_entry_enabled = os.getenv("SEMANTIC_GRAPH_ENTRY_ENABLED", "false").lower() in ("true", "1", "yes")
        self.semantic_entry_mode = os.getenv("SEMANTIC_GRAPH_ENTRY_MODE", "entity_fact").strip().lower()
        if self.semantic_entry_mode not in {"entity", "entity_fact", "fact"}:
            raise ValueError("SEMANTIC_GRAPH_ENTRY_MODE must be entity, fact, or entity_fact")
        self.graph_embedding_model = os.getenv("GRAPH_EMBEDDING_MODEL", "intfloat/multilingual-e5-base").strip()
        self.graph_embedding_revision = os.getenv(
            "GRAPH_EMBEDDING_REVISION", "d128750597153bb5987e10b1c3493a34e5a4502a"
        ).strip()
        self.graph_semantic_candidate_limit = int(os.getenv("GRAPH_SEMANTIC_CANDIDATE_LIMIT", "20"))
        if not 1 <= self.graph_semantic_candidate_limit <= 100:
            raise ValueError("GRAPH_SEMANTIC_CANDIDATE_LIMIT must be between 1 and 100")
        self.graph_semantic_score_threshold = float(os.getenv("GRAPH_SEMANTIC_SCORE_THRESHOLD", "0.80"))
        if not 0.0 <= self.graph_semantic_score_threshold <= 1.0:
            raise ValueError("GRAPH_SEMANTIC_SCORE_THRESHOLD must be between 0.0 and 1.0")
        self.graph_semantic_ambiguity_margin = float(os.getenv("GRAPH_SEMANTIC_AMBIGUITY_MARGIN", "0.03"))
        if not 0.0 <= self.graph_semantic_ambiguity_margin <= 0.5:
            raise ValueError("GRAPH_SEMANTIC_AMBIGUITY_MARGIN must be between 0.0 and 0.5")

        self.auto_recover_index = os.getenv("AUTO_RECOVER_INDEX", "true").lower() in ("true", "1", "yes")

        base_dir = Path(__file__).resolve().parent.parent
        data_dir_env = os.getenv("DATA_DIR", "data")
        data_path = Path(data_dir_env)
        if data_dir_env.startswith("/app") or not data_path.exists():
            data_path = base_dir / "data"
        self.data_dir = data_path

        index_dir_env = os.getenv("GRAPH_SEMANTIC_INDEX_DIR")
        if index_dir_env and not index_dir_env.startswith("/app") and Path(index_dir_env).exists():
            self.graph_semantic_index_dir = Path(index_dir_env)
        else:
            self.graph_semantic_index_dir = self.data_dir / "search_indexes"

        docs_dir_env = os.getenv("DOCUMENTS_DIR")
        if docs_dir_env and not docs_dir_env.startswith("/app") and Path(docs_dir_env).exists():
            self.documents_dir = Path(docs_dir_env)
        else:
            self.documents_dir = self.data_dir / "documents"

        self.rag_index_dir = Path(os.getenv("RAG_INDEX_DIR", str(self.data_dir / "vector_indexes")))
        self.rag_top_k = int(os.getenv("RAG_TOP_K", "8"))
        self.rag_score_threshold = float(os.getenv("RAG_SCORE_THRESHOLD", "0.78"))
        self.rag_context_max_chars = int(os.getenv("RAG_CONTEXT_MAX_CHARS", "16000"))
        if (not 1 <= self.rag_top_k <= 100 or not -1 <= self.rag_score_threshold <= 1
                or not 1000 <= self.rag_context_max_chars <= 50000):
            raise ValueError("Invalid RAG top-k, threshold or context budget")

        self.neo4j_scope = os.getenv("NEO4J_SCOPE", "hr-onboarding-agent")
        if not self.neo4j_scope or len(self.neo4j_scope)>100 or any(not(c.isalnum() or c in '-_') for c in self.neo4j_scope):
            raise ValueError("NEO4J_SCOPE must contain 1–100 letters, digits, hyphens or underscores")
        self.neo4j_uri = os.getenv("NEO4J_URI", "bolt://127.0.0.1:7687")
        self.neo4j_user = os.getenv("NEO4J_USER", "neo4j")
        self.neo4j_password = os.getenv("NEO4J_PASSWORD", "hr_agent_neo4j_2026")
        self.neo4j_database = os.getenv("NEO4J_DATABASE", "neo4j")

settings = Settings()
