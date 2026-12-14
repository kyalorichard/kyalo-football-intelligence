import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from kfi.intelligence_contracts import (
    build_experiment_record, build_feature_snapshot, build_model_registry_record,
    build_provenance_record, canonical_hash,\n    assess_challenger, validate_model_transition,
)

T0 = "2025-01-01T00:00:00Z"
T1 = "2025-01-02T00:00:00Z"
T2 = "2025-01-03T00:00:00Z"
T3 = "2025-01-04T00:00:00Z"


class IntelligenceContractTests(unittest.TestCase):
    def test_provenance_is_content_addressed_and_keeps_source_timestamps(self):
        first = build_provenance_record(
            provider_id="openfootball", source_id="dataset/fixture/1",
            raw_payload={"score": [2, 1]}, retrieved_at=T2,
            published_at=T0, effective_at=T1, licence_ref="CC0", run_id="run-1",
            canonical_fixture_id="fixture-1",
        )
        second = build_provenance_record(
            provider_id="openfootball", source_id="dataset/fixture/1",
            raw_payload={"score": [2, 1]}, retrieved_at=T3,
            canonical_fixture_id="fixture-1",
        )
        self.assertEqual(first["raw_payload_hash"], second["raw_payload_hash"])
        self.assertTrue(first["published_at"].startswith("2025-01-01"))
        self.assertTrue(first["effective_at"].startswith("2025-01-02"))

    def test_feature_snapshot_rejects_future_information_and_hash_is_stable(self):
        with self.assertRaisesRegex(ValueError, "later than fixture kickoff"):
            build_feature_snapshot(
                feature_set="team-form", feature_set_version="1", entity_type="fixture",
                entity_id="f1", as_of=T3, kickoff_at=T2, values={"form": 0.7},
                source_refs=["p1"],
            )
        a = build_feature_snapshot(
            feature_set="team-form", feature_set_version="1", entity_type="fixture",
            entity_id="f1", as_of=T1, kickoff_at=T2, values={"form": 0.7},
            source_refs=["p1", "p1"], computed_at=T2,
        )
        b = build_feature_snapshot(
            feature_set="team-form", feature_set_version="1", entity_type="fixture",
            entity_id="f1", as_of=T1, kickoff_at=T2, values={"form": 0.7},
            source_refs=["p1"], computed_at=T2,
        )
        self.assertEqual(a["snapshot_hash"], b["snapshot_hash"])
        self.assertEqual(a["source_refs"], ["p1"])

    def test_experiment_requires_strict_chronological_holdout(self):
        with self.assertRaisesRegex(ValueError, "strictly before"):
            build_experiment_record(
                experiment_id="e1", market="1x2", model_name="baseline",
                model_version="v1", train_start=T0, train_end=T2,
                holdout_start=T2, holdout_end=T3, train_n=10, holdout_n=5,
                metrics={}, data_snapshot_hash=canonical_hash({"data": 1}),
                feature_snapshot_hash=canonical_hash({"features": 1}),
            )

    def test_model_registry_blocks_unapproved_or_uncalibrated_production(self):
        with self.assertRaisesRegex(ValueError, "approval actor"):
            build_model_registry_record(
                model_name="candidate", model_version="v1", market="1x2",
                state="approved",
            )
        with self.assertRaisesRegex(ValueError, "calibration gate"):
            build_model_registry_record(
                model_name="candidate", model_version="v1", market="1x2",
                state="production", approval_actor="admin", approval_at=T3,
                calibration_status="not_evaluated",
            )
        candidate = build_model_registry_record(
            model_name="candidate", model_version="v1", market="1x2",
        )
        self.assertEqual(candidate["state"], "candidate")


    def test_challenger_comparison_requires_same_cohort_and_reports_gates(self):
        champion = {
            "model_version": "baseline-v1", "brier_score": 0.22,
            "log_loss": 0.71, "n_test": 250,
            "evaluation_id": "eval-2026-01", "evaluation_end": T3,
        }
        challenger = {
            "model_version": "candidate-v2", "brier_score": 0.20,
            "log_loss": 0.70, "n_test": 250,
            "evaluation_id": "eval-2026-01", "evaluation_end": T3,
        }
        result = assess_challenger(
            market="1x2", champion=champion, challenger=challenger,
            minimum_test_n=200, minimum_brier_improvement=0.01,
        )
        self.assertEqual(result["status"], "evidence_passed")
        self.assertTrue(all(result["gates"].values()))
        self.assertFalse(result["promotion_eligible"])

        challenger["evaluation_id"] = "different-window"
        incomparable = assess_challenger(
            market="1x2", champion=champion, challenger=challenger,
        )
        self.assertEqual(incomparable["status"], "incomparable_evaluation_cohort")

    def test_model_transition_requires_evidence_and_calibration_before_production(self):
        with self.assertRaisesRegex(ValueError, "evidence review"):
            validate_model_transition(
                current_state="candidate", next_state="approved",
                actor="admin-1", changed_at=T2,
            )
        with self.assertRaisesRegex(ValueError, "calibration gate"):
            validate_model_transition(
                current_state="approved", next_state="production",
                actor="admin-1", changed_at=T3,
                evidence_status="evidence_passed",
                calibration_status="not_evaluated",
            )
        valid = validate_model_transition(
            current_state="approved", next_state="production",
            actor="admin-1", changed_at=T3,
            evidence_status="evidence_passed",
            calibration_status="passed",
        )
        self.assertTrue(valid["requires_persistence_audit"])
        self.assertFalse(valid["promotion_eligible"])

    def test_model_transition_rejects_skipping_approval(self):
        with self.assertRaisesRegex(ValueError, "Invalid model transition"):
            validate_model_transition(
                current_state="candidate", next_state="production",
                actor="admin-1", changed_at=T3,
                evidence_status="evidence_passed",
                calibration_status="passed",
            )


if __name__ == "__main__":
    unittest.main()
