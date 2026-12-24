"""Known-safe token shapes and opt-in path exclusions for the secret scanner.

Only values that are public by construction are skipped unconditionally:
Subresource Integrity (SRI) hashes such as npm lockfile ``"integrity"``
values are content digests, not credentials. Lockfiles themselves are still
scanned (a ``resolved`` URL can embed a registry token). Everything else must
be opted into per repository with ``[security] secret_scan_exclude`` globs.
"""

from __future__ import annotations

import re
from collections.abc import Iterable, Sequence
from fnmatch import fnmatchcase
from pathlib import Path, PurePosixPath
from typing import TypeVar

__all__ = [
    "SRI_TOKEN_PATTERN",
    "filter_excluded_paths",
    "is_excluded_path",
    "is_sri_hash",
    "load_secret_scan_excludes",
]

# sha256 → 44, sha384 → 64, sha512 → 88 base64 characters (with padding).
_SRI_LENGTHS = {"256": 44, "384": 64, "512": 88}
SRI_TOKEN_PATTERN = re.compile(r"^sha(256|384|512)-([A-Za-z0-9+/]+={0,2})$")

T = TypeVar("T")


def is_sri_hash(token: str) -> bool:
    """True for a well-formed ``sha<256|384|512>-<base64 digest>`` SRI value."""
    match = SRI_TOKEN_PATTERN.match(token)
    return bool(match) and len(match.group(2)) == _SRI_LENGTHS[match.group(1)]


def is_excluded_path(file_path: str, globs: Sequence[str]) -> bool:
    """Match a repo-relative path against exclusion globs (``**`` spans directories)."""
    if not file_path or not globs:
        return False
    posix = PurePosixPath(file_path.replace("\\", "/")).as_posix().lstrip("./")
    for pattern in globs:
        clean = pattern.strip().lstrip("./")
        if not clean:
            continue
        if fnmatchcase(posix, clean) or (clean.startswith("**/") and fnmatchcase(posix, clean[3:])):
            return True
    return False


def filter_excluded_paths(violations: Iterable[T], globs: Sequence[str]) -> list[T]:
    """Drop violations whose ``file_path`` matches an exclusion glob."""
    return [v for v in violations if not is_excluded_path(str(getattr(v, "file_path", "")), globs)]


def load_secret_scan_excludes(root_dir: Path) -> list[str]:
    """Read ``[security] secret_scan_exclude`` from the repository's specops.toml (empty when absent)."""
    try:
        from ...config.loader import find_config_file, load_config

        if find_config_file(root_dir) is None:
            return []
        return list(load_config(root_dir=root_dir).security.secret_scan_exclude)
    except Exception:  # pragma: no cover - a broken config must never disable scanning
        return []
