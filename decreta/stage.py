"""Where an entry is in its life, worked out from where its code is.

An entry made on a branch is only as settled as the code it came from: local until the
branch is pushed, proposed until it is merged, current once it is on main. An entry whose
branch is deleted unmerged is abandoned. Entries made with no branch are current at once.
"""

from dataclasses import dataclass
from datetime import datetime
from typing import Literal

# `in_progress` is a teammate's decision on a branch they have not pushed yet, which only
# Decreta Cloud can share; on their own machine the same decision is `local`.
Stage = Literal["local", "in_progress", "proposed", "current", "abandoned"]


@dataclass(frozen=True)
class CodeState:
    is_branch_pushed: bool = False
    is_merged_into_main: bool = False
    is_branch_deleted: bool = False


def stage_on_main(
    decided_at: datetime, has_unpushed_commits: bool, last_pushed: datetime | None
) -> Stage:
    """A decision can come before its code, so one made on main is current unless code made
    since is still only on this machine: commits not yet pushed, and no push of main since
    the decision. Once pushed it stays current, whatever is committed later."""
    has_reached_main_since = last_pushed is not None and last_pushed >= decided_at
    return "local" if has_unpushed_commits and not has_reached_main_since else "current"


def stage_of(branch: str | None, code: CodeState) -> Stage:
    if branch is None or code.is_merged_into_main:
        return "current"
    if code.is_branch_deleted:
        return "abandoned"
    if code.is_branch_pushed:
        return "proposed"
    return "local"
