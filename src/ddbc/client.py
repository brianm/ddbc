import re
import sys
import time

import httpx

CHARACTER_API = "https://character-service.dndbeyond.com/character/v5/character/{id}"
COBALT_TOKEN_URL = "https://auth-service.dndbeyond.com/v1/cobalt-token"
CAMPAIGNS_API = "https://www.dndbeyond.com/api/campaign/stt/active-campaigns"
CAMPAIGN_PAGE = "https://www.dndbeyond.com/campaigns/{id}"


class DDBClient:
    def __init__(self, cobalt_session: str):
        self._cobalt_session = cobalt_session
        self._bearer_token = None

    def get_character(self, character_id: int) -> dict:
        """Fetch a character by ID from the D&D Beyond character service."""
        url = CHARACTER_API.format(id=character_id)
        response = self._request(url)
        data = response.json()

        if not data.get("success"):
            msg = data.get("message", "Unknown error")
            raise RuntimeError(f"DDB API error: {msg}")

        return data["data"]

    def list_campaigns(self) -> list[dict]:
        """Fetch the user's active campaigns."""
        response = self._request(CAMPAIGNS_API)
        data = response.json()
        if data.get("status") != "success":
            raise RuntimeError("Failed to fetch campaigns")
        return [
            {
                "id": c["id"],
                "name": c["name"],
                "dm": c.get("dmUsername"),
                "players": c.get("playerCount", 0),
            }
            for c in data.get("data", [])
        ]

    def list_campaign_characters(self, campaign_id: int) -> list[dict]:
        """Fetch characters in a campaign by scraping the campaign page."""
        url = CAMPAIGN_PAGE.format(id=campaign_id)
        response = self._request(url, use_cookies=True)
        return _parse_campaign_characters(response.text)

    def _get_bearer_token(self) -> str:
        """Exchange CobaltSession cookie for a short-lived bearer token."""
        if self._bearer_token:
            return self._bearer_token

        cookies = {"CobaltSession": self._cobalt_session}
        response = httpx.post(COBALT_TOKEN_URL, cookies=cookies, timeout=30)

        if response.status_code != 200:
            raise RuntimeError(
                "Failed to obtain auth token. Run `ddbc login` to refresh your session."
            )

        self._bearer_token = response.json()["token"]
        return self._bearer_token

    def _request(
        self, url: str, retries: int = 2, use_cookies: bool = False
    ) -> httpx.Response:
        """Make an authenticated HTTP request with retry on rate limiting.

        use_cookies: if True, authenticate with the CobaltSession cookie
        (for dndbeyond.com web endpoints) instead of bearer token (for API endpoints).
        """
        cookies = None
        headers = {}
        if use_cookies:
            cookies = {"CobaltSession": self._cobalt_session}
        else:
            token = self._get_bearer_token()
            headers = {"Authorization": f"Bearer {token}"}

        for attempt in range(retries + 1):
            response = httpx.get(
                url,
                headers=headers,
                cookies=cookies,
                timeout=30,
                follow_redirects=True,
            )

            if response.status_code == 429:
                wait = int(response.headers.get("Retry-After", 30))
                print(f"Rate limited. Waiting {wait}s...", file=sys.stderr)
                time.sleep(wait)
                continue

            if response.status_code in (401, 403):
                if not use_cookies and attempt == 0:
                    self._bearer_token = None
                    token = self._get_bearer_token()
                    headers = {"Authorization": f"Bearer {token}"}
                    continue
                raise RuntimeError(
                    "Authentication failed. Run `ddbc login` to refresh your session."
                )

            response.raise_for_status()
            return response

        raise RuntimeError("Rate limited too many times. Try again later.")


def _parse_campaign_characters(html: str) -> list[dict]:
    """Parse character cards from a campaign page's HTML."""
    characters = []

    for card in re.finditer(
        r'<li class="ddb-campaigns-character-card-wrapper">(.*?)</li>',
        html,
        re.DOTALL,
    ):
        block = card.group(1)

        id_match = re.search(r"/characters/(\d+)", block)
        name_match = re.search(
            r"character-info-primary\">(.*?)<", block
        )
        info_match = re.search(
            r"character-info-secondary\">(.*?)<", block
        )
        player_match = re.search(
            r"Player:\s*(.*?)<", block
        )

        if id_match and name_match:
            import html as html_mod

            characters.append(
                {
                    "id": int(id_match.group(1)),
                    "name": html_mod.unescape(name_match.group(1).strip()),
                    "info": html_mod.unescape(
                        info_match.group(1).strip()
                    ) if info_match else "",
                    "player": player_match.group(1).strip() if player_match else None,
                }
            )

    return characters
