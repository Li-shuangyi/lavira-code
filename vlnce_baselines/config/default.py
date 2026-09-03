from typing import List, Optional, Union

import habitat_baselines.config.default
from habitat.config.default import Config as CN
from habitat.config.default import CONFIG_FILE_SEPARATOR
from habitat_extensions.config.default import get_extended_config as get_task_config


# -----------------------------------------------------------------------------
# EXPERIMENT CONFIG
# -----------------------------------------------------------------------------
_C = CN()
_C.BASE_TASK_CONFIG_PATH = "habitat_extensions/config/zs_vlnce_task.yaml"
_C.TASK_CONFIG = CN()  # task_config will be stored as a config node
_C.TRAINER_NAME = "ZS-Evaluator"
_C.ENV_NAME = "VLNCEZeroShotEnv"
_C.SIMULATOR_GPU_IDS = [0]
_C.VIDEO_OPTION = []  # options: "disk", "tensorboard"
_C.VIDEO_DIR = "artifacts/runs/unscoped/video"
_C.TENSORBOARD_DIR = "artifacts/runs/unscoped/tensorboard"
_C.RESULTS_DIR = "artifacts/runs/unscoped/images/maps"
_C.KEYBOARD_CONTROL = 0
_C.SAVE_RGB = True
_C.LIVE_VIEW = True
_C.RGB_SAVE_DIR = "artifacts/runs/unscoped/images"
_C.ARTIFACTS_DIR = "./artifacts"

# -----------------------------------------------------------------------------
# MAP CONFIG
# -----------------------------------------------------------------------------
_C.MAP = CN()
_C.MAP.GROUNDING_DINO_CONFIG_PATH = "data/grounded_sam/GroundingDINO_SwinT_OGC.py"
_C.MAP.GROUNDING_DINO_CHECKPOINT_PATH = "data/grounded_sam/groundingdino_swint_ogc.pth"
_C.MAP.SAM_CHECKPOINT_PATH = "data/grounded_sam/sam_vit_h_4b8939.pth"
_C.MAP.RepViTSAM_CHECKPOINT_PATH = "data/grounded_sam/repvit_sam.pt"
_C.MAP.SAM_ENCODER_VERSION = "vit_h"
_C.MAP.BOX_THRESHOLD = 0.25
_C.MAP.TEXT_THRESHOLD = 0.25
_C.MAP.FRAME_WIDTH = 160
_C.MAP.FRAME_HEIGHT = 120
_C.MAP.MAP_RESOLUTION = 5
_C.MAP.MAP_SIZE_CM = 2400
_C.MAP.GLOBAL_DOWNSCALING = 2
_C.MAP.VISION_RANGE = 100
_C.MAP.DU_SCALE = 1
_C.MAP.CAT_PRED_THRESHOLD = 5.0
_C.MAP.EXP_PRED_THRESHOLD = 1.0
_C.MAP.MAP_PRED_THRESHOLD = 1.0
_C.MAP.MAX_SEM_CATEGORIES = 16
_C.MAP.CENTER_RESET_STEPS = 25
_C.MAP.MIN_Z = 2 # a lager min_z could lost some information on the floor, 2cm is ok
_C.MAP.VISUALIZE = False
_C.MAP.PRINT_IMAGES = False
_C.MAP.REPVITSAM = 0


# -----------------------------------------------------------------------------
# EVAL CONFIG
# -----------------------------------------------------------------------------
_C.EVAL = CN()
_C.EVAL.SPLIT = "val_unseen"  # The split to evaluate on
_C.EVAL.USE_CKPT_CONFIG = True
_C.EVAL.EPISODE_COUNT = 5000
_C.EVAL.SAVE_RESULTS = True

# Single-episode structured diagnostic trace.
_C.TRACE = CN()
_C.TRACE.ENABLED = True
_C.TRACE.FILENAME = "episode_trace.jsonl"
_C.TRACE.DIR = "artifacts/runs/unscoped/traces"

# Evidence gate rollout. Observe-only remains the compatibility default;
# shadow mode records recommendations but never applies them. Selective
# enforcement is restricted to typed recovery/interaction boundaries.
# terminal_enforced additionally applies schema-3 authority only to VA STOP.
_C.EVIDENCE_GATE = CN()
_C.EVIDENCE_GATE.MODE = "observe_only"
_C.EVIDENCE_GATE.POLICY_ID = "instruction_mismatch_shadow_gate"
_C.EVIDENCE_GATE.POLICY_VERSION = "1.1.0"
_C.EVIDENCE_GATE.TERMINAL_CONTINUITY_ENABLED = False
_C.EVIDENCE_GATE.TERMINAL_CONTINUITY_POLICY_ID = (
    "terminal_continuity_shadow_gate"
)
_C.EVIDENCE_GATE.TERMINAL_CONTINUITY_POLICY_VERSION = "3.0.0-alpha.1"
_C.EVIDENCE_GATE.TERMINAL_MAX_VERIFICATIONS = 1
_C.EVIDENCE_GATE.TERMINAL_MAX_DEFERRALS = 2
_C.EVIDENCE_GATE.TERMINAL_BENCHMARK_BEST_EFFORT = False

# Controlled instruction mismatch injection. Disabled by default so baseline
# evaluation remains unchanged.
_C.INJECTION = CN()
_C.INJECTION.ENABLED = False
_C.INJECTION.CONFIG_PATH = ""

# Evidence-only detector for repeated failure to observe an injected landmark.
# It emits a trace signal but does not alter navigation behavior.
_C.LANDMARK_NOT_OBSERVED = CN()
_C.LANDMARK_NOT_OBSERVED.ENABLED = False
_C.LANDMARK_NOT_OBSERVED.THRESHOLD = 3
_C.LANDMARK_NOT_OBSERVED.REQUIRED_SOURCES = 2
_C.LANDMARK_NOT_OBSERVED.REQUIRED_LOCATIONS = 2
_C.LANDMARK_NOT_OBSERVED.POSITIVE_CONFIRMATION_THRESHOLD = 3
_C.LANDMARK_NOT_OBSERVED.RELEVANCE_LANDMARK_ROLE = "injected_landmark"
_C.LANDMARK_NOT_OBSERVED.FORCE_AT_ELIGIBILITY_BOUNDARY = False
_C.LANDMARK_NOT_OBSERVED.FORCE_AT_REPLAY_EXHAUSTION = False
_C.LANDMARK_NOT_OBSERVED.MAX_CONSECUTIVE_VISUAL_INDETERMINATE = 3

_C.ATOMIC_VISUAL_VERIFICATION = CN()
_C.ATOMIC_VISUAL_VERIFICATION.ENABLED = False
_C.ATOMIC_VISUAL_VERIFICATION.POSITION_BUCKET_CELLS = 20

# Recovery is separate from detection so the detector can be evaluated without
# changing navigation behavior.
_C.LANDMARK_MISMATCH_RECOVERY = CN()
_C.LANDMARK_MISMATCH_RECOVERY.ENABLED = False

_C.DIALOGUE_RECOVERY = CN()
_C.DIALOGUE_RECOVERY.ENABLED = False
_C.DIALOGUE_RECOVERY.PROVIDER = "scripted"
_C.DIALOGUE_RECOVERY.MAX_QUESTIONS = 3
_C.DIALOGUE_RECOVERY.MAX_EXECUTION_STEPS = 150
_C.DIALOGUE_RECOVERY.TRUST_ANSWER = False

# EXP-050 failure-localization controls. Disabled outside explicitly
# registered diagnostic Runs so production recovery semantics are unchanged.
_C.RECOVERY_DIAGNOSTIC = CN()
_C.RECOVERY_DIAGNOSTIC.MODE = "off"
_C.RECOVERY_DIAGNOSTIC.STUCK_WINDOW = 12
_C.RECOVERY_DIAGNOSTIC.STUCK_MIN_DISPLACEMENT_METERS = 0.2

# Strict LA/VA decision replay. Prefix mode switches back to live models after
# recovery activation so treatment can affect subsequent decisions.
_C.DECISION_REPLAY = CN()
_C.DECISION_REPLAY.ENABLED = False
_C.DECISION_REPLAY.TRACE_PATH = ""
_C.DECISION_REPLAY.MODE = "prefix_until_recovery"
_C.DECISION_REPLAY.END_AFTER_TERMINAL_DEFERRAL = False
_C.DECISION_REPLAY.SUBSTITUTE_TODO_LANDMARK = False
_C.DECISION_REPLAY.STRICT_STEPS = True


def purge_keys(config: CN, keys: List[str]) -> None:
    for k in keys:
        del config[k]
        config.register_deprecated_key(k)


def get_config(
    config_paths: Optional[Union[List[str], str]] = None,
    opts: Optional[list] = None,
) -> CN:
    r"""Create a unified config with default values. Initialized from the
    habitat_baselines default config. Overwritten by values from
    `config_paths` and overwritten by options from `opts`.
    Args:
        config_paths: List of config paths or string that contains comma
        separated list of config paths.
        opts: Config options (keys, values) in a list (e.g., passed from
        command line into the config. For example, `opts = ['FOO.BAR',
        0.5]`. Argument can be used for parameter sweeping or quick tests.
    """
    config = CN()
    config.merge_from_other_cfg(habitat_baselines.config.default._C)
    purge_keys(config, ["SIMULATOR_GPU_ID", "TEST_EPISODE_COUNT"])
    config.merge_from_other_cfg(_C.clone())

    if config_paths:
        if isinstance(config_paths, str):
            if CONFIG_FILE_SEPARATOR in config_paths:
                config_paths = config_paths.split(CONFIG_FILE_SEPARATOR)
            else:
                config_paths = [config_paths]

        prev_task_config = ""
        for config_path in config_paths:
            config.merge_from_file(config_path)
            if config.BASE_TASK_CONFIG_PATH != prev_task_config:
                config.TASK_CONFIG = get_task_config(
                    config.BASE_TASK_CONFIG_PATH
                )
                prev_task_config = config.BASE_TASK_CONFIG_PATH

    if opts:
        config.CMD_TRAILING_OPTS = opts
        config.merge_from_list(opts)

    config.freeze()
    return config
