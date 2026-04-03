import json
import sys

import click

from ddbc import auth, client, transform


@click.group()
def cli():
    """D&D Beyond CLI — access character data as JSON.

    All data commands output JSON to stdout. Status and error messages go to
    stderr so output can be piped safely (e.g. ddbc character 123 | jq .name).

    \b
    Typical workflow:
      1. ddbc login              # one-time browser login
      2. ddbc campaigns          # list campaigns → get campaign ID
      3. ddbc campaign <id>      # list characters → get character ID
      4. ddbc character <id>     # fetch full character data
    """
    pass


@cli.command()
def login():
    """Open a browser to log in to D&D Beyond.

    Launches Chromium, navigates to dndbeyond.com, and waits for you to
    complete login. The session cookie is saved to ~/.config/ddbc/session.json.
    Must be run interactively (requires a display).
    """
    auth.login()


@cli.command()
def logout():
    """Clear saved D&D Beyond session."""
    auth.logout()


@cli.command()
def status():
    """Check authentication status. Outputs {"authenticated": true/false}."""
    session = auth.get_session()
    if session:
        print(json.dumps({"authenticated": True}))
    else:
        print(json.dumps({"authenticated": False}))


@cli.command()
@click.argument("character_id", type=int)
@click.option("--raw", is_flag=True, help="Output raw D&D Beyond JSON instead of distilled version.")
def character(character_id: int, raw: bool):
    """Fetch a character by ID and output as JSON.

    \b
    The CHARACTER_ID is the numeric ID from D&D Beyond URLs
    (e.g. dndbeyond.com/characters/119556358 → 119556358).
    Use "ddbc campaign <id>" to discover character IDs.

    \b
    Default output is a distilled JSON object with computed stats:
      name, race, classes, level, hit_points, armor_class, speed,
      ability_scores (with modifiers), saving_throws, skills,
      proficiencies, features, inventory, spells.

    Use --raw for the full unprocessed D&D Beyond API response.
    """
    session = auth.get_session()
    if not session:
        print("Not authenticated. Run `ddbc login` first.", file=sys.stderr)
        sys.exit(1)

    ddb = client.DDBClient(session["cobalt_session"])

    try:
        data = ddb.get_character(character_id)
    except RuntimeError as e:
        print(str(e), file=sys.stderr)
        sys.exit(1)

    if raw:
        print(json.dumps(data, indent=2))
    else:
        distilled = transform.distill_character(data)
        print(json.dumps(distilled, indent=2))


def _require_session():
    session = auth.get_session()
    if not session:
        print("Not authenticated. Run `ddbc login` first.", file=sys.stderr)
        sys.exit(1)
    return session


@cli.command()
def campaigns():
    """List your active campaigns as a JSON array.

    \b
    Each entry contains: id, name, dm, players (count).
    Use a campaign's "id" with "ddbc campaign <id>" to list its characters.
    """
    session = _require_session()
    ddb = client.DDBClient(session["cobalt_session"])
    try:
        data = ddb.list_campaigns()
    except RuntimeError as e:
        print(str(e), file=sys.stderr)
        sys.exit(1)
    print(json.dumps(data, indent=2))


@cli.command()
@click.argument("campaign_id", type=int)
def campaign(campaign_id: int):
    """List characters in a campaign as a JSON array.

    \b
    Each entry contains: id, name, info (level/race/class summary), player.
    Use a character's "id" with "ddbc character <id>" to fetch full details.
    """
    session = _require_session()
    ddb = client.DDBClient(session["cobalt_session"])
    try:
        data = ddb.list_campaign_characters(campaign_id)
    except RuntimeError as e:
        print(str(e), file=sys.stderr)
        sys.exit(1)
    print(json.dumps(data, indent=2))
