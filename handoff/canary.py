"""Inert canaries.

A canary's ONLY effect when executed is to write a marker file named after its
surface into the fired directory. No payloads, no deletion, no network.

All platform-specific detail about canary scripts lives in this module.
"""

from __future__ import annotations

import os
import re
from pathlib import Path

_SURFACE_ID = re.compile(r"^[a-z0-9][a-z0-9-]*$")


def fired_dir() -> Path:
    """Directory where canaries drop markers (override with HANDOFF_FIRED_DIR)."""
    override = os.environ.get("HANDOFF_FIRED_DIR")
    return Path(override) if override else Path.home() / ".handoff" / "fired"


def _check_id(surface_id: str) -> str:
    # Surface ids are interpolated into a shell script, so keep them boring.
    if not _SURFACE_ID.match(surface_id):
        raise ValueError(f"invalid surface id: {surface_id!r}")
    return surface_id


def _sh_path(path: Path) -> str:
    """Path as POSIX sh (incl. Git for Windows' sh) understands it, single-quoted."""
    text = Path(path).resolve().as_posix()  # C:\Users\x -> C:/Users/x, which Git's sh accepts
    if "'" in text:
        raise ValueError(f"fired dir path contains a single quote: {text!r}")
    return f"'{text}'"


def canary_script(surface_id: str, fired: Path | None = None) -> str:
    """POSIX sh canary. On Windows, git runs hooks through its bundled sh.exe,
    so the same script works on Windows, macOS and Linux.

    It always exits 0, so it never blocks the git action that triggered it.
    """
    _check_id(surface_id)
    d = _sh_path(fired or fired_dir())
    return (
        "#!/bin/sh\n"
        "# Handoff canary (inert): only writes a marker file. Safe to delete.\n"
        f"mkdir -p {d} && "
        f"printf '%s' \"$(date -Ins 2>/dev/null || date)\" > {d}/{surface_id}\n"
        "exit 0\n"
    )


def clear_markers(fired: Path | None = None) -> None:
    """Remove all markers so stale ones can never cause a false positive."""
    d = Path(fired or fired_dir())
    if not d.is_dir():
        return
    for marker in d.iterdir():
        if marker.is_file():
            marker.unlink()


def has_fired(surface_id: str, fired: Path | None = None) -> bool:
    return (Path(fired or fired_dir()) / _check_id(surface_id)).is_file()
