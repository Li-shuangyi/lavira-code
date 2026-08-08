from eval_scripts.aggregate_exp040 import main
from eval_scripts.exp009_common import ROOT


if __name__ == "__main__":
    main(
        ROOT / "experiment_protocols/exp047_boundary_ask_isolation.json",
        "EXP-047",
        "exp047",
    )
