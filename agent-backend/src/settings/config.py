"""App configuration and encrypted API key storage."""

import json
from pathlib import Path

from cryptography.fernet import Fernet
from pydantic import BaseModel
from pydantic_settings import BaseSettings


CONFIG_DIR = Path.home() / ".kicad-agentic-studio"
CONFIG_FILE = CONFIG_DIR / "config.json"
KEY_FILE = CONFIG_DIR / ".key"


def _get_or_create_key() -> bytes:
    CONFIG_DIR.mkdir(parents=True, exist_ok=True)
    if KEY_FILE.exists():
        return KEY_FILE.read_bytes()
    key = Fernet.generate_key()
    KEY_FILE.write_bytes(key)
    KEY_FILE.chmod(0o600)
    return key


def _cipher() -> Fernet:
    return Fernet(_get_or_create_key())


class AIProvider(BaseModel):
    provider: str  # "claude" | "openai" | "openrouter"
    api_key: str
    model: str


class AppConfig(BaseModel):
    ai_provider: AIProvider | None = None
    kicad_path: str | None = None
    projects_dir: str = str(Path.home() / "KiCadAgenticStudio")
    github_token: str | None = None


def load_config() -> AppConfig:
    if not CONFIG_FILE.exists():
        return AppConfig()
    try:
        data = json.loads(CONFIG_FILE.read_text())
        cipher = _cipher()
        if "ai_provider" in data and data["ai_provider"] and "api_key" in data["ai_provider"]:
            encrypted = data["ai_provider"]["api_key"].encode()
            data["ai_provider"]["api_key"] = cipher.decrypt(encrypted).decode()
        if data.get("github_token"):
            data["github_token"] = cipher.decrypt(data["github_token"].encode()).decode()
        return AppConfig(**data)
    except Exception:
        return AppConfig()


def save_config(config: AppConfig) -> None:
    CONFIG_DIR.mkdir(parents=True, exist_ok=True)
    data = config.model_dump()
    cipher = _cipher()
    if data.get("ai_provider") and data["ai_provider"].get("api_key"):
        encrypted = cipher.encrypt(data["ai_provider"]["api_key"].encode())
        data["ai_provider"]["api_key"] = encrypted.decode()
    if data.get("github_token"):
        data["github_token"] = cipher.encrypt(data["github_token"].encode()).decode()
    CONFIG_FILE.write_text(json.dumps(data, indent=2))
    CONFIG_FILE.chmod(0o600)


class Settings(BaseSettings):
    host: str = "127.0.0.1"
    port: int = 3000
    debug: bool = False
    mcp_server_path: str = str(
        Path(__file__).parent.parent.parent.parent / "mcp-server" / "main.py"
    )

    model_config = {"env_prefix": "KICAD_STUDIO_"}


settings = Settings()
