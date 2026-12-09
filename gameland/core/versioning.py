"""Semantic versioning utilities for Gameland."""

from __future__ import annotations

import argparse
import re
import subprocess
import sys
from datetime import date
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parents[2]
SEMVER_RE = re.compile(r"^(0|[1-9]\d*)\.(0|[1-9]\d*)\.(0|[1-9]\d*)$")


def parse_semver(version: str) -> tuple[int, int, int]:
    """Parse a STRICT X.Y.Z semantic version string."""
    match = SEMVER_RE.fullmatch(version.strip())
    if not match:
        raise ValueError(f"Invalid semantic version: {version!r} (expected MAJOR.MINOR.PATCH)")
    return int(match.group(1)), int(match.group(2)), int(match.group(3))


def compute_next_version(current: str, target: str) -> str:
    """Compute the next version given 'major', 'minor', 'patch', or explicit X.Y.Z."""
    major, minor, patch = parse_semver(current)
    if target == "major":
        return f"{major + 1}.0.0"
    if target == "minor":
        return f"{major}.{minor + 1}.0"
    if target == "patch":
        return f"{major}.{minor}.{patch + 1}"
    parse_semver(target)
    return target


def update_pyproject_version(pyproject_path: Path, new_version: str) -> None:
    """Update the [project].version line in pyproject.toml."""
    content = pyproject_path.read_text(encoding="utf-8")
    updated, count = re.subn(
        r'^(version\s*=\s*")[^"]+(")',
        rf"\g<1>{new_version}\g<2>",
        content,
        count=1,
        flags=re.MULTILINE,
    )
    if count != 1:
        raise RuntimeError(f"Could not update version field in {pyproject_path}")
    pyproject_path.write_text(updated, encoding="utf-8")


def update_readme_version(readme_path: Path, old_version: str, new_version: str) -> None:
    """Update inline version badge/text in README.md if present."""
    if not readme_path.exists():
        return
    content = readme_path.read_text(encoding="utf-8")
    updated = content.replace(f"(`v{old_version}`)", f"(`v{new_version}`)")
    if updated != content:
        readme_path.write_text(updated, encoding="utf-8")


def update_changelog(changelog_path: Path, new_version: str, note: str, release_date: str) -> None:
    """Prepend a new release entry to CHANGELOG.md."""
    entry = f"## [{new_version}] - {release_date}\n\n- {note}\n\n"
    if not changelog_path.exists():
        changelog_path.write_text(f"# Changelog\n\n{entry}", encoding="utf-8")
        return
    text = changelog_path.read_text(encoding="utf-8")
    marker = "\n## ["
    idx = text.find(marker)
    if idx != -1:
        updated = text[: idx + 1] + entry + text[idx + 1 :]
    else:
        updated = text.rstrip() + "\n\n" + entry
    changelog_path.write_text(updated, encoding="utf-8")


def bump_version(
    target: str,
    root: Path = ROOT_DIR,
    note: str = "Release update.",
    dry_run: bool = False,
    commit: bool = False,
    tag: bool = False,
) -> tuple[str, str]:
    """Bump VERSION, pyproject.toml, README.md, and CHANGELOG.md (and optionally git commit/tag)."""
    version_file = root / "VERSION"
    pyproject_file = root / "pyproject.toml"
    readme_file = root / "README.md"
    changelog_file = root / "CHANGELOG.md"

    current = version_file.read_text(encoding="utf-8").strip()
    new_version = compute_next_version(current, target)
    if new_version == current:
        raise ValueError(f"Version is already {current}")

    if dry_run:
        return current, new_version

    version_file.write_text(f"{new_version}\n", encoding="utf-8")
    update_pyproject_version(pyproject_file, new_version)
    update_readme_version(readme_file, current, new_version)
    update_changelog(changelog_file, new_version, note, date.today().isoformat())

    if commit or tag:
        files = ["VERSION", "pyproject.toml", "CHANGELOG.md"]
        if readme_file.exists():
            files.append("README.md")
        subprocess.run(["git", "add", *files], cwd=root, check=True)
        subprocess.run(
            ["git", "commit", "-m", f"chore(release): bump version to v{new_version}"],
            cwd=root,
            check=True,
        )
    if tag:
        subprocess.run(
            ["git", "tag", "-a", f"v{new_version}", "-m", f"Gameland v{new_version}"],
            cwd=root,
            check=True,
        )

    return current, new_version


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="bump_version",
        description="Bump Gameland semantic version across VERSION, pyproject.toml, and CHANGELOG.md.",
    )
    parser.add_argument(
        "target",
        help="Bump kind ('major', 'minor', 'patch') or explicit semver (e.g. '0.3.0').",
    )
    parser.add_argument(
        "-m",
        "--message",
        default="Release update.",
        help="Summary note added to CHANGELOG.md.",
    )
    parser.add_argument(
        "--commit",
        action="store_true",
        help="Stage and commit the version files.",
    )
    parser.add_argument(
        "--tag",
        action="store_true",
        help="Commit version files and create annotated git tag vX.Y.Z.",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Print the version transition without modifying files.",
    )
    args = parser.parse_args(argv)

    try:
        current, new_version = bump_version(
            target=args.target,
            note=args.message,
            dry_run=args.dry_run,
            commit=args.commit,
            tag=args.tag,
        )
    except (ValueError, RuntimeError, subprocess.CalledProcessError) as exc:
        sys.stderr.write(f"Error: {exc}\n")
        return 1

    prefix = "[dry-run] " if args.dry_run else ""
    print(f"{prefix}Gameland version: {current} -> {new_version}")
    if args.tag and not args.dry_run:
        print(f"Created tag v{new_version}. Push with: git push origin main --follow-tags")
    return 0
