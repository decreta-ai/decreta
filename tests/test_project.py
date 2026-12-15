from pathlib import Path

import pytest

from decreta.project import InvalidProjectNameError, decreta_home, project_from_config


@pytest.mark.parametrize(
    "bad_name",
    ["", "../x", "..", "a..b", "/etc", "C:\\x", ".hidden", "-flag", "has space", "a/b", "a" * 101],
)
def test_a_project_name_that_could_lead_outside_decretas_folders_is_refused(
    alice: Path, bad_name: str
) -> None:
    with pytest.raises(InvalidProjectNameError, match="is not allowed"):
        project_from_config(alice, {"project": bad_name, "cloud": "https://cloud.example"})


@pytest.mark.parametrize("good_name", ["shop", "Shop.v2", "my_team-app", "a" * 100])
def test_a_plain_project_name_keeps_its_folders_inside_decretas_home(
    alice: Path, good_name: str
) -> None:
    project = project_from_config(alice, {"project": good_name, "cloud": "https://cloud.example"})

    home = decreta_home().resolve()
    assert project.decisions_folder == home / "cloud" / good_name
    assert project.private_folder == home / "private" / good_name
