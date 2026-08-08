from eval_scripts.aggregate_exp040 import main
from eval_scripts.exp009_common import ROOT


if __name__ == "__main__":
    main(
        ROOT / "experiment_protocols/exp048_recovery_isolation.json",
        "EXP-048",
        "exp048",
    )
