"""Git-based KiCad project management."""

from pathlib import Path
from typing import Any

import git

from src.settings.config import load_config


def _projects_dir() -> Path:
    config = load_config()
    path = Path(config.projects_dir)
    path.mkdir(parents=True, exist_ok=True)
    return path


def list_projects() -> list[dict[str, Any]]:
    base = _projects_dir()
    projects = []
    for entry in sorted(base.iterdir()):
        if entry.is_dir() and (entry / ".git").exists():
            try:
                repo = git.Repo(entry)
                commits = list(repo.iter_commits(max_count=1))
                last_commit = commits[0].committed_datetime.isoformat() if commits else None
            except Exception:
                last_commit = None
            projects.append(
                {
                    "name": entry.name,
                    "path": str(entry),
                    "last_modified": last_commit,
                    "files": [f.name for f in entry.glob("*.kicad_*")],
                }
            )
    return projects


def create_project(name: str) -> dict[str, Any]:
    base = _projects_dir()
    project_path = base / name
    if project_path.exists():
        raise ValueError(f"Project '{name}' already exists")

    project_path.mkdir(parents=True)
    repo = git.Repo.init(project_path)

    # Create minimal KiCad project file
    pro_file = project_path / f"{name}.kicad_pro"
    pro_file.write_text(
        '{\n  "meta": {\n    "filename": "' + name + '.kicad_pro",\n    "version": 1\n  }\n}\n'
    )

    gitignore = project_path / ".gitignore"
    gitignore.write_text("*.kicad_prl\n*.lck\n*-backups/\n")

    repo.index.add([pro_file.name, ".gitignore"])
    repo.index.commit(f"Initial project: {name}")

    return {"name": name, "path": str(project_path)}


def open_project(path: str) -> dict[str, Any]:
    project_path = Path(path)
    if not project_path.exists():
        raise ValueError(f"Project path does not exist: {path}")

    files = {
        "schematic": [str(f) for f in project_path.glob("*.kicad_sch")],
        "pcb": [str(f) for f in project_path.glob("*.kicad_pcb")],
        "project": [str(f) for f in project_path.glob("*.kicad_pro")],
    }
    return {"name": project_path.name, "path": str(project_path), "files": files}


def commit_project(project_path: str, message: str = "Auto-commit: design updated") -> str:
    repo = git.Repo(project_path)
    repo.git.add(A=True)
    if repo.is_dirty(untracked_files=True):
        commit = repo.index.commit(message)
        return commit.hexsha[:8]
    return "nothing to commit"
