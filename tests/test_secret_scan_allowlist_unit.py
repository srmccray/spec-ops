"""SRI-hash skipping and opt-in secret_scan_exclude path globs (secret scanner false positives)."""

from __future__ import annotations

import base64
import hashlib
import json
import subprocess
from pathlib import Path

import pytest

from spec_ops.config.loader import load_config
from spec_ops.security.secrets.allowlist import is_excluded_path, is_sri_hash
from spec_ops.security.secrets.scanner import scan_line, scan_worktree

# Built at runtime so this file never contains a literal credential.
FAKE_AWS_SECRET = "".join(["wJalrXUtnFEMI", "/K7MDENG/bPxRfiCY", "EXAMPLEKEYzq9"])
CFN_LOGICAL_ID = "GitHubActionsDeployRoleDefaultPolicy3AC475A7"  # spec-ops: ignore-secret


def sri(algo: str, payload: bytes) -> str:
    return f"{algo}-" + base64.b64encode(hashlib.new(algo, payload).digest()).decode()


@pytest.mark.parametrize("algo", ["sha256", "sha384", "sha512"])
def test_real_sri_values_are_recognized_and_not_flagged(algo: str) -> None:
    token = sri(algo, b"left-pad@1.3.0")
    assert is_sri_hash(token)
    line = f'      "integrity": "{token}",'
    assert scan_line(line, line_number=1, file_path="package-lock.json") == []


@pytest.mark.parametrize(
    "token",
    [
        "sha512-tooShort==",
        "sha1-" + base64.b64encode(hashlib.sha1(b"x").digest()).decode(),
        "md5-" + base64.b64encode(hashlib.md5(b"x").digest()).decode(),
        sri("sha512", b"x") + "A",
        "xsha512-" + sri("sha512", b"x")[7:],
    ],
)
def test_malformed_or_other_digests_are_not_sri(token: str) -> None:
    assert not is_sri_hash(token)


def test_lockfiles_are_still_scanned_for_real_credentials() -> None:
    line = f'  "token": "{FAKE_AWS_SECRET}",'
    assert scan_line(line, line_number=3, file_path="package-lock.json"), "lockfiles must not be blanket-excluded"


@pytest.mark.parametrize(
    ("path", "globs", "expected"),
    [
        ("tests/fixtures/consumers/A.template.json", ["tests/fixtures/consumers/*.template.json"], True),
        ("tests/fixtures/consumers/A.template.json", ["tests/fixtures/**"], True),
        ("tests/fixtures/consumers/A.json", ["tests/fixtures/consumers/*.template.json"], False),
        ("src/fixtures/consumers/A.template.json", ["tests/fixtures/consumers/*.template.json"], False),
        ("a/b/c.snap", ["**/*.snap"], True),
        ("c.snap", ["**/*.snap"], True),
        ("./tests/x.json", ["tests/*.json"], True),
        ("tests/x.json", [], False),
        ("tests/x.json", ["  "], False),
        ("", ["*"], False),
    ],
)
def test_is_excluded_path(path: str, globs: list[str], expected: bool) -> None:
    assert is_excluded_path(path, globs) is expected


def test_config_loads_secret_scan_exclude(tmp_path: Path) -> None:
    (tmp_path / "specops.toml").write_text('[security]\nsecret_scan_exclude = ["fixtures/*.json", " "]\n')
    assert load_config(root_dir=tmp_path).security.secret_scan_exclude == ["fixtures/*.json"]
    (tmp_path / "specops.toml").write_text("[security]\nsecret_scanning = true\n")
    assert load_config(root_dir=tmp_path).security.secret_scan_exclude == []


def _git(repo: Path, *args: str) -> None:
    env = {"GIT_AUTHOR_NAME": "t", "GIT_AUTHOR_EMAIL": "t@example.invalid", "GIT_COMMITTER_NAME": "t",
           "GIT_COMMITTER_EMAIL": "t@example.invalid", "PATH": "/usr/bin:/bin:/usr/local/bin:/opt/homebrew/bin"}
    subprocess.run(["git", *args], cwd=repo, check=True, capture_output=True, env=env)


@pytest.fixture
def task_branch_repo(tmp_path: Path) -> Path:
    """A repo whose task branch adds a lockfile entry, a CloudFormation fixture, and a TS file."""
    repo = tmp_path / "repo"
    repo.mkdir()
    _git(repo, "init", "-q", "-b", "main")
    (repo / "specops.toml").write_text('[security]\nsecret_scan_exclude = ["tests/fixtures/consumers/*.template.json"]\n')
    _git(repo, "add", "-A")
    _git(repo, "commit", "-q", "-m", "base")
    _git(repo, "checkout", "-q", "-b", "feat/task-0001")
    lock = {"packages": {"node_modules/fast-check": {"version": "4.11.0", "integrity": sri("sha512", b"fast-check")}}}
    (repo / "package-lock.json").write_text(json.dumps(lock, indent=2) + "\n")
    fixtures = repo / "tests" / "fixtures" / "consumers"
    fixtures.mkdir(parents=True)
    (fixtures / "Stack.template.json").write_text(json.dumps({"Resources": {CFN_LOGICAL_ID: {"Ref": CFN_LOGICAL_ID}}}, indent=2))
    (repo / "unlisted.json").write_text(json.dumps({"id": CFN_LOGICAL_ID}, indent=2))
    _git(repo, "add", "-A")
    _git(repo, "commit", "-q", "-m", "feat: add dependency and fixtures")
    return repo


def test_lockfile_integrity_hashes_and_allowlisted_fixtures_do_not_block_worktree_finish(task_branch_repo: Path) -> None:
    flagged = {v.file_path for v in scan_worktree(task_branch_repo).secret_violations}
    assert "package-lock.json" not in flagged
    assert "tests/fixtures/consumers/Stack.template.json" not in flagged
    assert "unlisted.json" in flagged, "values outside the allowlist must still be evaluated"


def test_real_credential_on_the_same_branch_is_still_reported(task_branch_repo: Path) -> None:
    (task_branch_repo / "src.ts").write_text(f'export const awsSecretAccessKey = "{FAKE_AWS_SECRET}";\n')
    _git(task_branch_repo, "add", "-A")
    _git(task_branch_repo, "commit", "-q", "-m", "feat: oops")
    flagged = {v.file_path for v in scan_worktree(task_branch_repo).secret_violations}
    assert "src.ts" in flagged


def test_explicit_empty_exclusions_override_config(task_branch_repo: Path) -> None:
    flagged = {v.file_path for v in scan_worktree(task_branch_repo, exclude_globs=[]).secret_violations}
    assert "tests/fixtures/consumers/Stack.template.json" in flagged
