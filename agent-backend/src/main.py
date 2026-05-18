"""KiCad Agentic Studio — FastAPI backend."""

from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from src.chat.projects_router import router as projects_router
from src.chat.router import router as chat_router
from src.chat.settings_router import router as settings_router
from src.mcp.client import init_mcp_client, shutdown_mcp_client
from src.settings.config import settings


@asynccontextmanager
async def lifespan(app: FastAPI):
    # Start MCP server subprocess on launch
    try:
        await init_mcp_client(settings.mcp_server_path)
        print(f"MCP server started: {settings.mcp_server_path}")
    except Exception as e:
        print(f"Warning: MCP server failed to start: {e}")
        print("KiCad tools will be unavailable until MCP server is running.")
    yield
    # Shutdown MCP server on exit
    await shutdown_mcp_client()


app = FastAPI(
    title="KiCad Agentic Studio",
    description="AI-powered electronics design studio backend",
    version="0.1.0",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5173", "http://localhost:3000"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(chat_router)
app.include_router(settings_router)
app.include_router(projects_router)


@app.get("/health")
async def health() -> dict:
    return {"status": "ok", "version": "0.1.0"}
