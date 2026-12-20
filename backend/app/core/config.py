"""Centralized application configuration loaded from environment variables."""

import os
from functools import lru_cache
from pathlib import Path
from typing import Optional
from urllib.parse import quote_plus

from dotenv import load_dotenv
from pydantic import BaseModel, Field

# Project root: MockSarthi/
PROJECT_ROOT = Path(__file__).resolve().parents[3]
ENV_FILE = PROJECT_ROOT / ".env"


def _parse_bool(value: Optional[str], default: bool = False) -> bool:
    if value is None:
        return default
    return value.strip().lower() in {"1", "true", "yes", "on"}


def _parse_csv(value: Optional[str], default: list[str]) -> list[str]:
    if not value:
        return default
    items = [item.strip() for item in value.split(",") if item.strip()]
    return items or default


def _resolve_storage_dir(value: Optional[str]) -> Path:
    if not value:
        return PROJECT_ROOT / "storage" / "resumes"
    path = Path(value)
    return path if path.is_absolute() else PROJECT_ROOT / path


class Settings(BaseModel):
    """Validated application settings."""

    app_name: str = Field(default="MockSarthi")
    app_env: str = Field(default="development")
    debug: bool = Field(default=True)
    log_level: str = Field(default="INFO")

    backend_host: str = Field(default="127.0.0.1")
    backend_port: int = Field(default=8000)
    backend_url: str = Field(default="http://127.0.0.1:8000")

    frontend_url: str = Field(default="http://localhost:8501")
    cors_origins: list[str] = Field(
        default_factory=lambda: [
            "http://localhost:8501",
            "http://127.0.0.1:8501",
            "http://localhost:5173",
            "http://127.0.0.1:5173",
        ]
    )

    postgres_host: str = Field(default="localhost")
    postgres_port: int = Field(default=5432)
    postgres_db: str = Field(default="mocksarthi")
    postgres_user: str = Field(default="postgres")
    postgres_password: str = Field(default="")
    database_url_override: Optional[str] = Field(default=None)

    # OpenAI Configuration (Phase 2+)
    openai_api_key: Optional[str] = Field(default=None)
    openai_model: str = Field(default="gpt-4o-mini")
    openai_embedding_model: str = Field(default="text-embedding-3-small")
    openai_temperature: float = Field(default=0.0)
    openai_max_tokens: int = Field(default=4096)

    # Resume Upload & Extraction Settings
    max_resume_file_size_mb: int = Field(default=10)
    min_resume_text_chars: int = Field(default=80)
    resume_storage_dir: Path = Field(default_factory=lambda: PROJECT_ROOT / "storage" / "resumes")

    # Job Description Analysis & Scoring Settings (Phase 3)
    min_jd_text_chars: int = Field(default=60)
    max_jd_text_chars: int = Field(default=25000)
    jd_semantic_similarity_threshold: float = Field(default=0.72)
    jd_weak_similarity_threshold: float = Field(default=0.55)
    weight_required_skills: float = Field(default=0.45)
    weight_preferred_skills: float = Field(default=0.15)
    weight_project_relevance: float = Field(default=0.20)
    weight_experience_alignment: float = Field(default=0.10)
    weight_education_qualifications: float = Field(default=0.10)

    # Question Generation Settings (Phase 4)
    min_question_count: int = Field(default=1)
    max_question_count: int = Field(default=20)
    min_interview_duration_minutes: int = Field(default=5)
    max_interview_duration_minutes: int = Field(default=180)
    question_duplicate_similarity_threshold: float = Field(default=0.86)

    # Shared AI Interview Engine Settings (Phase 5)
    interview_context_window_turns: int = Field(default=8)
    max_answer_chars: int = Field(default=8000)

    # Answer Evaluation Engine Settings (Phase 6)
    evaluation_model: Optional[str] = Field(default=None)
    evaluation_temperature: float = Field(default=0.0)
    evaluation_max_tokens: int = Field(default=2048)
    evaluation_auto_on_submit: bool = Field(default=True)

    # Adaptive Difficulty Engine Settings (Phase 7)
    adaptive_increase_threshold: float = Field(default=85.0)
    adaptive_decrease_threshold: float = Field(default=60.0)
    adaptive_window_size: int = Field(default=5)
    adaptive_min_evaluations: int = Field(default=2)
    adaptive_min_confidence: str = Field(default="medium")
    adaptive_initial_difficulty: str = Field(default="Medium")
    adaptive_allow_dynamic_generation: bool = Field(default=True)

    # Contextual Follow-up Engine Settings (Phase 8)
    followup_auto_enabled: bool = Field(default=True)
    max_followups_per_question: int = Field(default=2)
    max_followups_per_session: int = Field(default=5)
    max_followup_depth: int = Field(default=2)
    min_remaining_minutes_for_followup: int = Field(default=2)
    followup_duplicate_similarity_threshold: float = Field(default=0.84)
    followup_temperature: float = Field(default=0.2)
    followup_max_tokens: int = Field(default=1024)

    # Real-Time Voice Interview Mode Settings (Phase 10)
    stt_model: str = Field(default="whisper-1")
    tts_model: str = Field(default="tts-1")
    tts_voice: str = Field(default="alloy")
    tts_speed: float = Field(default=1.0)
    voice_max_audio_mb: int = Field(default=20)
    voice_max_audio_seconds: int = Field(default=300)
    voice_min_audio_bytes: int = Field(default=512)
    voice_retain_audio_default: bool = Field(default=False)
    voice_audio_storage_dir: Path = Field(default_factory=lambda: PROJECT_ROOT / "storage" / "voice_audio")
    voice_default_language: Optional[str] = Field(default=None)

    # Real-Time Video Interview Mode / WebRTC Settings (Phase 11)
    webrtc_stun_urls: list[str] = Field(
        default_factory=lambda: ["stun:stun.l.google.com:19302"]
    )
    webrtc_turn_url: Optional[str] = Field(default=None)
    webrtc_turn_username: Optional[str] = Field(default=None)
    webrtc_turn_credential: Optional[str] = Field(default=None)
    webrtc_ice_transport_policy: str = Field(default="all")

    # Interview Recording & Transcript Management Settings (Phase 13)
    recording_storage_provider: str = Field(default="local")
    recording_storage_dir: Path = Field(default_factory=lambda: PROJECT_ROOT / "storage" / "recordings")
    recording_max_file_mb: int = Field(default=150)
    recording_signed_url_ttl_seconds: int = Field(default=300)
    recording_token_secret: Optional[str] = Field(default=None)
    recording_s3_bucket: Optional[str] = Field(default=None)
    recording_s3_region: Optional[str] = Field(default=None)
    recording_s3_endpoint_url: Optional[str] = Field(default=None)
    recording_s3_access_key_id: Optional[str] = Field(default=None)
    recording_s3_secret_access_key: Optional[str] = Field(default=None)

    # Advanced Performance Analytics & Readiness Settings (Phase 14)
    analytics_methodology_version: str = Field(default="14.0")
    analytics_min_answers_per_category: int = Field(default=2)
    analytics_min_sessions_for_readiness: int = Field(default=2)
    analytics_min_answers_for_readiness: int = Field(default=4)
    analytics_min_mistake_occurrences: int = Field(default=2)
    readiness_ready_threshold: float = Field(default=78.0)
    readiness_developing_threshold: float = Field(default=62.0)

    @property
    def database_url(self) -> str:
        """Return the SQLAlchemy PostgreSQL connection URL."""
        if self.database_url_override:
            return self.database_url_override
        user = quote_plus(self.postgres_user)
        password = quote_plus(self.postgres_password)
        return (
            f"postgresql+psycopg://{user}:{password}"
            f"@{self.postgres_host}:{self.postgres_port}/{self.postgres_db}"
        )

    @property
    def masked_database_url(self) -> str:
        """Return database URL with password masked for safe logging."""
        if self.database_url_override:
            return "postgresql+psycopg://***:***@<configured-via-DATABASE_URL>"
        return (
            f"postgresql+psycopg://{self.postgres_user}:***"
            f"@{self.postgres_host}:{self.postgres_port}/{self.postgres_db}"
        )

    @property
    def is_openai_configured(self) -> bool:
        """Check whether an OpenAI API key is set (not empty or placeholder)."""
        if not self.openai_api_key:
            return False
        return self.openai_api_key.strip() not in {"", "your_openai_api_key_here"}


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    """Load environment variables from .env (if present) and return cached Settings."""
    load_dotenv(dotenv_path=ENV_FILE, override=False)

    app_env = os.getenv("APP_ENV", "development").strip()
    is_prod = app_env.lower() in {"prod", "production"}
    debug = False if is_prod else _parse_bool(os.getenv("DEBUG"), default=True)

    return Settings(
        app_name=os.getenv("APP_NAME", "MockSarthi"),
        app_env=app_env,
        debug=debug,
        log_level=os.getenv("LOG_LEVEL", "INFO").upper(),
        backend_host=os.getenv("BACKEND_HOST", "127.0.0.1"),
        backend_port=int(os.getenv("BACKEND_PORT", "8000")),
        backend_url=os.getenv("BACKEND_URL", "http://127.0.0.1:8000"),
        frontend_url=os.getenv("FRONTEND_URL", "http://localhost:8501"),
        cors_origins=_parse_csv(
            os.getenv("CORS_ORIGINS"),
            default=["http://localhost:8501", "http://127.0.0.1:8501"],
        ),
        postgres_host=os.getenv("POSTGRES_HOST", "localhost"),
        postgres_port=int(os.getenv("POSTGRES_PORT", "5432")),
        postgres_db=os.getenv("POSTGRES_DB", "mocksarthi"),
        postgres_user=os.getenv("POSTGRES_USER", "postgres"),
        postgres_password=os.getenv("POSTGRES_PASSWORD", ""),
        database_url_override=os.getenv("DATABASE_URL") or None,
        openai_api_key=os.getenv("OPENAI_API_KEY") or None,
        openai_model=os.getenv("OPENAI_MODEL", "gpt-4o-mini"),
        openai_embedding_model=os.getenv("OPENAI_EMBEDDING_MODEL", "text-embedding-3-small"),
        openai_temperature=float(os.getenv("OPENAI_TEMPERATURE", "0.0")),
        openai_max_tokens=int(os.getenv("OPENAI_MAX_TOKENS", "4096")),
        max_resume_file_size_mb=int(os.getenv("MAX_RESUME_FILE_SIZE_MB", "10")),
        min_resume_text_chars=int(os.getenv("MIN_RESUME_TEXT_CHARS", "80")),
        resume_storage_dir=_resolve_storage_dir(os.getenv("RESUME_STORAGE_DIR")),
        min_jd_text_chars=int(os.getenv("MIN_JD_TEXT_CHARS", "60")),
        max_jd_text_chars=int(os.getenv("MAX_JD_TEXT_CHARS", "25000")),
        jd_semantic_similarity_threshold=float(
            os.getenv("JD_SEMANTIC_SIMILARITY_THRESHOLD", "0.72")
        ),
        jd_weak_similarity_threshold=float(
            os.getenv("JD_WEAK_SIMILARITY_THRESHOLD", "0.55")
        ),
        min_question_count=int(os.getenv("MIN_QUESTION_COUNT", "1")),
        max_question_count=int(os.getenv("MAX_QUESTION_COUNT", "20")),
        min_interview_duration_minutes=int(os.getenv("MIN_INTERVIEW_DURATION_MINUTES", "5")),
        max_interview_duration_minutes=int(os.getenv("MAX_INTERVIEW_DURATION_MINUTES", "180")),
        question_duplicate_similarity_threshold=float(
            os.getenv("QUESTION_DUPLICATE_SIMILARITY_THRESHOLD", "0.86")
        ),
        interview_context_window_turns=int(os.getenv("INTERVIEW_CONTEXT_WINDOW_TURNS", "8")),
        max_answer_chars=int(os.getenv("MAX_ANSWER_CHARS", "8000")),
        evaluation_model=os.getenv("EVALUATION_MODEL") or None,
        evaluation_temperature=float(os.getenv("EVALUATION_TEMPERATURE", "0.0")),
        evaluation_max_tokens=int(os.getenv("EVALUATION_MAX_TOKENS", "2048")),
        evaluation_auto_on_submit=_parse_bool(os.getenv("EVALUATION_AUTO_ON_SUBMIT"), default=True),
        adaptive_increase_threshold=float(os.getenv("ADAPTIVE_INCREASE_THRESHOLD", "85.0")),
        adaptive_decrease_threshold=float(os.getenv("ADAPTIVE_DECREASE_THRESHOLD", "60.0")),
        adaptive_window_size=int(os.getenv("ADAPTIVE_WINDOW_SIZE", "5")),
        adaptive_min_evaluations=int(os.getenv("ADAPTIVE_MIN_EVALUATIONS", "2")),
        adaptive_min_confidence=os.getenv("ADAPTIVE_MIN_CONFIDENCE", "medium").strip().lower(),
        adaptive_initial_difficulty=os.getenv("ADAPTIVE_INITIAL_DIFFICULTY", "Medium").strip(),
        adaptive_allow_dynamic_generation=_parse_bool(
            os.getenv("ADAPTIVE_ALLOW_DYNAMIC_GENERATION"), default=True
        ),
        followup_auto_enabled=_parse_bool(os.getenv("FOLLOWUP_AUTO_ENABLED"), default=True),
        max_followups_per_question=int(os.getenv("MAX_FOLLOWUPS_PER_QUESTION", "2")),
        max_followups_per_session=int(os.getenv("MAX_FOLLOWUPS_PER_SESSION", "5")),
        max_followup_depth=int(os.getenv("MAX_FOLLOWUP_DEPTH", "2")),
        min_remaining_minutes_for_followup=int(
            os.getenv("MIN_REMAINING_MINUTES_FOR_FOLLOWUP", "2")
        ),
        followup_duplicate_similarity_threshold=float(
            os.getenv("FOLLOWUP_DUPLICATE_SIMILARITY_THRESHOLD", "0.84")
        ),
        followup_temperature=float(os.getenv("FOLLOWUP_TEMPERATURE", "0.2")),
        followup_max_tokens=int(os.getenv("FOLLOWUP_MAX_TOKENS", "1024")),
        stt_model=os.getenv("OPENAI_STT_MODEL", "whisper-1").strip(),
        tts_model=os.getenv("OPENAI_TTS_MODEL", "tts-1").strip(),
        tts_voice=os.getenv("OPENAI_TTS_VOICE", "alloy").strip(),
        tts_speed=float(os.getenv("OPENAI_TTS_SPEED", "1.0")),
        voice_max_audio_mb=int(os.getenv("VOICE_MAX_AUDIO_MB", "20")),
        voice_max_audio_seconds=int(os.getenv("VOICE_MAX_AUDIO_SECONDS", "300")),
        voice_min_audio_bytes=int(os.getenv("VOICE_MIN_AUDIO_BYTES", "512")),
        voice_retain_audio_default=_parse_bool(os.getenv("VOICE_RETAIN_AUDIO_DEFAULT"), default=False),
        voice_audio_storage_dir=(
            Path(os.getenv("VOICE_AUDIO_STORAGE_DIR"))
            if os.getenv("VOICE_AUDIO_STORAGE_DIR")
            else PROJECT_ROOT / "storage" / "voice_audio"
        ),
        voice_default_language=os.getenv("VOICE_DEFAULT_LANGUAGE") or None,
        webrtc_stun_urls=_parse_csv(
            os.getenv("WEBRTC_STUN_URLS"),
            default=["stun:stun.l.google.com:19302"],
        ),
        webrtc_turn_url=os.getenv("WEBRTC_TURN_URL") or None,
        webrtc_turn_username=os.getenv("WEBRTC_TURN_USERNAME") or None,
        webrtc_turn_credential=os.getenv("WEBRTC_TURN_CREDENTIAL") or None,
        webrtc_ice_transport_policy=os.getenv("WEBRTC_ICE_TRANSPORT_POLICY", "all").strip().lower(),
        recording_storage_provider=os.getenv("RECORDING_STORAGE_PROVIDER", "local").strip().lower(),
        recording_storage_dir=(
            Path(os.getenv("RECORDING_STORAGE_DIR"))
            if os.getenv("RECORDING_STORAGE_DIR")
            else PROJECT_ROOT / "storage" / "recordings"
        ),
        recording_max_file_mb=int(os.getenv("RECORDING_MAX_FILE_MB", "150")),
        recording_signed_url_ttl_seconds=int(os.getenv("RECORDING_SIGNED_URL_TTL_SECONDS", "300")),
        recording_token_secret=os.getenv("RECORDING_TOKEN_SECRET") or None,
        recording_s3_bucket=os.getenv("RECORDING_S3_BUCKET") or None,
        recording_s3_region=os.getenv("RECORDING_S3_REGION") or None,
        recording_s3_endpoint_url=os.getenv("RECORDING_S3_ENDPOINT_URL") or None,
        recording_s3_access_key_id=os.getenv("RECORDING_S3_ACCESS_KEY_ID") or None,
        recording_s3_secret_access_key=os.getenv("RECORDING_S3_SECRET_ACCESS_KEY") or None,
        analytics_methodology_version=os.getenv("ANALYTICS_METHODOLOGY_VERSION", "14.0").strip(),
        analytics_min_answers_per_category=int(os.getenv("ANALYTICS_MIN_ANSWERS_PER_CATEGORY", "2")),
        analytics_min_sessions_for_readiness=int(os.getenv("ANALYTICS_MIN_SESSIONS_FOR_READINESS", "2")),
        analytics_min_answers_for_readiness=int(os.getenv("ANALYTICS_MIN_ANSWERS_FOR_READINESS", "4")),
        analytics_min_mistake_occurrences=int(os.getenv("ANALYTICS_MIN_MISTAKE_OCCURRENCES", "2")),
        readiness_ready_threshold=float(os.getenv("READINESS_READY_THRESHOLD", "78.0")),
        readiness_developing_threshold=float(os.getenv("READINESS_DEVELOPING_THRESHOLD", "62.0")),
    )
