from pydantic_settings import BaseSettings, SettingsConfigDict

class Settings(BaseSettings):
    app_name: str = "AI Customer Support System"
    app_env: str = "development"
    debug: bool = True

    confidence_threshold: float = 0.7
    max_conversation_turns: int = 5

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )


settings = Settings()
