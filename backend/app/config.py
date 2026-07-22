"""Configuração do backend — lida do .env na pasta backend/."""
from pathlib import Path
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=Path(__file__).resolve().parent.parent / ".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    # Pasta MQL5/Files/app_state do terminal MT5 (ver docs/setup.md p/ achar)
    mt5_files_dir: str = ""

    # Token exigido em /api/* e /ws (?token= ou header X-Token)
    api_token: str = "troque-este-token"

    host: str = "0.0.0.0"
    port: int = 8420

    # true = serve dados de exemplo de backend/mock/ (dev sem MT5, qualquer SO)
    mock: bool = False

    # Idade máxima (s) antes de marcar cada fonte como "stale"
    stale_css: int = 30
    stale_ifm: int = 240
    stale_atr: int = 30
    # Idade máxima do account_state.json (serviço AccountExport) p/ "connected"
    stale_account: int = 30


settings = Settings()
