import sys
import unittest
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from kfi.team_identity import (
    normalize_team_name, build_alias_lookup, apply_team_aliases,
    build_team_registry, find_name_collisions,
)


class TeamIdentityTests(unittest.TestCase):
    def setUp(self):
        self.fixtures = pd.DataFrame([
            {"home_team": "Man United", "away_team": "Arsenal", "league": "Premier League",
             "country": "England", "data_source": "openfootball"},
            {"home_team": "Manchester Utd", "away_team": "Chelsea", "league": "Premier League",
             "country": "England", "data_source": "football-data.org"},
        ])

    def test_normalization_handles_accents_case_and_punctuation(self):
        self.assertEqual(normalize_team_name("  París S.G. "), "paris s g")
        self.assertEqual(normalize_team_name("MANCHESTER-UNITED"), "manchester united")

    def test_explicit_aliases_merge_verified_variants(self):
        aliases = pd.DataFrame([
            {"source_name": "Man United", "canonical_name": "Manchester United"},
            {"source_name": "Manchester Utd", "canonical_name": "Manchester United"},
        ])
        mapped = apply_team_aliases(self.fixtures, aliases)
        self.assertEqual(mapped["home_team"].tolist(),
                         ["Manchester United", "Manchester United"])

    def test_conflicting_aliases_are_rejected(self):
        aliases = pd.DataFrame([
            {"source_name": "Man United", "canonical_name": "Manchester United"},
            {"source_name": "man-united", "canonical_name": "Manchester City"},
        ])
        with self.assertRaises(ValueError):
            build_alias_lookup(aliases)

    def test_registry_tracks_provider_provenance(self):
        registry = build_team_registry(self.fixtures)
        united = registry[registry["Team"] == "Man United"].iloc[0]
        self.assertEqual(united["Fixture appearances"], 1)
        self.assertEqual(united["Providers"], "openfootball")

    def test_collisions_are_flagged_but_not_merged(self):
        fixtures = pd.DataFrame([
            {"home_team": "AC Milan", "away_team": "Roma", "league": "Serie A"},
            {"home_team": "AC-Milan", "away_team": "Lazio", "league": "Serie A"},
        ])
        collisions = find_name_collisions(build_team_registry(fixtures))
        self.assertEqual(len(collisions), 1)
        self.assertIn("AC Milan", collisions.iloc[0]["Candidate labels"])
        self.assertIn("AC-Milan", collisions.iloc[0]["Candidate labels"])


if __name__ == "__main__":
    unittest.main()
