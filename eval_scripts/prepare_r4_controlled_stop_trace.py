#!/usr/bin/env python3
"""Build the frozen R4 controlled-STOP replay trace."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path


PROJECT_ROOT = Path(__file__).resolve().parent.parent
SOURCE_TRACE = (
    PROJECT_ROOT
    / "artifacts/runs/reconstruction-r3-live-smoke-02/traces"
    / "episode_trace.jsonl"
)
PAYLOAD_RESULTS = (
    PROJECT_ROOT
    / "artifacts/experiments"
    / "RECONSTRUCTION-R4-VA-PAYLOAD-CONFORMANCE-REPAIR/results.jsonl"
)
OUTPUT_TRACE = (
    PROJECT_ROOT
    / "artifacts/experiments"
    / "RECONSTRUCTION-R4-CONTROLLED-STOP-BOUNDARY/fixtures"
    / "episode_312_step_252_stop.jsonl"
)


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main() -> None:
    payload_record = json.loads(
        PAYLOAD_RESULTS.read_text(encoding="utf-8").splitlines()[0]
    )
    payload = payload_record["parsed"]
    if (
        payload_record["replicate"] != 1
        or not payload_record["contract"]["conforms"]
        or payload.get("action") != "STOP"
    ):
        raise RuntimeError("registered repair replicate 1 is not conformant")

    output = []
    replaced = 0
    for line in SOURCE_TRACE.read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        record = json.loads(line)
        if (
            record.get("event") == "vision_action_decision"
            and record.get("step") == 252
            and str(record.get("episode_id")) == "312"
        ):
            if record.get("bbox", {}).get("action") != "STOP":
                raise RuntimeError("source step 252 is not the registered STOP")
            record["bbox"] = payload
            replaced += 1
        output.append(json.dumps(record, sort_keys=True))

    if replaced != 1:
        raise RuntimeError(f"expected one STOP replacement, got {replaced}")
    OUTPUT_TRACE.parent.mkdir(parents=True, exist_ok=True)
    OUTPUT_TRACE.write_text("\n".join(output) + "\n", encoding="utf-8")
    print(
        json.dumps(
            {
                "output": str(OUTPUT_TRACE.relative_to(PROJECT_ROOT)),
                "output_sha256": sha256(OUTPUT_TRACE),
                "payload_replicate": 1,
                "source_sha256": sha256(SOURCE_TRACE),
                "stop_replacements": replaced,
            },
            indent=2,
            sort_keys=True,
        )
    )


if __name__ == "__main__":
    main()
