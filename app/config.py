import os
from pathlib import Path

from dotenv import load_dotenv


load_dotenv()


class Settings:
    api_key: str
    llm_base_url: str
    llm_model: str
    embedding_base_url: str
    embedding_model: str
    data_dir: Path
    documents_dir: Path
    index_db: Path
    top_k: int
    min_relevance_score: float

    def __init__(self) -> None:
        self.api_key = os.getenv("GEMINI_API_KEY") or os.getenv("LLM_API_KEY") or ""
        self.llm_base_url = os.getenv(
            "LLM_BASE_URL", "https://generativelanguage.googleapis.com/v1beta/openai/"
        )
        self.llm_model = os.getenv("LLM_MODEL", "gemini-2.5-flash")
        self.embedding_base_url = os.getenv("EMBEDDING_BASE_URL", self.llm_base_url)
        self.embedding_model = os.getenv("EMBEDDING_MODEL", "gemini-embedding-001")
        self.data_dir = Path(os.getenv("DATA_DIR", "data"))
        self.documents_dir = Path(os.getenv("DOCUMENTS_DIR", str(self.data_dir / "documents")))
        self.index_db = Path(os.getenv("INDEX_DB", str(self.data_dir / "hr_agent.sqlite3")))
        self.top_k = int(os.getenv("TOP_K", "5"))
        self.min_relevance_score = float(os.getenv("MIN_RELEVANCE_SCORE", "0.2"))

    def validate(self) -> None:
        if not self.api_key:
            raise RuntimeError("Missing GEMINI_API_KEY or LLM_API_KEY")


settings = Settings()
