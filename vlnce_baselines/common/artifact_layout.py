"""L1 contract for run-scoped output paths."""

import json
import hashlib
import os
import re
import shutil
import subprocess
import time
from typing import Any, Dict, Optional


_EXPERIMENT_ID = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]*$")
_SOURCE_SNAPSHOT_SCOPES = (
    "vlnce_baselines",
    "eval_scripts",
    "tests",
    "docs/reconstruction",
    "injection_configs",
    "experiment_protocols",
)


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


def _git_output(
    path: str,
    args,
    *,
    text: bool,
):
    return subprocess.run(
        ["git", *args],
        cwd=path,
        check=True,
        capture_output=True,
        text=text,
    ).stdout


def capture_source_provenance(
    source_root: str,
    run_dir: str,
) -> Dict[str, Any]:
    """Snapshot the dirty source inputs needed to audit a run."""
    try:
        repository_root = _git_output(
            source_root,
            ["rev-parse", "--show-toplevel"],
            text=True,
        ).strip()
    except (OSError, subprocess.CalledProcessError):
        return {
            "available": False,
            "reason": "git_repository_unavailable",
        }

    provenance_dir = os.path.join(run_dir, "provenance")
    untracked_root = os.path.join(
        provenance_dir,
        "untracked_sources",
    )
    os.makedirs(untracked_root, exist_ok=True)
    try:
        status = _git_output(
            repository_root,
            [
                "status",
                "--porcelain=v1",
                "--untracked-files=normal",
            ],
            text=True,
        )
        tracked_diff = _git_output(
            repository_root,
            [
                "diff",
                "--binary",
                "--no-ext-diff",
                "HEAD",
                "--",
                ".",
            ],
            text=False,
        )
        untracked_output = _git_output(
            repository_root,
            [
                "ls-files",
                "--others",
                "--exclude-standard",
                "--",
                *_SOURCE_SNAPSHOT_SCOPES,
            ],
            text=True,
        )
    except (OSError, subprocess.CalledProcessError) as error:
        return {
            "available": False,
            "reason": f"git_snapshot_failed:{type(error).__name__}",
        }

    status_path = os.path.join(
        provenance_dir,
        "worktree_status.txt",
    )
    diff_path = os.path.join(
        provenance_dir,
        "tracked_worktree.patch",
    )
    with open(status_path, "w", encoding="utf-8") as status_file:
        status_file.write(status)
    with open(diff_path, "wb") as diff_file:
        diff_file.write(tracked_diff)

    untracked_files = []
    for relative_path in sorted(
        line.strip()
        for line in untracked_output.splitlines()
        if line.strip()
    ):
        source_path = os.path.join(repository_root, relative_path)
        if not os.path.isfile(source_path):
            continue
        snapshot_path = os.path.join(untracked_root, relative_path)
        os.makedirs(os.path.dirname(snapshot_path), exist_ok=True)
        shutil.copy2(source_path, snapshot_path)
        untracked_files.append(
            {
                "path": relative_path,
                "snapshot_path": snapshot_path,
                "sha256": file_sha256(snapshot_path),
            }
        )

    tracked_diff_sha256 = file_sha256(diff_path)
    identity_payload = {
        "git_commit": git_commit(repository_root),
        "tracked_diff_sha256": tracked_diff_sha256,
        "untracked_files": [
            {
                "path": item["path"],
                "sha256": item["sha256"],
            }
            for item in untracked_files
        ],
    }
    source_state_sha256 = hashlib.sha256(
        json.dumps(
            identity_payload,
            ensure_ascii=False,
            separators=(",", ":"),
            sort_keys=True,
        ).encode("utf-8")
    ).hexdigest()
    snapshotted_prefixes = tuple(
        f"{scope.rstrip('/')}/"
        for scope in _SOURCE_SNAPSHOT_SCOPES
    )
    unsnapshotted_untracked_entries = tuple(
        line[3:].strip()
        for line in status.splitlines()
        if line.startswith("?? ")
        and not line[3:].strip().startswith(snapshotted_prefixes)
    )
    return {
        "available": True,
        "git_dirty": bool(status.strip()),
        "snapshot_scope": _SOURCE_SNAPSHOT_SCOPES,
        "worktree_status_path": status_path,
        "worktree_status_sha256": file_sha256(status_path),
        "tracked_diff_path": diff_path,
        "tracked_diff_sha256": tracked_diff_sha256,
        "untracked_files": untracked_files,
        "unsnapshotted_untracked_entries": (
            unsnapshotted_untracked_entries
        ),
        "source_state_sha256": source_state_sha256,
    }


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
        "source_provenance": capture_source_provenance(
            os.getcwd(),
            run_dir,
        ),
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
