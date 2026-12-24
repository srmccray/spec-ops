"""branch_commit_messages reads a branch's full commit messages from a real git repository."""

from __future__ import annotations

import subprocess
from pathlib import Path

from spec_ops.worker.commits import branch_commit_messages


def _git(repo: Path, *args: str) -> None:
    subprocess.run(["git", *args], cwd=repo, check=True, capture_output=True)


def _commit(repo: Path, name: str, message: str) -> None:
    (repo / name).write_text(name)
    _git(repo, "add", name)
    _git(repo, "commit", "-q", "-m", message)


def _repo(tmp_path: Path) -> Path:
    repo = tmp_path / "repo"
    repo.mkdir()
    _git(repo, "init", "-q", "-b", "main")
    _git(repo, "config", "user.name", "Test")
    _git(repo, "config", "user.email", "test@example.invalid")
    _git(repo, "config", "commit.gpgsign", "false")
    _commit(repo, "base.txt", "chore: base")
    _git(repo, "checkout", "-q", "-b", "feat/TASK-0001")
    return repo


def test_returns_branch_messages_oldest_first_with_bodies_and_trailers(tmp_path: Path) -> None:
    repo = _repo(tmp_path)
    _commit(repo, "a.txt", "feat(task-0001): first\n\nBody line.\n\nSpecOps-Task: TASK-0001")
    _commit(repo, "b.txt", "fix(task-0001): second")

    messages = branch_commit_messages(repo, "feat/TASK-0001")

    assert messages == [
        "feat(task-0001): first\n\nBody line.\n\nSpecOps-Task: TASK-0001",
        "fix(task-0001): second",
    ]


def test_excludes_commits_already_on_base(tmp_path: Path) -> None:
    repo = _repo(tmp_path)
    _commit(repo, "a.txt", "feat(task-0001): only branch commit")

    assert branch_commit_messages(repo, "feat/TASK-0001") == ["feat(task-0001): only branch commit"]
    assert branch_commit_messages(repo, "main") == []


def test_honours_an_explicit_base(tmp_path: Path) -> None:
    repo = _repo(tmp_path)
    _commit(repo, "a.txt", "feat(task-0001): one")
    _git(repo, "branch", "mid")
    _commit(repo, "b.txt", "feat(task-0001): two")

    assert branch_commit_messages(repo, "feat/TASK-0001", base="mid") == ["feat(task-0001): two"]


def test_unknown_branch_or_non_repository_yields_empty(tmp_path: Path) -> None:
    repo = _repo(tmp_path)
    assert branch_commit_messages(repo, "does-not-exist") == []
    plain = tmp_path / "plain"
    plain.mkdir()
    assert branch_commit_messages(plain, "main") == []
