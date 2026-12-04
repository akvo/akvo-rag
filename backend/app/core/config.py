import os
import warnings
from typing import Any, Optional

from pydantic import field_validator
from pydantic_settings import BaseSettings

# Suppress deprecation warnings from authlib
try:
    from authlib.deprecate import AuthlibDeprecationWarning

    warnings.filterwarnings("ignore", category=AuthlibDeprecationWarning)
except ImportError:
    pass


def _parse_port(env_var: str, default: int) -> int:
    """Parse a port env var, handling K8s tcp://host:port values."""
    val = os.getenv(env_var, "")
    if val.isdigit():
        return int(val)
    if val.startswith("tcp://") and ":" in val:
        port_part = val.rsplit(":", 1)[-1]
        if port_part.isdigit():
            return int(port_part)
    return default


class Settings(BaseSettings):
    @field_validator(
        "POSTGRES_PORT", "MYSQL_PORT", "SMTP_PORT", mode="before"
    )
    @classmethod
    def _coerce_k8s_port(cls, v: Any) -> int:
        """Handle K8s auto-injected tcp://host:port env vars."""
        if isinstance(v, int):
            return v
        s = str(v).strip()
        if s.isdigit():
            return int(s)
        if s.startswith("tcp://") and ":" in s:
            port_part = s.rsplit(":", 1)[-1]
            if port_part.isdigit():
                return int(port_part)
        return 0
    PROJECT_NAME: str = "Akvo RAG"  # Project name
    VERSION: str = "0.1.0"  # Project version
    API_V1_STR: str = "/api/v1"  # API version string

    # CORS settings (comma-separated origins from env)
    BACKEND_CORS_ORIGINS: list[str] = [
        origin.strip()
        for origin in os.getenv(
            "BACKEND_CORS_ORIGINS",
            "http://localhost:3000,http://127.0.0.1:3000,"
            "http://localhost:3010,http://127.0.0.1:3010",
        ).split(",")
        if origin.strip()
    ]

    # Database (PostgreSQL) settings
    POSTGRES_SERVER: str = os.getenv(
        "POSTGRES_SERVER", os.getenv("POSTGRES_HOST", "postgres")
    )
    POSTGRES_PORT: int = _parse_port("POSTGRES_PORT", 5432)
    POSTGRES_USER: str = os.getenv("POSTGRES_USER", "postgres")
    POSTGRES_PASSWORD: str = os.getenv("POSTGRES_PASSWORD", "postgres")
    POSTGRES_DB: str = os.getenv("POSTGRES_DB", "akvo_rag")
    DATABASE_URL: Optional[str] = os.getenv("DATABASE_URL")
    SQLALCHEMY_DATABASE_URI: Optional[str] = None

    # Legacy MySQL settings (kept for backwards-compatibility fallback)
    MYSQL_SERVER: str = os.getenv("MYSQL_SERVER", "localhost")
    MYSQL_PORT: int = _parse_port("MYSQL_PORT", 3306)
    MYSQL_USER: str = os.getenv("MYSQL_USER", "ragwebui")
    MYSQL_PASSWORD: str = os.getenv("MYSQL_PASSWORD", "ragwebui")
    MYSQL_DATABASE: str = os.getenv("MYSQL_DATABASE", "ragwebui")

    @property
    def get_database_url(self) -> str:
        if self.SQLALCHEMY_DATABASE_URI:
            return self.SQLALCHEMY_DATABASE_URI
        if self.DATABASE_URL:
            url = self.DATABASE_URL
            if url.startswith("postgresql+asyncpg://"):
                return url.replace(
                    "postgresql+asyncpg://",
                    "postgresql+psycopg2://",
                )
            return url
        user = self.POSTGRES_USER
        password = self.POSTGRES_PASSWORD
        server = self.POSTGRES_SERVER
        port = self.POSTGRES_PORT
        db = self.POSTGRES_DB
        return f"postgresql+psycopg2://{user}:{password}@{server}:{port}/{db}"

    @property
    def get_async_database_url(self) -> str:
        if self.DATABASE_URL:
            url = self.DATABASE_URL
            if url.startswith("postgresql://"):
                return url.replace(
                    "postgresql://",
                    "postgresql+asyncpg://",
                )
            if url.startswith("postgresql+psycopg2://"):
                return url.replace(
                    "postgresql+psycopg2://",
                    "postgresql+asyncpg://",
                )
            return url
        user = self.POSTGRES_USER
        password = self.POSTGRES_PASSWORD
        server = self.POSTGRES_SERVER
        port = self.POSTGRES_PORT
        db = self.POSTGRES_DB
        return f"postgresql+asyncpg://{user}:{password}@{server}:{port}/{db}"

    # JWT settings
    SECRET_KEY: str = os.getenv("SECRET_KEY", "your-secret-key-here")
    ALGORITHM: str = "HS256"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = int(
        os.getenv("ACCESS_TOKEN_EXPIRE_MINUTES", "10080")
    )

    # Chat Provider settings
    CHAT_PROVIDER: str = os.getenv("CHAT_PROVIDER", "openai")

    # OpenAI settings
    OPENAI_API_BASE: str = os.getenv(
        "OPENAI_API_BASE", "https://api.openai.com/v1"
    )
    OPENAI_API_KEY: str = os.getenv(
        "OPENAI_API_KEY", "your-openai-api-key-here"
    )
    OPENAI_MODEL: str = os.getenv("OPENAI_MODEL", "gpt-4o")
    OPENAI_MODEL_FAST: str = os.getenv("OPENAI_MODEL_FAST", "gpt-4o-mini")
    OPENAI_MODEL_SYNTHESIS: str = os.getenv(
        "OPENAI_MODEL_SYNTHESIS", os.getenv("OPENAI_MODEL", "gpt-4o")
    )

    # DashScope settings
    DASH_SCOPE_API_KEY: str = os.getenv("DASH_SCOPE_API_KEY", "")

    # Deepseek settings
    DEEPSEEK_API_KEY: str = ""
    DEEPSEEK_API_BASE: str = "https://api.deepseek.com/v1"  # 默认 API 地址
    DEEPSEEK_MODEL: str = "deepseek-chat"  # 默认模型名称
    DEEPSEEK_MODEL_FAST: str = os.getenv(
        "DEEPSEEK_MODEL_FAST", "deepseek-chat"
    )
    DEEPSEEK_MODEL_SYNTHESIS: str = os.getenv(
        "DEEPSEEK_MODEL_SYNTHESIS",
        os.getenv("DEEPSEEK_MODEL", "deepseek-chat"),
    )

    # Ollama settings
    OLLAMA_API_BASE: str = "http://localhost:11434"
    OLLAMA_MODEL: str = "deepseek-r1:7b"
    OLLAMA_MODEL_FAST: str = os.getenv("OLLAMA_MODEL_FAST", "qwen2.5:3b")
    OLLAMA_MODEL_SYNTHESIS: str = os.getenv(
        "OLLAMA_MODEL_SYNTHESIS",
        os.getenv("OLLAMA_MODEL", "deepseek-r1:7b"),
    )

    # REDIS settings
    REDIS_URL: str = os.getenv("REDIS_URL", "redis://localhost:6379/0")

    # KB MCP Server
    KNOWLEDGE_BASES_MCP: str = os.getenv(
        "KNOWLEDGE_BASES_MCP", "http://localhost:8100/mcp/"
    )
    KNOWLEDGE_BASES_API_KEY: str = os.getenv(
        "KNOWLEDGE_BASES_API_KEY", "your-kb-api-key-here"
    )
    KNOWLEDGE_BASES_API_ENDPOINT: str = os.getenv(
        "KNOWLEDGE_BASES_API_ENDPOINT", "http:localhost:8100"
    )

    # Weather MCP Server
    USE_ONLY_FREE_WEATHER_MCP_TOOLS: bool = True
    WEATHER_MCP: str = os.getenv("WEATHER_MCP", "http://localhost:8200/mcp/")

    # Email settings (SMTP)
    SMTP_HOST: str = os.getenv("SMTP_HOST", "akvomail.org")
    SMTP_PORT: int = _parse_port("SMTP_PORT", 465)
    SMTP_USER: str = os.getenv("SMTP_USER", "")
    SMTP_PASS: str = os.getenv("SMTP_PASS", "")
    SMTP_USE_TLS: bool = os.getenv("SMTP_USE_TLS", "True").lower() == "true"

    # Web domain for email links
    WEBDOMAIN: str = os.getenv("WEBDOMAIN", "127.0.0.1.nip.io")

    # Password reset token expiration (in minutes)
    PASSWORD_RESET_TOKEN_EXPIRE_MINUTES: int = int(
        os.getenv("PASSWORD_RESET_TOKEN_EXPIRE_MINUTES", "60")
    )

    # MinIO Object Storage
    MINIO_ENDPOINT: str = os.getenv("MINIO_ENDPOINT", "minio:9000")
    MINIO_ACCESS_KEY: str = os.getenv("MINIO_ACCESS_KEY", "minioadmin")
    MINIO_SECRET_KEY: str = os.getenv("MINIO_SECRET_KEY", "minioadmin")
    MINIO_BUCKET_DOCUMENTS: str = os.getenv(
        "MINIO_BUCKET_DOCUMENTS", "documents"
    )
    MINIO_SECURE: bool = os.getenv("MINIO_SECURE", "False").lower() == "true"

    # Local development: allow HTTP callback URLs (default: False)
    ALLOW_HTTP_CALLBACKS: bool = (
        os.getenv("ALLOW_HTTP_CALLBACKS", "False").lower() == "true"
    )

    class Config:
        env_file = ".env"


settings = Settings()
