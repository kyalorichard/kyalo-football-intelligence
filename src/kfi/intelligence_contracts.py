"""Versioned contracts shared by KFI data, feature, experiment and model-governance layers.

These contracts are deliberately storage-agnostic. They validate immutable
identifiers and point-in-time boundaries before records reach PostgreSQL.
"""
from __future__ import annotations

import hashlib
import json
from datetime import datetime, timezone
from typing import Any, Mapping

CONTRACT_VERSION = "kfi-intelligence-contract-v1"
MODEL_STATES = {"candidate", "approved", "production", "retired"}
EXPERIMENT_STATES = {"created", "running", "completed", "failed", "rejected"}


def _timestamp(value: str, field: str) -> datetime:
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"{field} is required as an ISO-8601 timestamp.")
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError as exc:
        raise ValueError(f"{field} must be an ISO-8601 timestamp.") from exc
    if parsed.tzinfo is None:
        raise ValueError(f"{field} must include a timezone.")
    return parsed.astimezone(timezone.utc)


def canonical_hash(payload: Mapping[str, Any]) -> str:
    """SHA-256 of stable JSON; callers must not include secrets."""
    encoded = json.dumps(payload, sort_keys=True, separators=(",", ":"), default=str,
                         ensure_ascii=False).encode("utf-8")
    return hashlib.sha256(encoded).hexdigest()


def build_provenance_record(*, provider_id: str, source_id: str,
                            raw_payload: Any, retrieved_at: str,
                            canonical_fixture_id: str,
                            published_at: str | None = None,
                            effective_at: str | None = None,
                            licence_ref: str | None = None,
                            run_id: str | None = None) -> dict:
    """Create a content-addressed source record with explicit temporal provenance."""
    if not provider_id or not source_id or not canonical_fixture_id:
        raise ValueError("provider_id, source_id and canonical_fixture_id are required.")
    retrieved = _timestamp(retrieved_at, "retrieved_at")
    published = _timestamp(published_at, "published_at") if published_at else None
    effective = _timestamp(effective_at, "effective_at") if effective_at else None
    return {
        "contract_version": CONTRACT_VERSION,
        "provider_id": provider_id.strip(),
        "source_id": source_id.strip(),
        "raw_payload_hash": canonical_hash({"payload": raw_payload}),
        "retrieved_at": retrieved.isoformat(),
        "published_at": published.isoformat() if published else None,
        "effective_at": effective.isoformat() if effective else None,
        "licence_ref": licence_ref,
        "run_id": run_id,
        "canonical_fixture_id": str(canonical_fixture_id),
    }


def build_feature_snapshot(*, feature_set: str, feature_set_version: str,
                            entity_type: str, entity_id: str, as_of: str,
                            kickoff_at: str, values: Mapping[str, Any],
                            source_refs: list[str],
                            computed_at: str | None = None) -> dict:
    """Build an immutable, point-in-time feature snapshot."""
    if not all((feature_set, feature_set_version, entity_type, entity_id)):
        raise ValueError("Feature-set and entity identifiers are required.")
    as_of_dt = _timestamp(as_of, "as_of")
    kickoff_dt = _timestamp(kickoff_at, "kickoff_at")
    if as_of_dt > kickoff_dt:
        raise ValueError("Feature snapshot as_of cannot be later than fixture kickoff.")
    computed = _timestamp(computed_at, "computed_at") if computed_at else datetime.now(timezone.utc)
    body = {
        "contract_version": CONTRACT_VERSION,
        "feature_set": feature_set,
        "feature_set_version": feature_set_version,
        "entity_type": entity_type,
        "entity_id": str(entity_id),
        "as_of": as_of_dt.isoformat(),
        "kickoff_at": kickoff_dt.isoformat(),
        "values": dict(values),
        "source_refs": sorted({str(item) for item in source_refs}),
        "computed_at": computed.isoformat(),
    }
    body["snapshot_hash"] = canonical_hash(body)
    return body


def build_experiment_record(*, experiment_id: str, market: str,
                            model_name: str, model_version: str,
                            train_start: str, train_end: str,
                            holdout_start: str, holdout_end: str,
                            train_n: int, holdout_n: int,
                            metrics: Mapping[str, Any],
                            data_snapshot_hash: str,
                            feature_snapshot_hash: str,
                            artifact_ref: str | None = None,
                            status: str = "completed") -> dict:
    """Describe a reproducible chronological experiment; never implies approval."""
    if status not in EXPERIMENT_STATES:
        raise ValueError(f"Unsupported experiment status: {status}")
    start, end = _timestamp(train_start, "train_start"), _timestamp(train_end, "train_end")
    hstart, hend = _timestamp(holdout_start, "holdout_start"), _timestamp(holdout_end, "holdout_end")
    if start > end or hstart > hend or end >= hstart:
        raise ValueError("Training window must finish strictly before the holdout window.")
    if train_n < 1 or holdout_n < 1:
        raise ValueError("Training and holdout fixture counts must be positive.")
    if not all((experiment_id, market, model_name, model_version,
                data_snapshot_hash, feature_snapshot_hash)):
        raise ValueError("Experiment identifiers and snapshot hashes are required.")
    return {
        "contract_version": CONTRACT_VERSION,
        "experiment_id": experiment_id, "market": market,
        "model_name": model_name, "model_version": model_version,
        "train_start": start.isoformat(), "train_end": end.isoformat(),
        "holdout_start": hstart.isoformat(), "holdout_end": hend.isoformat(),
        "train_n": int(train_n), "holdout_n": int(holdout_n),
        "metrics": dict(metrics), "data_snapshot_hash": data_snapshot_hash,
        "feature_snapshot_hash": feature_snapshot_hash,
        "artifact_ref": artifact_ref, "status": status,
        "promotion_eligible": False,
    }


def build_model_registry_record(*, model_name: str, model_version: str,
                                market: str, state: str = "candidate",
                                experiment_id: str | None = None,
                                calibration_status: str = "not_evaluated",
                                approval_actor: str | None = None,
                                approval_at: str | None = None,
                                rollback_target: str | None = None) -> dict:
    """Create a governed model record; approval metadata is mandatory for approved states."""
    if state not in MODEL_STATES:
        raise ValueError(f"Unsupported model state: {state}")
    if not all((model_name, model_version, market)):
        raise ValueError("Model name, version and market are required.")
    approved_at = _timestamp(approval_at, "approval_at") if approval_at else None
    if state in {"approved", "production"} and (not approval_actor or not approved_at):
        raise ValueError("Approved/production models require an approval actor and timestamp.")
    if state == "production" and calibration_status not in {"passed", "waived_with_audit"}:
        raise ValueError("Production models require an explicitly passed or audited calibration gate.")
    return {
        "contract_version": CONTRACT_VERSION,
        "model_name": model_name, "model_version": model_version,
        "market": market, "state": state, "experiment_id": experiment_id,
        "calibration_status": calibration_status,
        "approval_actor": approval_actor,
        "approval_at": approved_at.isoformat() if approved_at else None,
        "rollback_target": rollback_target,
    }
