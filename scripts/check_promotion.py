"""CI promotion gate: refuse to ship an image whose model did not pass the MLflow gate.

Reads models/metadata.json (written by src/train/train_mlflow.py) and exits
non-zero if the model was not promoted or its AUC is below the minimum.

    python scripts/check_promotion.py [path/to/metadata.json]
"""

import json
import sys
from pathlib import Path

MIN_AUC = 0.70  # must match MIN_AUC in src/train/train_mlflow.py
REQUIRED = ["auc", "f1", "promotion_status", "run_id"]


def main() -> int:
    path = Path(sys.argv[1] if len(sys.argv) > 1 else "models/metadata.json")
    model_file = path.parent / "model.joblib"

    if not path.is_file() or not model_file.is_file():
        print(f"GATE FAILED: {path} or {model_file} is missing. "
              "Run `python -m src.train.train_mlflow` and commit the promoted model.")
        return 1

    meta = json.loads(path.read_text())
    missing = [key for key in REQUIRED if key not in meta]
    if missing:
        print(f"GATE FAILED: metadata is missing {missing}")
        return 1

    name = meta.get("model_name") or meta.get("model") or "unknown"

    if meta["promotion_status"] != "PROMOTED":
        print(f"GATE FAILED: promotion_status is {meta['promotion_status']!r}, expected 'PROMOTED'")
        return 1

    if float(meta["auc"]) < MIN_AUC:
        print(f"GATE FAILED: AUC {meta['auc']} is below the minimum {MIN_AUC}")
        return 1

    print(f"GATE PASSED: {name} (run {meta['run_id'][:8]}) "
          f"AUC {meta['auc']} >= {MIN_AUC}, F1 {meta['f1']}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
