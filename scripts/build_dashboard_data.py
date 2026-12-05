#!/usr/bin/env python3
"""Build derived dashboard/dashboard-data.json from data/ using nutrition_engine."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
import sys
from typing import Sequence

try:
    from scripts import nutrition_engine
except ImportError:
    import nutrition_engine  # type: ignore[no-redef]


REPO_ROOT = Path(__file__).resolve().parent.parent
DEFAULT_DATA_DIR = REPO_ROOT / "data"
DEFAULT_OUTPUT_PATH = REPO_ROOT / "dashboard" / "dashboard-data.json"


def build_arg_parser() -> argparse.ArgumentParser:
    """Create the CLI argument parser."""
    parser = argparse.ArgumentParser(
        description=(
            "Run the Nutrition Compass calculation engine against data/ and write "
            "the derived dashboard/dashboard-data.json file."
        )
    )
    parser.add_argument(
        "--data-dir",
        type=Path,
        default=DEFAULT_DATA_DIR,
        help="Directory containing ingredients.json, meals.json, preferences.json, and weekly-plan.json.",
    )
    parser.add_argument(
        "--output",
        type=Path,
        default=DEFAULT_OUTPUT_PATH,
        help="Destination path for the derived dashboard-data.json file.",
    )
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    """CLI entry point. Exits cleanly (0) if weekly-plan.json does not exist yet."""
    args = build_arg_parser().parse_args(argv)
    data_dir: Path = args.data_dir
    output_path: Path = args.output
    weekly_plan_path = data_dir / "weekly-plan.json"

    if not weekly_plan_path.exists():
        print(
            f"No weekly plan found at {weekly_plan_path}. "
            "Create data/weekly-plan.json first, then re-run this script to generate "
            f"{output_path}."
        )
        return 0

    try:
        payload = nutrition_engine.load_and_build_dashboard_payload(data_dir)
    except (FileNotFoundError, nutrition_engine.NutritionEngineError) as exc:
        print(f"Error building dashboard data: {exc}", file=sys.stderr)
        return 1

    output_path.parent.mkdir(parents=True, exist_ok=True)
    with output_path.open("w", encoding="utf-8") as handle:
        json.dump(payload, handle, indent=2, ensure_ascii=False)
        handle.write("\n")

    weekly_status = payload["weekly_summary"]["target_comparison"]["status"]
    shopping_count = payload["shopping_list"]["total_items"]
    batch_count = len(payload["batch_prep_summary"])
    print(
        f"Wrote {output_path} "
        f"(week starting {payload['plan_metadata']['week_start_date']}, "
        f"weekly target status: {weekly_status}, "
        f"{shopping_count} shopping items, {batch_count} batch-prep meals)."
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
