"""Settings API — configure AI provider and KiCad path."""

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel

from src.settings.config import AIProvider, load_config, save_config


router = APIRouter(prefix="/settings", tags=["settings"])


class SetupRequest(BaseModel):
    provider: str
    api_key: str
    model: str
    kicad_path: str | None = None
    projects_dir: str | None = None
    github_token: str | None = None


class SetupResponse(BaseModel):
    success: bool
    message: str


@router.get("/")
async def get_settings() -> dict:
    config = load_config()
    result = config.model_dump()
    if result.get("ai_provider") and result["ai_provider"].get("api_key"):
        result["ai_provider"]["api_key"] = "***"
    if result.get("github_token"):
        result["github_token"] = "***"
    return result


@router.post("/setup", response_model=SetupResponse)
async def setup(request: SetupRequest) -> SetupResponse:
    if request.provider not in ("claude", "openai", "openrouter"):
        raise HTTPException(
            status_code=400, detail="Invalid provider. Use: claude, openai, openrouter"
        )

    config = load_config()
    config.ai_provider = AIProvider(
        provider=request.provider,
        api_key=request.api_key,
        model=request.model,
    )
    if request.kicad_path:
        config.kicad_path = request.kicad_path
    if request.projects_dir:
        config.projects_dir = request.projects_dir
    # Store empty string as None so we don't encrypt/store a blank token
    config.github_token = request.github_token or None

    save_config(config)
    return SetupResponse(success=True, message="Settings saved successfully")


@router.delete("/api-key", response_model=SetupResponse)
async def clear_api_key() -> SetupResponse:
    config = load_config()
    config.ai_provider = None
    save_config(config)
    return SetupResponse(success=True, message="API key cleared")
