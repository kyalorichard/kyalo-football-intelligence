"""Conservative canonical identities for cross-provider football records.

Only explicit, reviewed aliases are collapsed. Fuzzy similarity is deliberately
not used for primary keys because it can merge distinct clubs or competitions.
"""
from __future__ import annotations

import hashlib
import re
import unicodedata


def normalize_identity_name(value: object) -> str:
    if value is None:
        return ""
    text = unicodedata.normalize("NFKD", str(value))
    text = "".join(char for char in text if not unicodedata.combining(char))
    return re.sub(r"[^a-z0-9]+", " ", text.casefold()).strip()


_TEAM_ALIASES = {
    "arsenal fc": "arsenal",
    "aston villa fc": "aston villa",
    "brighton and hove albion": "brighton and hove albion",
    "brighton and hove albion fc": "brighton and hove albion",
    "chelsea fc": "chelsea",
    "everton fc": "everton",
    "liverpool fc": "liverpool",
    "manchester city fc": "manchester city",
    "manchester united fc": "manchester united",
    "man united": "manchester united",
    "newcastle united fc": "newcastle united",
    "tottenham hotspur fc": "tottenham hotspur",
    "west ham united fc": "west ham united",
    "wolverhampton wanderers": "wolverhampton wanderers",
    "wolverhampton wanderers fc": "wolverhampton wanderers",
    "wolves fc": "wolverhampton wanderers",
    "fc barcelona": "barcelona",
    "barcelona fc": "barcelona",
    "real madrid cf": "real madrid",
    "atletico madrid": "atletico madrid",
    "atletico de madrid": "atletico madrid",
    "paris saint germain": "paris saint germain",
    "paris saint germain fc": "paris saint germain",
    "fc bayern munchen": "bayern munich",
    "bayern munchen": "bayern munich",
    "borussia dortmund": "borussia dortmund",
}

_COMPETITION_ALIASES = {
    "english premier league": "premier league",
    "premier league england": "premier league",
    "england premier league": "premier league",
    "epl": "premier league",
    "bundesliga 1": "bundesliga",
    "german bundesliga": "bundesliga",
    "la liga": "laliga",
    "primera division": "laliga",
    "spanish la liga": "laliga",
    "serie a italy": "serie a",
    "italian serie a": "serie a",
    "ligue 1 france": "ligue 1",
    "french ligue 1": "ligue 1",
}


def canonical_team_key(value: object) -> str:
    key = normalize_identity_name(value)
    return _TEAM_ALIASES.get(key, key)


def canonical_competition_key(country: object, competition: object) -> str:
    # Competition names provide the cross-provider namespace. Country is
    # retained as fixture metadata, but omitted from this key so a provider
    # that omits country can still reconcile with a richer provider record.
    competition_key = normalize_identity_name(competition)
    # Provider feeds sometimes append a season label to the competition name.
    competition_key = re.sub(r"\\s+20\\d{2}\\s*(?:/|-|to)\\s*(?:20)?\\d{2}$", "", competition_key)
    competition_key = _COMPETITION_ALIASES.get(competition_key, competition_key)
    return competition_key


def legacy_fixture_match_keys(day: object, home: object, away: object) -> set[str]:
    """Generate pre-v1 date/name keys for known aliases during one-time upgrade."""
    import itertools

    def variants(value):
        canonical = canonical_team_key(value)
        labels = {normalize_identity_name(value), canonical}
        labels.update(
            source for source, target in _TEAM_ALIASES.items()
            if target == canonical
        )
        return sorted(label for label in labels if label)

    keys = set()
    for home_name, away_name in itertools.product(variants(home), variants(away)):
        raw = (
            f"{str(day)[:10]}|"
            f"{re.sub(r'[^a-z0-9]+', ' ', home_name.lower()).strip()}|"
            f"{re.sub(r'[^a-z0-9]+', ' ', away_name.lower()).strip()}"
        )
        keys.add(hashlib.sha256(raw.encode("utf-8")).hexdigest())
    return keys


def fixture_identity_key(day: object, home: object, away: object,
                         country: object = None, competition: object = None) -> str:
    comp_key = canonical_competition_key(country, competition)
    raw = (
        f"{str(day)[:10]}|{comp_key}|"
        f"{canonical_team_key(home)}|{canonical_team_key(away)}"
    )
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


def stable_identity_id(namespace: str, key: str) -> int:
    digest = hashlib.sha256(f"{namespace}|{key}".encode("utf-8")).digest()
    return int.from_bytes(digest[:8], "big") & 0x7FFFFFFFFFFFFFFF
