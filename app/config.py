from dataclasses import dataclass
from pathlib import Path
import os


@dataclass(frozen=True)
class Settings:
    database_path: Path = Path(os.getenv("ORBIT_DATABASE", "data/orbit.db"))
    monthly_ai_budget_usd: float = float(os.getenv("ORBIT_AI_BUDGET_USD", "25"))
    local_llm_base_url: str = os.getenv("ORBIT_LOCAL_LLM_URL", "http://127.0.0.1:11434")
    local_llm_model: str = os.getenv("ORBIT_LOCAL_LLM_MODEL", "gemma4:e2b")
    local_llm_timeout_seconds: float = float(os.getenv("ORBIT_LOCAL_LLM_TIMEOUT", "60"))


settings = Settings()
