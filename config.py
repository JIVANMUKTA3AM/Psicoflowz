from pydantic_settings import BaseSettings
from functools import lru_cache


class Settings(BaseSettings):
    supabase_url: str
    supabase_service_key: str
    supabase_anon_key: str
    waha_base_url: str = "https://waha.3amgflowz.com.br"
    waha_api_key: str = ""
    mp_access_token: str = ""
    mp_webhook_secret: str = ""
    api_secret_key: str = "changeme"
    frontend_url: str = "http://localhost:3000"
    api_base_url: str = "https://api.psicoflowz.com.br"

    class Config:
        env_file = ".env"


@lru_cache
def get_settings() -> Settings:
    return Settings()
