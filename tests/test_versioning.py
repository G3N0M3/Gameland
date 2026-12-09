"""Tests for Gameland versioning, VERSION sync, CLI --version, and bump_version."""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path

import pytest

import gameland
from gameland.core.versioning import bump_version, compute_next_version, parse_semver

ROOT = Path(__file__).resolve().parent.parent


def test_version_files_match_runtime():
    version_file = (ROOT / "VERSION").read_text(encoding="utf-8").strip()
    pyproject_text = (ROOT / "pyproject.toml").read_text(encoding="utf-8")
    assert gameland.__version__ == version_file
    assert f'version = "{version_file}"' in pyproject_text


def test_play_game_and_bump_version_cli():
    ver_proc = subprocess.run(
        [sys.executable, str(ROOT / "play_game"), "--version"],
        capture_output=True,
        text=True,
        check=True,
    )
    assert ver_proc.stdout.strip() == f"Gameland {gameland.__version__}"

    dry_proc = subprocess.run(
        [sys.executable, str(ROOT / "bump_version"), "patch", "--dry-run"],
        capture_output=True,
        text=True,
        check=True,
    )
    assert "[dry-run] Gameland version: 0.2.0 -> 0.2.1" in dry_proc.stdout


def test_semver_computation_and_bump_in_temp_dir(tmp_path):
    assert parse_semver("0.2.0") == (0, 2, 0)
    assert compute_next_version("0.2.0", "patch") == "0.2.1"
    assert compute_next_version("0.2.0", "minor") == "0.3.0"
    assert compute_next_version("0.2.0", "major") == "1.0.0"
    assert compute_next_version("0.2.0", "1.2.3") == "1.2.3"

    with pytest.raises(ValueError):
        parse_semver("v0.2.0")

    (tmp_path / "VERSION").write_text("0.2.0\n", encoding="utf-8")
    (tmp_path / "pyproject.toml").write_text('[project]\nname = "gameland"\nversion = "0.2.0"\n', encoding="utf-8")
    (tmp_path / "README.md").write_text("# Gameland\n\n**Gameland** (`v0.2.0`)\n", encoding="utf-8")
    (tmp_path / "CHANGELOG.md").write_text("# Changelog\n\n## [0.2.0] - 2026-12-09\n\n- Init\n", encoding="utf-8")

    old_v, new_v = bump_version("minor", root=tmp_path, note="Added Craps")
    assert (old_v, new_v) == ("0.2.0", "0.3.0")
    assert (tmp_path / "VERSION").read_text(encoding="utf-8").strip() == "0.3.0"
    assert 'version = "0.3.0"' in (tmp_path / "pyproject.toml").read_text(encoding="utf-8")
    assert "(`v0.3.0`)" in (tmp_path / "README.md").read_text(encoding="utf-8")
    changelog = (tmp_path / "CHANGELOG.md").read_text(encoding="utf-8")
    assert "## [0.3.0]" in changelog
    assert "Added Craps" in changelog
