"""Path containment and job identifier validation for the trRosettaRNA2 MCP."""

from __future__ import annotations

import os
import re
from pathlib import Path
from typing import Iterable

# Default containment root: the MCP installation directory this file lives in
# (<mcp_root>/scripts/lib/path_utils.py -> <mcp_root>). Portable across hosts;
# override with TRRNA2_ALLOWED_ROOTS (os.pathsep-separated) to widen it, e.g.
# to reach a shared RNAcentral database on another filesystem.
DEFAULT_ALLOWED_ROOT = Path(__file__).resolve().parents[2]
JOB_ID_PATTERN = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_-]{0,127}$")
SHELL_SAFE_PATH_PATTERN = re.compile(r"^[A-Za-z0-9._/@+-]+$")


def allowed_roots(roots: Iterable[str | Path] | None = None) -> list[Path]:
    if roots is None:
        raw = os.environ.get("TRRNA2_ALLOWED_ROOTS")
        roots = raw.split(os.pathsep) if raw else [DEFAULT_ALLOWED_ROOT]
    resolved = [Path(root).expanduser().resolve() for root in roots]
    if not resolved:
        raise ValueError("At least one allowed root is required")
    return resolved


def validate_job_id(job_id: str) -> str:
    if not isinstance(job_id, str) or not JOB_ID_PATTERN.fullmatch(job_id):
        raise ValueError(f"Invalid job id: {job_id!r}")
    return job_id


def validate_shell_safe_path(path: str | Path) -> Path:
    """Reject paths that cannot be interpolated into an upstream shell command."""
    candidate = Path(path)
    text = str(candidate)
    if not candidate.is_absolute() or not SHELL_SAFE_PATH_PATTERN.fullmatch(text):
        raise ValueError(f"Path is not shell-safe: {candidate}")
    return candidate


def resolve_allowed_path(
    path,
    *,
    roots=None,
    must_exist: bool = True,
) -> Path:
    """Resolve a path and require its real location to be inside an allowed root."""
    candidate = Path(path).expanduser()
    if must_exist and not candidate.exists():
        raise FileNotFoundError(f"Path not found: {candidate}")
    resolved = candidate.resolve(strict=must_exist)
    if not any(resolved == root or resolved.is_relative_to(root) for root in allowed_roots(roots)):
        raise ValueError(f"Path is outside allowed roots: {candidate}")
    return resolved


def _reject_symlink_descendants(root: Path) -> None:
    """Reject child symlinks that could redirect fixed output names outside root."""
    for directory, dirnames, filenames in os.walk(root, followlinks=False):
        parent = Path(directory)
        for name in dirnames + filenames:
            child = parent / name
            if child.is_symlink():
                raise ValueError(f"Symlink is not allowed in output directory: {child}")


def resolve_allowed_directory(
    path,
    *,
    roots=None,
    create: bool = False,
) -> Path:
    """Resolve a directory, checking the symlink target before any mkdir."""
    candidate = Path(path).expanduser()
    preflight = candidate.resolve(strict=False)
    if not any(
        preflight == root or preflight.is_relative_to(root)
        for root in allowed_roots(roots)
    ):
        raise ValueError(f"Path is outside allowed roots: {candidate}")
    if create:
        candidate.mkdir(parents=True, exist_ok=True)
    resolved = resolve_allowed_path(candidate, roots=roots, must_exist=candidate.exists())
    _reject_symlink_descendants(resolved)
    return resolved
