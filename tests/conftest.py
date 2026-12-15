import json
import subprocess
from pathlib import Path

import pytest

from decreta.project import Project, find_project
from tests.helpers import FakeModel


def git(folder: Path, *arguments: str, check: bool = True) -> str:
    result = subprocess.run(
        ["git", "-C", str(folder), *arguments], capture_output=True, text=True, check=check
    )
    return result.stdout.strip()


def new_clone(remote: Path, folder: Path, email: str) -> Path:
    subprocess.run(["git", "clone", "-q", str(remote), str(folder)], check=True)
    git(folder, "config", "user.email", email)
    git(folder, "config", "user.name", email.split("@")[0])
    return folder


def commit_a_change(folder: Path, file_name: str) -> None:
    (folder / file_name).write_text(file_name, encoding="utf-8")
    git(folder, "add", "-A")
    git(folder, "commit", "-qm", f"Change {file_name}")


@pytest.fixture(autouse=True)
def private_home(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    home = tmp_path / "decreta-home"
    monkeypatch.setenv("DECRETA_HOME", str(home))
    monkeypatch.delenv("DECRETA_USER", raising=False)
    # Tests run inside Claude Code sessions too; each test says whether it has a session.
    monkeypatch.delenv("CLAUDE_CODE_SESSION_ID", raising=False)
    return home


@pytest.fixture(autouse=True)
def without_the_model(monkeypatch: pytest.MonkeyPatch) -> None:
    """Tests never load or download the real model; those about meaning ask for
    `fake_model`, and one test uses the real model only when it is already cached."""
    monkeypatch.setattr("decreta.similarity.model", lambda: None)


@pytest.fixture
def fake_model(monkeypatch: pytest.MonkeyPatch) -> FakeModel:
    model = FakeModel()
    monkeypatch.setattr("decreta.similarity.model", lambda: model)
    return model


@pytest.fixture
def remote(tmp_path: Path) -> Path:
    """A bare 'GitHub' with one commit on main and an Decreta config."""
    seed = tmp_path / "seed"
    seed.mkdir()
    git(seed, "init", "-q", "-b", "main")
    git(seed, "config", "user.email", "seed@example.com")
    git(seed, "config", "user.name", "seed")
    (seed / ".decreta").mkdir()
    config = {"project": "shop", "decisions": "../decisions"}
    (seed / ".decreta" / "config.json").write_text(json.dumps(config), encoding="utf-8")
    commit_a_change(seed, "README.md")
    bare = tmp_path / "remote.git"
    subprocess.run(["git", "clone", "-q", "--bare", str(seed), str(bare)], check=True)
    return bare


@pytest.fixture
def alice(remote: Path, tmp_path: Path) -> Path:
    return new_clone(remote, tmp_path / "alice", "alice@example.com")


@pytest.fixture
def bob(remote: Path, tmp_path: Path) -> Path:
    return new_clone(remote, tmp_path / "bob", "bob@example.com")


@pytest.fixture
def project(alice: Path) -> Project:
    return find_project(alice)
