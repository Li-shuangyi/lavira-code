from eval_scripts.aggregate_exp040 import main
from eval_scripts.exp009_common import ROOT


if __name__ == "__main__":
    main(
        ROOT / "experiment_protocols/exp049_trusted_answer_recovery.json",
        "EXP-049",
        "exp049",
    )
