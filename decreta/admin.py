"""Running an organisation on Decreta Cloud from the command line, for its admins and their
agents.

Reading takes the device's own token. A change takes an hour's permission, which an admin gives
in the browser, since the token alone can be an agent's. The permission is kept apart from the
token, and nothing but these commands uses it.
"""

import argparse
import urllib.parse
from collections.abc import Callable
from typing import Any

from decreta import cloud

PERMITS_FILE = "admin-permits.json"
ROLES = ("admin", "editor", "viewer")
WHO_MAY_UNLOCK = ("author_or_admin", "any_member", "chosen_members")
WHO_MAY_CHANGE_VISIBILITY = ("author_or_admin", "any_member")
YES_OR_NO = {"yes": True, "no": False}
MEMBERS, TEAMS = "/v1/organisation/members", "/v1/organisation/teams"

Run = Callable[[str, argparse.Namespace], None]


def add_commands(subcommands: Any, run_with_server: Callable[[Run], Any]) -> None:
    def command(group: Any, name: str, run: Run, help: str) -> argparse.ArgumentParser:
        added: argparse.ArgumentParser = group.add_parser(name, help=help, description=help)
        # Without a default, as a command inside another would put its own over one given before.
        added.add_argument(
            "--server",
            default=argparse.SUPPRESS,
            help="the Decreta Cloud server (default: this project's)",
        )
        added.set_defaults(run=run_with_server(run))
        return added

    members = command(subcommands, "members", show_members, "who is in your organisation")
    in_members = members.add_subparsers()
    add = command(in_members, "add", add_member, "add someone by email; each is a paid seat")
    add.add_argument("email")
    add.add_argument("--role", choices=ROLES, default="editor")
    add.add_argument("--team", action="append", default=[], help="a team they are in; repeatable")
    change = command(in_members, "change", change_member, "change someone's role or teams")
    change.add_argument("email")
    change.add_argument("--role", choices=ROLES)
    teams_of_member = change.add_mutually_exclusive_group()
    teams_of_member.add_argument(
        "--team", action="append", help="in this team, in place of the ones now; repeatable"
    )
    teams_of_member.add_argument("--no-teams", action="store_true", help="in no team")
    change.add_argument("--can-unlock", choices=YES_OR_NO, help="may unlock locked decisions")
    remove = command(in_members, "remove", remove_member, "remove someone, and their paid seat")
    remove.add_argument("email")
    sign_out = command(in_members, "sign-out", sign_member_out, "sign someone out everywhere")
    sign_out.add_argument("email")

    teams = command(subcommands, "teams", show_teams, "the teams in your organisation")
    in_teams = teams.add_subparsers()
    command(in_teams, "add", add_team, "create a team").add_argument("name")
    rename = command(in_teams, "rename", rename_team, "rename a team")
    rename.add_argument("name")
    rename.add_argument("new_name")
    command(in_teams, "remove", remove_team, "delete a team").add_argument("name")

    organisation = command(
        subcommands, "organisation", show_organisation, "your organisation and its rules"
    )
    in_organisation = organisation.add_subparsers()
    command(in_organisation, "rename", rename_organisation, "rename it").add_argument("name")
    rules = command(in_organisation, "rules", change_rules, "change who may do what")
    rules.add_argument("--unlock-decrees-by", choices=WHO_MAY_UNLOCK)
    rules.add_argument("--agents-may-unlock", choices=YES_OR_NO)
    rules.add_argument("--change-visibility-by", choices=WHO_MAY_CHANGE_VISIBILITY)

    billing = command(subcommands, "billing", show_billing, "your Decreta Cloud plan")
    subscribe = command(
        billing.add_subparsers(), "subscribe", start_subscription, "open the page to pay on"
    )
    subscribe.add_argument("period", choices=("yearly", "monthly"))


def show_members(server: str, options: argparse.Namespace) -> None:
    for member in cloud.request(server, "GET", MEMBERS)["members"]:
        print(line_about(member))


def line_about(member: dict[str, Any]) -> str:
    teams = f", in {', '.join(member['teams'])}" if member["teams"] else ""
    unlocks = ", may unlock" if member["can_unlock"] else ""
    return f"{member['email']}: {member['access']}{teams}{unlocks}"


def add_member(server: str, options: argparse.Namespace) -> None:
    body = {"email": options.email, "access": options.role, "teams": options.team}
    added = change(server, "POST", MEMBERS, body)
    print(f"Added {line_about(added)}")
    print_warning(added)


def change_member(server: str, options: argparse.Namespace) -> None:
    teams = [] if options.no_teams else options.team
    asked = {
        "access": options.role,
        "teams": teams,
        "can_unlock": YES_OR_NO.get(options.can_unlock),
    }
    body = {name: value for name, value in asked.items() if value is not None}
    if not body:
        raise ValueError("Say what to change: --role, --team, --no-teams or --can-unlock")
    changed = change(server, "PATCH", address_of(server, options.email), body)
    print(f"Now {line_about(changed)}")
    print_warning(changed)


def remove_member(server: str, options: argparse.Namespace) -> None:
    removed = change(server, "DELETE", address_of(server, options.email))
    print(f"Removed {options.email}")
    print_warning(removed)


def sign_member_out(server: str, options: argparse.Namespace) -> None:
    change(server, "DELETE", f"{address_of(server, options.email)}/tokens")
    print(f"Signed {options.email} out everywhere")


def address_of(server: str, email: str) -> str:
    for member in cloud.request(server, "GET", MEMBERS)["members"]:
        if member["email"] == email.lower():
            return f"{MEMBERS}/{member['id']}"
    raise ValueError(f"Nobody in your organisation has the email {email}")


def print_warning(answer: dict[str, Any]) -> None:
    if answer.get("warning"):
        print(answer["warning"])


def show_teams(server: str, options: argparse.Namespace) -> None:
    for team in cloud.request(server, "GET", MEMBERS)["teams"]:
        print(team)


def add_team(server: str, options: argparse.Namespace) -> None:
    change(server, "POST", TEAMS, {"name": options.name})
    print(f"Added the team {options.name}")


def rename_team(server: str, options: argparse.Namespace) -> None:
    team = urllib.parse.quote(options.name, safe="")
    change(server, "PUT", f"{TEAMS}/{team}/name", {"name": options.new_name})
    print(f"Renamed {options.name} to {options.new_name}")


def remove_team(server: str, options: argparse.Namespace) -> None:
    change(server, "DELETE", f"{TEAMS}/{urllib.parse.quote(options.name, safe='')}")
    print(f"Deleted the team {options.name}")


def show_organisation(server: str, options: argparse.Namespace) -> None:
    print_organisation(cloud.request(server, "GET", "/v1/organisation"))


def print_organisation(organisation: dict[str, Any]) -> None:
    print(f"{organisation['name']}: {organisation['seats_used']} members")
    print_rules(organisation["rules"])


def print_rules(rules: dict[str, Any]) -> None:
    for name, value in rules.items():
        said = {True: "yes", False: "no"}.get(value, value)
        print(f"  {name.replace('_', '-')}: {said}")


def rename_organisation(server: str, options: argparse.Namespace) -> None:
    print_organisation(change(server, "PUT", "/v1/organisation/name", {"name": options.name}))


def change_rules(server: str, options: argparse.Namespace) -> None:
    asked = {
        "unlock_decrees_by": options.unlock_decrees_by,
        "agents_may_unlock": YES_OR_NO.get(options.agents_may_unlock),
        "change_visibility_by": options.change_visibility_by,
    }
    new = {name: value for name, value in asked.items() if value is not None}
    if not new:
        raise ValueError(
            "Say what to change: --unlock-decrees-by, --agents-may-unlock or --change-visibility-by"
        )
    now = cloud.request(server, "GET", "/v1/organisation")["rules"]
    print_rules(change(server, "PUT", "/v1/organisation/rules", {**now, **new}))


def show_billing(server: str, options: argparse.Namespace) -> None:
    status = cloud.request(server, "GET", "/v1/billing")
    print(f"{status['organisation']}: {status['plan']} plan, {status['seats']} seats")
    print(f"An admin changes the plan, cards and invoices at {status['billing_url']}")


def start_subscription(server: str, options: argparse.Namespace) -> None:
    from decreta import browser_login

    page = change(server, "POST", "/v1/billing/checkout", {"period": options.period})
    browser_login.open_in_browser(page["url"], "Pay")


def change(server: str, method: str, path: str, body: dict[str, Any] | None = None) -> Any:
    """Asks an admin in the browser first, unless they did within the hour."""
    permit = cloud.token_for(server, PERMITS_FILE)
    if permit:
        try:
            return cloud.request_with_token(server, permit, method, path, body)
        except cloud.CloudSignedOutError:
            pass
    return cloud.request_with_token(server, new_permit(server), method, path, body)


def new_permit(server: str) -> str:
    # Imported here, as every hook starts through this file and needs none of it.
    from decreta import browser_login

    me = cloud.request(server, "GET", "/v1/me")
    if not me["is_admin"]:
        raise cloud.CloudError(f"Only an admin of {me['organisation']} can do this")
    given = browser_login.answer_from_browser(server, "Press Allow", admin="1")
    # The browser can be signed in to another of the person's organisations.
    if given.get("organisation") != me["organisation"]:
        raise cloud.CloudError(
            f"This device is connected to {me['organisation']}, but the browser is in "
            f"{given.get('organisation')}. Switch organisation there, and run it again"
        )
    cloud.save_token(server, given["token"], PERMITS_FILE)
    return str(given["token"])
