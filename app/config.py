from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    TOKEN: str
    TMDB_API_KEY: str
    # Optional: adds the Rotten Tomatoes score to title cards.
    OMDB_API_KEY: str = ""
    HISTORY_CLEAR_LIMIT: int = 10
    # How many picks per list the web UI keeps (the bot keeps HISTORY_CLEAR_LIMIT).
    # The history search and export are only as good as what is still stored.
    WEB_HISTORY_LIMIT: int = 500
    DB_PATH: str = "bot_data.db"
    LOG_LEVEL: str = "INFO"

    WATCH_LINK_TEMPLATE: str = ""

    TRUST_PROXY_HEADERS: bool = False

    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8")


settings = Settings()  # type: ignore[call-arg]
