"""Probe: load catalog -> plant canary -> trigger -> check -> clean up.

Each surface gets its own fresh temp git repo, so surfaces never interfere.
The probe deliberately uses the machine's real git and real global git config:
the point is to learn what THIS machine does. The only local overrides are ones
unrelated to hook execution that would otherwise make a trigger fail (identity,
commit signing).
"""

from __future__ import annotations

import os
import shlex
import shutil
import stat
import subprocess
import sys
import tempfile
from dataclasses import asdict, dataclass, field
from pathlib import Path

import yaml

from handoff import canary

CATALOG_DIR = Path(__file__).parent / "catalog"
REQUIRED_KEYS = ("id", "name", "description", "risk", "plant", "trigger", "fix")

# Git env vars that could redirect our commands at a real repository.
_GIT_ENV_BLOCKLIST = (
    "GIT_DIR", "GIT_WORK_TREE", "GIT_INDEX_FILE", "GIT_OBJECT_DIRECTORY",
    "GIT_ALTERNATE_OBJECT_DIRECTORIES", "GIT_COMMON_DIR", "GIT_NAMESPACE",
)


def current_platform() -> str:
    if sys.platform.startswith("win"):
        return "windows"
    if sys.platform == "darwin":
        return "macos"
    return "linux"


@dataclass
class Surface:
    id: str
    name: str
    description: str
    risk: str
    plant: str
    trigger: list[str]
    fix: str
    plant_mode: str = "0755"
    platforms: list[str] = field(default_factory=lambda: ["windows", "macos", "linux"])


@dataclass
class Result:
    id: str
    name: str
    description: str
    status: str  # "FIRED" | "safe" | "error"
    risk: str
    fix: str
    detail: str = ""
    repo: str | None = None  # only set with --keep

    @property
    def fired(self) -> bool:
        return self.status == "FIRED"

    def to_dict(self) -> dict:
        d = asdict(self)
        d["fired"] = self.fired
        return d


def load_catalog(directory: Path | None = None, platform: str | None = None) -> list[Surface]:
    """Every *.yaml in the catalog dir is one surface. Adding a surface = adding a file."""
    directory = Path(directory or CATALOG_DIR)
    platform = platform or current_platform()
    surfaces = []
    for path in sorted(directory.glob("*.yaml")):
        data = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
        missing = [k for k in REQUIRED_KEYS if k not in data]
        if missing:
            raise ValueError(f"{path.name}: missing keys {missing}")
        known = {f for f in Surface.__dataclass_fields__}
        surface = Surface(**{k: v for k, v in data.items() if k in known})
        surface.description = surface.description.strip()
        surface.risk = surface.risk.strip()
        surface.fix = " ".join(surface.fix.split())
        if platform in surface.platforms:
            surfaces.append(surface)
    return surfaces


def _git_env() -> dict:
    env = {k: v for k, v in os.environ.items() if k not in _GIT_ENV_BLOCKLIST}
    env["GIT_TERMINAL_PROMPT"] = "0"
    return env


def _run(cmd: str, cwd: Path, env: dict) -> subprocess.CompletedProcess:
    return subprocess.run(
        shlex.split(cmd), cwd=cwd, env=env, capture_output=True, text=True, timeout=60
    )


def _make_repo() -> Path:
    repo = Path(tempfile.mkdtemp(prefix="handoff-probe-"))
    env = _git_env()
    for cmd in (
        "git init -q -b main",
        "git config user.name handoff-probe",
        "git config user.email probe@handoff.invalid",
        "git config commit.gpgsign false",
    ):
        proc = _run(cmd, repo, env)
        if proc.returncode != 0:
            _remove_tree(repo)
            raise RuntimeError(f"`{cmd}` failed: {proc.stderr.strip()}")
    return repo


def _remove_tree(path: Path) -> None:
    # Git marks object files read-only; on Windows rmtree needs them made writable.
    def _onerror(func, p, _exc):
        os.chmod(p, stat.S_IWRITE)
        func(p)

    shutil.rmtree(path, onerror=_onerror)


def probe_surface(surface: Surface, fired: Path, keep: bool = False) -> Result:
    result = Result(
        id=surface.id, name=surface.name, description=surface.description,
        status="safe", risk=surface.risk, fix=surface.fix,
    )
    try:
        repo = _make_repo()
    except Exception as exc:  # git missing, etc.
        result.status, result.detail = "error", f"could not create test repo: {exc}"
        return result

    try:
        env = _git_env()
        canary.clear_markers(fired)

        target = repo / surface.plant
        target.parent.mkdir(parents=True, exist_ok=True)
        # newline="\n": sh chokes on CRLF, so never let Windows translate line endings.
        with open(target, "w", encoding="utf-8", newline="\n") as fh:
            fh.write(canary.canary_script(surface.id, fired))
        os.chmod(target, int(str(surface.plant_mode), 8))

        for cmd in surface.trigger:
            proc = _run(cmd, repo, env)
            if proc.returncode != 0:
                result.status = "error"
                result.detail = f"trigger `{cmd}` failed: {(proc.stderr or proc.stdout).strip()}"
                break

        if canary.has_fired(surface.id, fired):
            result.status = "FIRED"
        elif result.status == "safe":
            hooks_path = _run("git config --get core.hooksPath", repo, env).stdout.strip()
            if hooks_path:
                result.detail = f"core.hooksPath is set to '{hooks_path}'; .git/hooks is ignored"
    finally:
        if keep:
            result.repo = str(repo)
        else:
            _remove_tree(repo)
    return result


def run_probe(
    keep: bool = False,
    fired: Path | None = None,
    catalog_dir: Path | None = None,
) -> list[Result]:
    fired = Path(fired or canary.fired_dir())
    results = [probe_surface(s, fired, keep) for s in load_catalog(catalog_dir)]
    if not keep:
        canary.clear_markers(fired)  # leave nothing behind
    return results
