"""Render probe results as a text handoff map or as JSON."""

from __future__ import annotations

import datetime as _dt
import json
import socket

from handoff import __version__
from handoff.probe import Result, current_platform


def _summary(results: list[Result]) -> str:
    live = sum(r.fired for r in results)
    errors = sum(r.status == "error" for r in results)
    text = f"{live} of {len(results)} surfaces live."
    if errors:
        text += f" {errors} could not be tested."
    return text


def to_text(results: list[Result]) -> str:
    today = _dt.date.today().isoformat()
    width = max((len(r.id) for r in results), default=0)
    lines = [f"Handoff map  —  {today}  —  {socket.gethostname()}"]
    for r in results:
        tag = {"FIRED": "FIRED", "safe": "safe ", "error": "error"}[r.status]
        lines.append(f"  [{tag}] {r.id:<{width}}  {r.description}")
        if r.fired:
            lines.append(f"          fix: {r.fix}")
        if r.detail:
            lines.append(f"          note: {r.detail}")
        if r.repo:
            lines.append(f"          repo kept at: {r.repo}")
    lines.append(f"Summary: {_summary(results)}")
    return "\n".join(lines)


def to_json(results: list[Result]) -> str:
    return json.dumps(
        {
            "tool": "handoff",
            "version": __version__,
            "date": _dt.datetime.now().astimezone().isoformat(timespec="seconds"),
            "host": socket.gethostname(),
            "platform": current_platform(),
            "summary": {
                "surfaces": len(results),
                "live": sum(r.fired for r in results),
                "errors": sum(r.status == "error" for r in results),
            },
            "results": [r.to_dict() for r in results],
        },
        indent=2,
        ensure_ascii=False,
    )
