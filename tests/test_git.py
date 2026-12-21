"""Reading Git's own records."""

from datetime import datetime, timezone
from pathlib import Path

import pytest

from decreta import git


def test_a_push_time_git_writes_with_a_z_is_read_on_every_python(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Newer Git writes UTC as a trailing 'Z', which Python 3.10 cannot read by itself."""
    reflog = "update by push\trefs/remotes/origin/main@{2026-12-21T23:42:56Z}"
    monkeypatch.setattr(git, "run_git", lambda *arguments, **options: reflog)

    pushed_at = git.last_push_time(Path("."), "main")

    assert pushed_at == datetime(2026, 12, 21, 23, 42, 56, tzinfo=timezone.utc)
