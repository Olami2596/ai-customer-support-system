from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    app_name: str = "AI Customer Support System"
    app_env: str = "development"
    debug: bool = True
    confidence_threshold: float = 0.7
    max_conversation_turns: int = 5

    # Pinecone
    pinecone_api_key: str | None = None
    pinecone_index_name: str = "nexaflow-knowledge"
    pinecone_cloud: str = "aws"
    pinecone_region: str = "us-east-1"
    pinecone_namespace: str = "nexaflow"

    # LLM providers
    gemini_api_key: str | None = None
    gemini_model: str = "gemini-3.5-flash-lite"

    groq_api_key: str | None = None
    groq_model: str = "openai/gpt-oss-20b"

    # Zendesk OAuth
    zendesk_subdomain: str | None = None
    zendesk_client_id: str | None = None
    zendesk_client_secret: str | None = None
    zendesk_oauth_scope: str = "tickets:read tickets:write"
    zendesk_timeout_seconds: float = 15.0
    zendesk_max_retries: int = 2

    # Embeddings
    embedding_model_name: str = "sentence-transformers/all-MiniLM-L6-v2"
    embedding_dimension: int = 384

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )


settings = Settings()
