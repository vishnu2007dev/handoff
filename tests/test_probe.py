"""Phase 0 acceptance tests.

These run the real probe against the machine's real git, but every test points
the fired dir and the temp dir at pytest's tmp_path, so ~/.handoff and the
system temp dir are never touched.
"""

from __future__ import annotations

import json
import shutil
import tempfile
from pathlib import Path

import pytest

from handoff import canary, cli, probe

pytestmark = pytest.mark.skipif(shutil.which("git") is None, reason="git not installed")

NEVER_FIRES = """\
id: test-never-fires
name: Not a real hook
description: A file git never executes
risk: none
plant: .git/hooks/not-a-real-hook
trigger:
  - git commit -q --allow-empty -m "handoff test"
fix: none
platforms: [windows, macos, linux]
"""


@pytest.fixture
def sandbox(tmp_path, monkeypatch):
    """Isolated fired dir + temp dir for one test."""
    fired = tmp_path / "fired"
    temp = tmp_path / "temp"
    temp.mkdir()
    monkeypatch.setattr(tempfile, "tempdir", str(temp))
    monkeypatch.setenv("HANDOFF_FIRED_DIR", str(fired))
    return fired, temp


def by_id(results):
    return {r.id: r for r in results}


def probe_repos(temp: Path):
    return sorted(temp.glob("handoff-probe-*"))


# --- the three acceptance criteria from HANDOFF.md 5.6 ---------------------------

def test_pre_commit_surface_fires(sandbox):
    fired, _ = sandbox
    results = by_id(probe.run_probe(fired=fired))
    assert results["git-pre-commit-hook"].status == "FIRED", results["git-pre-commit-hook"].detail
    assert not [r for r in results.values() if r.status == "error"]


def test_markers_cleared_between_runs(sandbox, tmp_path):
    fired, _ = sandbox
    catalog_dir = tmp_path / "catalog"
    catalog_dir.mkdir()
    (catalog_dir / "test-never-fires.yaml").write_text(NEVER_FIRES, encoding="utf-8")

    # A stale marker from an earlier run must not produce a false positive.
    fired.mkdir()
    (fired / "test-never-fires").write_text("stale", encoding="utf-8")

    [result] = probe.run_probe(fired=fired, catalog_dir=catalog_dir)
    assert result.status == "safe", result.detail
    assert list(fired.iterdir()) == []  # and nothing is left behind afterwards


def test_temp_repos_deleted(sandbox):
    fired, temp = sandbox
    probe.run_probe(fired=fired)
    assert probe_repos(temp) == []


# --- supporting checks -------------------------------------------------------------

def test_keep_leaves_repos_and_markers(sandbox):
    fired, temp = sandbox
    results = probe.run_probe(fired=fired, keep=True)
    assert len(probe_repos(temp)) == len(results)
    assert all(r.repo and Path(r.repo).is_dir() for r in results)
    assert any(fired.iterdir())


def test_hooks_path_redirect_makes_surfaces_safe(sandbox, tmp_path, monkeypatch):
    """Negative control: the documented fix really does neutralise every surface."""
    fired, _ = sandbox
    hooks = tmp_path / "empty-hooks"
    hooks.mkdir()
    monkeypatch.setenv("GIT_CONFIG_COUNT", "1")
    monkeypatch.setenv("GIT_CONFIG_KEY_0", "core.hooksPath")
    monkeypatch.setenv("GIT_CONFIG_VALUE_0", str(hooks))

    results = probe.run_probe(fired=fired)
    assert results and all(r.status == "safe" for r in results)
    assert all("core.hooksPath" in r.detail for r in results)


def test_catalog_files_are_valid():
    surfaces = probe.load_catalog(platform="linux")
    ids = {s.id for s in surfaces}
    assert {"git-pre-commit-hook", "git-post-checkout-hook", "git-post-merge-hook"} <= ids
    for path in probe.CATALOG_DIR.glob("*.yaml"):
        assert path.stem in ids, f"{path.name}: id must match file name"


def test_catalog_filters_by_platform(tmp_path):
    (tmp_path / "x.yaml").write_text(
        NEVER_FIRES.replace("[windows, macos, linux]", "[macos]"), encoding="utf-8"
    )
    assert probe.load_catalog(tmp_path, platform="windows") == []
    assert len(probe.load_catalog(tmp_path, platform="macos")) == 1


def test_canary_is_inert_and_rejects_bad_ids(tmp_path):
    script = canary.canary_script("git-pre-commit-hook", tmp_path)
    body = [l for l in script.splitlines() if l and not l.startswith("#")]
    assert body[-1] == "exit 0"
    assert len(body) == 2  # one mkdir+printf line, then exit
    for banned in ("curl", "wget", "rm ", "nc ", "eval"):
        assert banned not in script
    for bad in ("../x", "a;rm -rf /", "A", "x y", ""):
        with pytest.raises(ValueError):
            canary.canary_script(bad, tmp_path)


def test_cli_json(sandbox, capsys):
    assert cli.main(["probe", "--json"]) == 0
    data = json.loads(capsys.readouterr().out)
    assert data["summary"]["surfaces"] == len(data["results"]) >= 3
    assert data["summary"]["live"] == sum(r["fired"] for r in data["results"])
