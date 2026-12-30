import subprocess
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

SCRIPT = Path(__file__).with_name("next_version.py")


@pytest.fixture
def repo(tmp_path):
    def git(*args):
        identity = ["-c", "user.name=test", "-c", "user.email=test@example.com"]
        subprocess.run(["git", *identity, *args], cwd=tmp_path, check=True, capture_output=True)

    def commit(message):
        git("commit", "--allow-empty", "-m", message)

    def version():
        result = subprocess.run(
            [sys.executable, SCRIPT], cwd=tmp_path, check=True, capture_output=True, text=True
        )
        return result.stdout.strip()

    git("init")
    commit("feat: first commit")
    return SimpleNamespace(git=git, commit=commit, version=version)


def test_first_release(repo):
    assert repo.version() == "0.1.0"


@pytest.mark.parametrize(
    "messages, expected",
    [
        (["fix: typo"], "1.2.4"),
        (["Bump python from abc to def"], "1.2.4"),
        (["feature flags cleanup"], "1.2.4"),
        (["feat: add endpoint"], "1.3.0"),
        (["feat(api): add endpoint", "fix: typo"], "1.3.0"),
        (["feat!: drop endpoint", "feat: add endpoint"], "2.0.0"),
        (["fix(api)!: rename field"], "2.0.0"),
        (["fix: rename field\n\nBREAKING CHANGE: clients must update"], "2.0.0"),
        (["fix: typo\n\nfeat: only mentioned in the body"], "1.2.4"),
    ],
)
def test_bump(repo, messages, expected):
    repo.git("tag", "v1.2.3")
    for message in messages:
        repo.commit(message)
    assert repo.version() == expected


def test_rerun_keeps_version(repo):
    repo.git("tag", "v1.2.3")
    assert repo.version() == "1.2.3"


def test_highest_version_wins_and_other_tags_are_ignored(repo):
    for tag in ("v0.9.0", "v0.10.0", "v9", "nightly"):
        repo.git("tag", tag)
    repo.commit("fix: typo")
    assert repo.version() == "0.10.1"
