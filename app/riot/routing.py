"""Mapping helpers between platform hosts and regional clusters.

Per the official Riot docs:

* match-v5 regional clusters:
    - AMERICAS: NA, BR, LAN (LA1), LAS (LA2)
    - ASIA: KR, JP
    - EUROPE: EUNE, EUW, ME1, TR, RU
    - SEA: OCE (OC1), SG2, TW2, VN2
* account-v1 only supports three regional values: `americas`, `asia`, `europe`.
  For SEA-platform accounts we route to `asia` (the nearest cluster).
* Riot inactive/unsupported platforms (PH2, TH2) are not exposed by
  summoner-v4 / league-v4 / match-v5 dropdowns. We keep them in the routing
  table so 404s from upstream are translated cleanly, but they're effectively
  dead.

Source: https://developer.riotgames.com/docs/lol#routing-values and
https://developer.riotgames.com/api-details/match-v5
"""

from __future__ import annotations

# Platform host -> regional cluster used by match-v5 (and most regional APIs).
_PLATFORM_TO_REGION: dict[str, str] = {
    # Europe
    "euw1": "europe",
    "eun1": "europe",
    "ru": "europe",
    "tr1": "europe",
    "me1": "europe",
    # Americas
    "na1": "americas",
    "br1": "americas",
    "la1": "americas",
    "la2": "americas",
    # Asia
    "kr": "asia",
    "jp1": "asia",
    # SEA (note: OC1 lives here, not in americas — per match-v5 docs)
    "oc1": "sea",
    "sg2": "sea",
    "tw2": "sea",
    "vn2": "sea",
    # Inactive but kept for graceful 404 handling.
    "ph2": "sea",
    "th2": "sea",
}

# account-v1 supports only three regional clusters. SEA -> asia (closest).
_PLATFORM_TO_ACCOUNT_REGION: dict[str, str] = {
    **{k: v for k, v in _PLATFORM_TO_REGION.items() if v != "sea"},
    "oc1": "asia",
    "sg2": "asia",
    "tw2": "asia",
    "vn2": "asia",
    "ph2": "asia",
    "th2": "asia",
}

# Match-id prefix -> platform host (the prefix Riot stuffs in match ids).
_MATCH_PREFIX_TO_PLATFORM: dict[str, str] = {
    "EUW1": "euw1",
    "EUN1": "eun1",
    "RU": "ru",
    "TR1": "tr1",
    "ME1": "me1",
    "NA1": "na1",
    "BR1": "br1",
    "LA1": "la1",
    "LA2": "la2",
    "KR": "kr",
    "JP1": "jp1",
    "OC1": "oc1",
    "SG2": "sg2",
    "TW2": "tw2",
    "VN2": "vn2",
    "PH2": "ph2",
    "TH2": "th2",
}


def platform_to_region(platform: str) -> str:
    """Regional cluster used by match-v5 and most regional endpoints."""

    key = platform.lower()
    try:
        return _PLATFORM_TO_REGION[key]
    except KeyError as e:
        raise ValueError(f"Unknown platform {platform!r}") from e


def platform_to_account_region(platform: str) -> str:
    """Regional cluster to use for account-v1 (only americas/asia/europe).

    SEA platforms are routed to `asia` (nearest cluster).
    """

    key = platform.lower()
    try:
        return _PLATFORM_TO_ACCOUNT_REGION[key]
    except KeyError as e:
        raise ValueError(f"Unknown platform {platform!r}") from e


def platform_host(platform: str) -> str:
    """FQDN for a platform host (e.g. 'euw1.api.riotgames.com')."""

    return f"{platform.lower()}.api.riotgames.com"


def region_host(region: str) -> str:
    """FQDN for a regional cluster (e.g. 'europe.api.riotgames.com')."""

    return f"{region.lower()}.api.riotgames.com"


def platform_from_match_id(match_id: str) -> str:
    """Parse the platform prefix from a match id (e.g. 'EUW1_7829724695' -> 'euw1')."""

    prefix, _, _ = match_id.partition("_")
    try:
        return _MATCH_PREFIX_TO_PLATFORM[prefix.upper()]
    except KeyError as e:
        raise ValueError(f"Unknown match-id prefix {prefix!r}") from e


def region_from_match_id(match_id: str) -> str:
    return platform_to_region(platform_from_match_id(match_id))
