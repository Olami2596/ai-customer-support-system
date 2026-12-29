from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    app_name: str = "AI Customer Support System"
    app_env: str = "development"
    # Explicit opt-in: routes external ticket/email actions to in-process demo adapters.
    demo_mode: bool = False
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

    # Airtable
    airtable_api_key: str | None = None
    airtable_base_id: str | None = None
    airtable_timeout_seconds: float = 15.0
    airtable_max_retries: int = 2

    # Resend
    resend_api_key: str | None = None
    sender_email: str | None = None
    resend_timeout_seconds: float = 15.0
    email_mode: str = "development"
    resend_test_email: str | None = None

    # CSAT
    csat_token_expiry_hours: int = 72
    secret_key: str | None = None
    app_base_url: str = "http://127.0.0.1:8000"

    # Support agent authentication
    support_agent_api_key: str | None = None

    # Automated Weekly Reporting
    report_scheduler_enabled: bool = False
    report_recipient_email: str | None = None

    report_schedule_day_of_week: str = "mon"
    report_schedule_hour: int = 8
    report_schedule_minute: int = 0
    report_schedule_timezone: str = "Africa/Lagos"

    # Embeddings
    embedding_model_name: str = "sentence-transformers/all-MiniLM-L6-v2"
    embedding_dimension: int = 384

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )


settings = Settings()
