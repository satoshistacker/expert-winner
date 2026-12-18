import os, subprocess, sqlite3
from pathlib import Path

ROOT = Path("/home/skytorres/Documents/JupiterRobot")

def index_full_repo() -> dict:
    files = [str(p.relative_to(ROOT)) for p in ROOT.rglob("*") if p.suffix in (".py", ".rs", ".zig", ".sol") and ".venv" not in p.parts and "node_modules" not in p.parts]
    return {"total_code_files": len(files), "sample": files[:15]}

def search_repo(query: str, limit: int = 10) -> list:
    q = query.lower()
    matches = []
    for p in ROOT.rglob("*"):
        if p.suffix in (".py", ".rs", ".zig", ".sol") and ".venv" not in p.parts:
            if q in p.name.lower():
                matches.append(str(p.relative_to(ROOT)))
                if len(matches) >= limit:
                    break
    return matches

def run_repo_script(rel_path: str, args: list = []) -> dict:
    target = (ROOT / rel_path).resolve()
    if not str(target).startswith(str(ROOT)) or not target.exists():
        return {"error": "Invalid or missing repo path"}
    res = subprocess.run(["python3", str(target), *args], cwd=str(ROOT), capture_output=True, text=True, timeout=30)
    return {"returncode": res.returncode, "stdout": res.stdout[-2000:], "stderr": res.stderr[-1000:]}
