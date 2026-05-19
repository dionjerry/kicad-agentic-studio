"""Projects API — create, list, and open KiCad projects."""

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel

from src.projects.manager import commit_project, create_project, list_projects, open_project


router = APIRouter(prefix="/projects", tags=["projects"])


class CreateProjectRequest(BaseModel):
    name: str


@router.get("/")
async def get_projects() -> list:
    return list_projects()


@router.post("/")
async def post_create_project(request: CreateProjectRequest) -> dict:
    try:
        return create_project(request.name)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e)) from e


@router.get("/open")
async def get_open_project(path: str) -> dict:
    try:
        return open_project(path)
    except ValueError as e:
        raise HTTPException(status_code=404, detail=str(e)) from e


@router.post("/commit")
async def post_commit(path: str, message: str = "Manual commit") -> dict:
    try:
        sha = commit_project(path, message)
        return {"sha": sha}
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e)) from e
