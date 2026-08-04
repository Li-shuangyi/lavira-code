#!/usr/bin/env python3
"""Verify completed EXP-010 traces against the precommitted lifecycle claims."""

from __future__ import annotations

from collections import Counter
import json
from pathlib import Path

from exp009_common import ROOT
from verify_exp010_protocol import load_protocol


def load_trace(run_id: str) -> tuple[str, list[dict]]:
    roots = [
        ROOT / "artifacts" / "runs" / run_id,
        ROOT / "artifacts" / "runs" / f"{run_id}-retry1",
    ]
    for root in roots:
        trace = root / "traces" / "episode_trace.jsonl"
        if not trace.is_file():
            continue
        rows = [json.loads(line) for line in trace.open()]
        if any(row.get("event") == "episode_end" for row in rows):
            return root.name, rows
    raise AssertionError(f"no complete canonical attempt for {run_id}")


def verify() -> dict:
    protocol = load_protocol()
    records = []
    source_states = set()
    for episode_id in protocol["episodes"]:
        planned = f"exp010-ep{episode_id}-mechanism"
        run_id, rows = load_trace(planned)
        manifest = json.loads(
            (
                ROOT / "artifacts" / "runs" / run_id / "manifest.json"
            ).read_text()
        )
        source_states.add(
            manifest["source_provenance"]["source_state_sha256"]
        )
        opportunities = [
            row for row in rows
            if row.get("event") == "landmark_mismatch_opportunity"
        ]
        requests = [
            row for row in rows
            if row.get("event")
            == "landmark_mismatch_verification_requested"
        ]
        activations = [
            row for row in rows
            if row.get("event")
            == "landmark_mismatch_recovery_activated"
        ]
        validations = [
            row for row in rows
            if row.get("event") == "dialogue_execution_validated"
        ]
        dispositions = [
            row for row in rows
            if row.get("event") == "enforced_gate_disposition"
        ]
        audits = [
            row for row in rows
            if row.get("event") == "evidence_selection_audit"
        ]
        assert len(opportunities) <= 1
        assert all(
            row.get("audit", {}).get("exact") is True for row in audits
        )
        confirmed_without_supported_stop = any(
            row.get("fact_status") == "confirmed"
            and row.get("boundary") == "replacement_observation"
            for row in validations
        )
        assert not confirmed_without_supported_stop
        authority = Counter(
            row.get("execution", {}).get("disposition", "missing")
            for row in dispositions
        )
        records.append(
            {
                "episode_id": episode_id,
                "run_id": run_id,
                "opportunity_count": len(opportunities),
                "verification_request_count": len(requests),
                "activation_count": len(activations),
                "validation_statuses": [
                    row.get("fact_status") for row in validations
                ],
                "gate_dispositions": dict(authority),
                "evidence_selection_audits": len(audits),
                "success": next(
                    row["metrics"]["success"] for row in rows
                    if row.get("event") == "episode_end"
                ),
            }
        )
    assert len(source_states) == 1
    return {
        "protocol_id": "EXP-010",
        "status": "complete",
        "source_state_count": 1,
        "records": records,
        "maximum_claim": protocol["maximum_claim"],
    }


if __name__ == "__main__":
    print(json.dumps(verify(), indent=2, sort_keys=True))
