#!/usr/bin/env python3
"""Run the paired dual-view identity diagnostic for EXP-187."""

import argparse
import base64
import hashlib
import io
import json
import os
from pathlib import Path

from PIL import Image, ImageDraw

from eval_scripts.exp009_common import ROOT
from vlnce_baselines.utils.api import LaViRA_API


PROTOCOL_PATH = ROOT / "experiment_protocols/exp187_dual_view_identity_diagnostic.json"


def encode(image):
    buffer = io.BytesIO()
    image.save(buffer, format="PNG")
    return base64.b64encode(buffer.getvalue()).decode()


def fingerprint(protocol):
    digest = hashlib.sha256()
    for relative in protocol["code_snapshot"]["files"]:
        digest.update(relative.encode())
        digest.update((ROOT / relative).read_bytes())
    return digest.hexdigest()


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--artifacts-dir", type=Path, default=ROOT / "artifacts")
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args()
    protocol = json.loads(PROTOCOL_PATH.read_text(encoding="utf-8"))
    if fingerprint(protocol) != protocol["code_snapshot"]["sha256"]:
        raise RuntimeError("EXP187_CODE_SNAPSHOT_MISMATCH")
    for frame in protocol["fixed_frames"]:
        path = ROOT / frame["path"]
        if hashlib.sha256(path.read_bytes()).hexdigest() != frame["png_sha256"]:
            raise RuntimeError("EXP187_FIXED_FRAME_MISMATCH")
    if args.dry_run:
        print(json.dumps({"protocol_id": "EXP-187", "status": "ready"}))
        return
    required = ("LA_API_KEY", "LA_BASE_URL", "LA_MODEL_NAME", "VA_API_KEY", "VA_BASE_URL", "VA_MODEL_NAME")
    missing = [name for name in required if not os.getenv(name)]
    if missing:
        raise RuntimeError(f"missing required environment: {missing}")
    output_dir = args.artifacts_dir / "experiments" / "EXP-187"
    if output_dir.exists():
        raise RuntimeError("EXP187_ARTIFACT_ALREADY_EXISTS")
    output_dir.mkdir(parents=True)
    (output_dir / "protocol.json").write_text(json.dumps(protocol, indent=2) + "\n", encoding="utf-8")
    model = LaViRA_API(
        la_model_name=os.environ["LA_MODEL_NAME"], la_api_key=os.environ["LA_API_KEY"], la_base_url=os.environ["LA_BASE_URL"],
        va_model_name=os.environ["VA_MODEL_NAME"], va_api_key=os.environ["VA_API_KEY"], va_base_url=os.environ["VA_BASE_URL"],
    )
    results = []
    for frame in protocol["fixed_frames"]:
        with Image.open(ROOT / frame["path"]) as source:
            image = source.convert("RGB")
        width, height = image.size
        x1, y1, x2, y2 = frame["landmark_bbox_2d"]
        pad_x, pad_y = (x2 - x1) // 4, (y2 - y1) // 4
        px1, py1 = max(0, x1 - pad_x), max(0, y1 - pad_y)
        px2, py2 = min(1000, x2 + pad_x), min(1000, y2 + pad_y)
        crop = image.crop((px1 * width // 1000, py1 * height // 1000, max(px1 * width // 1000 + 1, px2 * width // 1000), max(py1 * height // 1000 + 1, py2 * height // 1000)))
        marked = image.copy()
        ImageDraw.Draw(marked).rectangle((x1 * width // 1000, y1 * height // 1000, x2 * width // 1000, y2 * height // 1000), outline="red", width=5)
        output = model.generate(messages=[{"role": "user", "content": [
            {"type": "text", "text": "Full scene. The red rectangle is an untrusted proposed localization:"},
            {"type": "image_url", "image_url": {"url": f"data:image/png;base64,{encode(marked)}"}},
            {"type": "text", "text": "25%-padded local crop of that proposal:"},
            {"type": "image_url", "image_url": {"url": f"data:image/png;base64,{encode(crop)}"}},
            {"type": "text", "text": protocol["verification_prompt"].format(landmark=frame["landmark"])},
        ]}], max_new_tokens=64, temperature=0)
        token = str(output).strip().lower()
        results.append({"case": frame["case"], "token": token, "valid_token": token in {"confirmed", "rejected", "unknown_ambiguous"}})
    by_case = {item["case"]: item for item in results}
    gates = {
        "known_negative_not_confirmed": by_case["known_negative"]["token"] in {"rejected", "unknown_ambiguous"},
        "known_positive_confirmed": by_case["known_positive"]["token"] == "confirmed",
        "strict_tokens": all(item["valid_token"] for item in results),
    }
    summary = {"protocol_id": "EXP-187", "status": "passed" if all(gates.values()) else "failed", "results": results, "gates": gates, "model_usage": model.get_usage_stats(), "maximum_claim": protocol["maximum_claim"]}
    (output_dir / "summary.json").write_text(json.dumps(summary, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(summary, indent=2))
    if not all(gates.values()):
        raise RuntimeError("EXP187_DUAL_VIEW_PAIRED_GATE_FAILED")


if __name__ == "__main__":
    main()
