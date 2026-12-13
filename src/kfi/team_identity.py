"""Conservative team-name identity resolution and audit utilities.

Only exact normalized names and explicitly supplied aliases are merged.
No fuzzy matching is applied automatically.
"""
from __future__ import annotations

import re
import unicodedata
import pandas as pd


def normalize_team_name(value: object) -> str:
    if value is None or pd.isna(value):
        return ""
    value = unicodedata.normalize("NFKD", str(value))
    value = "".join(ch for ch in value if not unicodedata.combining(ch))
    return re.sub(r"[^a-z0-9]+", " ", value.lower()).strip()


def build_alias_lookup(aliases: pd.DataFrame | None = None) -> dict[str, str]:
    """Build normalized source-name -> canonical display-name mapping."""
    if aliases is None or aliases.empty:
        return {}
    required = {"source_name", "canonical_name"}
    if not required.issubset(aliases.columns):
        raise ValueError("Alias file must contain source_name and canonical_name columns.")
    lookup = {}
    for row in aliases.dropna(subset=["source_name", "canonical_name"]).itertuples(index=False):
        source = normalize_team_name(row.source_name)
        canonical = str(row.canonical_name).strip()
        if not source or not canonical:
            continue
        existing = lookup.get(source)
        if existing and normalize_team_name(existing) != normalize_team_name(canonical):
            raise ValueError(f"Conflicting canonical mappings for source team '{row.source_name}'.")
        lookup[source] = canonical
    return lookup


def apply_team_aliases(fixtures: pd.DataFrame, aliases: pd.DataFrame | None = None) -> pd.DataFrame:
    """Return a copy with explicit aliases and normalized exact-name variants applied."""
    data = fixtures.copy()
    lookup = build_alias_lookup(aliases)
    for column in ("home_team", "away_team"):
        if column in data:
            data[column] = data[column].map(
                lambda value: lookup.get(normalize_team_name(value), str(value).strip())
                if pd.notna(value) else value
            )
    return data


def build_team_registry(fixtures: pd.DataFrame) -> pd.DataFrame:
    """Audit team labels by competition/country, source and observed fixture count."""
    required = {"home_team", "away_team"}
    if fixtures.empty or not required.issubset(fixtures.columns):
        return pd.DataFrame(columns=[
            "Country", "Competition", "Team", "Normalized key",
            "Fixture appearances", "Providers"
        ])
    rows = []
    for side in ("home", "away"):
        subset = fixtures.copy()
        subset["Team"] = subset[f"{side}_team"]
        rows.append(subset)
    long = pd.concat(rows, ignore_index=True)
    if "league" not in long:
        long["league"] = "Competition not specified"
    if "country" not in long:
        long["country"] = "Country not specified"
    if "data_source" not in long:
        long["data_source"] = "unknown"
    long["Country"] = long["country"].fillna("Country not specified").astype(str)
    long["Competition"] = long["league"].fillna("Competition not specified").astype(str)
    long["Team"] = long["Team"].fillna("").astype(str).str.strip()
    long = long[long["Team"].ne("")]
    long["Normalized key"] = long["Team"].map(normalize_team_name)
    registry = long.groupby(
        ["Country", "Competition", "Team", "Normalized key"], as_index=False
    ).agg(
        **{"Fixture appearances": ("Team", "size"),
           "Providers": ("data_source", lambda values: ", ".join(sorted(set(map(str, values)))))}
    )
    return registry.sort_values(
        ["Country", "Competition", "Team"], kind="stable"
    ).reset_index(drop=True)


def find_name_collisions(registry: pd.DataFrame) -> pd.DataFrame:
    """Return same-key/different-label candidates for human review; never auto-merge."""
    if registry.empty or not {"Normalized key", "Team"}.issubset(registry.columns):
        return pd.DataFrame(columns=["Normalized key", "Candidate labels", "Review"])
    rows = []
    for key, group in registry.groupby("Normalized key"):
        labels = sorted(group["Team"].dropna().astype(str).unique())
        if key and len(labels) > 1:
            rows.append({
                "Normalized key": key,
                "Candidate labels": " | ".join(labels),
                "Review": "Exact normalized-name collision; verify before merging",
            })
    return pd.DataFrame(rows)
