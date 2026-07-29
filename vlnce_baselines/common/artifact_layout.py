"""L1 contract for run-scoped output paths."""

import json
import hashlib
import os
import re
import subprocess
import time
from typing import Any, Dict, Optional


_EXPERIMENT_ID = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]*$")


def validate_experiment_id(experiment_id: str) -> str:
    """Validate a legacy CLI experiment ID, now used as the run ID."""
    value = str(experiment_id).strip()
    if not _EXPERIMENT_ID.fullmatch(value):
        raise ValueError(
            "experiment_id must contain only letters, numbers, '.', '_', "
            "or '-', and must not contain path separators"
        )
    return value


def configure_artifact_paths(
    config,
    experiment_id: str,
    artifacts_dir: Optional[str] = None,
) -> str:
    """Bind all output-related config fields to one run directory."""
    experiment_id = validate_experiment_id(experiment_id)
    root = str(artifacts_dir or config.ARTIFACTS_DIR)
    run_dir = os.path.join(root, "runs", experiment_id)

    config.defrost()
    config.ARTIFACTS_DIR = root
    config.TENSORBOARD_DIR = os.path.join(run_dir, "tensorboard")
    config.CHECKPOINT_FOLDER = os.path.join(run_dir, "checkpoints")
    config.EVAL_CKPT_PATH_DIR = os.path.join(run_dir, "metrics")
    # RESULTS_DIR is a legacy name. Its current producers write map
    # visualizations, so keep those outputs inside the canonical image tree.
    config.RESULTS_DIR = os.path.join(run_dir, "images", "maps")
    config.VIDEO_DIR = os.path.join(run_dir, "video")
    config.RGB_SAVE_DIR = os.path.join(run_dir, "images")
    config.TRACE.DIR = os.path.join(run_dir, "traces")
    config.LOG_FILE = "main.log"
    config.freeze()
    return run_dir


def configured_artifact_paths(config, run_dir: str) -> Dict[str, str]:
    return {
        "checkpoints": config.CHECKPOINT_FOLDER,
        "images": config.RGB_SAVE_DIR,
        "logs": os.path.join(run_dir, "logs"),
        "metrics": config.EVAL_CKPT_PATH_DIR,
        "map_images": config.RESULTS_DIR,
        "tensorboard": config.TENSORBOARD_DIR,
        "traces": config.TRACE.DIR,
        "video": config.VIDEO_DIR,
    }


def file_sha256(path: str) -> Optional[str]:
    if not path or not os.path.isfile(path):
        return None
    digest = hashlib.sha256()
    with open(path, "rb") as source:
        for chunk in iter(lambda: source.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def git_commit(path: str) -> Optional[str]:
    try:
        return subprocess.run(
            ["git", "rev-parse", "HEAD"],
            cwd=path,
            check=True,
            capture_output=True,
            text=True,
        ).stdout.strip()
    except (OSError, subprocess.CalledProcessError):
        return None


def initialize_run_artifacts(
    config,
    run_dir: str,
    experiment_id: str,
    metadata: Optional[Dict[str, Any]] = None,
) -> Dict[str, str]:
    paths = configured_artifact_paths(config, run_dir)
    for path in paths.values():
        os.makedirs(path, exist_ok=True)

    run_id = validate_experiment_id(experiment_id)
    experiment_id = (metadata or {}).get("protocol_id")
    manifest = {
        "schema_version": 2,
        "run_id": run_id,
        "experiment_id": experiment_id,
        "created_at": time.strftime("%Y-%m-%dT%H:%M:%S%z"),
        "paths": paths,
        "git_commit": git_commit(os.getcwd()),
    }
    if metadata:
        manifest["run"] = metadata
    config_path = os.path.join(run_dir, "effective_config.yaml")
    if hasattr(config, "dump"):
        with open(config_path, "w", encoding="utf-8") as config_file:
            config_file.write(config.dump())
        manifest["effective_config"] = config_path
    with open(
        os.path.join(run_dir, "manifest.json"),
        "w",
        encoding="utf-8",
    ) as manifest_file:
        json.dump(manifest, manifest_file, ensure_ascii=False, indent=2)
    return paths
