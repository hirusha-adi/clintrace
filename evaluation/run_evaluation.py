from __future__ import annotations

import argparse
from pathlib import Path

from app.db.session import SessionLocal
from app.services.evaluation import run_evaluation


def main() -> None:
    parser = argparse.ArgumentParser(description="Run ClinTrace evaluation harness")
    parser.add_argument(
        "--dataset",
        type=Path,
        default=Path(__file__).resolve().parents[1] / "datasets" / "smoke.yaml",
    )
    args = parser.parse_args()
    with SessionLocal() as session:
        result = run_evaluation(session, dataset_path=args.dataset)
    print(result)


if __name__ == "__main__":
    main()
