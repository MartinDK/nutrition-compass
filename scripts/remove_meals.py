#!/usr/bin/env python3
"""Deterministically remove meals from data/meals.json and prune orphaned ingredients.

Uses the Python standard library only. Validates that all requested meal IDs exist
before mutating any file, removes those meals, deletes unreferenced ingredients from
data/ingredients.json, and inspects data/weekly-plan.json (without modifying it) to
report any scheduled slots that now require replacement.
"""

from __future__ import annotations

import argparse
from copy import deepcopy
import json
from pathlib import Path
import sys
from typing import Any, Sequence

try:
    from scripts import nutrition_engine
except ImportError:
    import nutrition_engine  # type: ignore[no-redef]


REPO_ROOT = Path(__file__).resolve().parent.parent
DEFAULT_DATA_DIR = REPO_ROOT / "data"


class MealRemovalError(ValueError):
    """Raised when meal removal inputs fail validation."""


def _write_json_file(path: Path, data: dict[str, Any]) -> None:
    """Write a JSON object to disk using the repository's canonical formatting."""
    with path.open("w", encoding="utf-8") as handle:
        json.dump(data, handle, indent=2, ensure_ascii=False)
        handle.write("\n")


def find_affected_weekly_plan_slots(
    weekly_plan_data: dict[str, Any] | None,
    removed_meal_ids: set[str],
) -> list[dict[str, Any]]:
    """Inspect weekly-plan.json data and return slots referencing any removed meal_id."""
    if not weekly_plan_data:
        return []

    days = weekly_plan_data.get("days")
    if not isinstance(days, list):
        raise MealRemovalError("Weekly plan data must contain a 'days' list.")

    affected: list[dict[str, Any]] = []
    for day in days:
        if not isinstance(day, dict):
            continue
        day_date = str(day.get("date", ""))
        day_of_week = str(day.get("day_of_week", ""))
        scheduled_meals = day.get("meals", [])
        if not isinstance(scheduled_meals, list):
            continue

        for entry in scheduled_meals:
            if not isinstance(entry, dict):
                continue
            meal_id = entry.get("meal_id")
            if meal_id in removed_meal_ids:
                slot = str(entry.get("slot", ""))
                affected.append(
                    {
                        "date": day_date,
                        "day_of_week": day_of_week,
                        "meal_type": slot,
                        "slot": slot,
                        "meal_id": meal_id,
                        "household_multiplier": entry.get("household_multiplier"),
                        "is_leftover": bool(entry.get("is_leftover", False)),
                    }
                )

    return affected


def compute_meal_removal(
    meals_data: dict[str, Any],
    ingredients_data: dict[str, Any],
    meal_ids: Sequence[str],
    weekly_plan_data: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Compute updated meals/ingredients payloads and affected weekly-plan slots.

    Validates all requested meal IDs exist before computing any removals. Does not
    mutate the input dictionaries.
    """
    if not meal_ids:
        raise MealRemovalError("At least one meal_id must be provided.")

    raw_meals = meals_data.get("meals")
    if not isinstance(raw_meals, list):
        raise MealRemovalError("Meals data must contain a 'meals' list.")

    raw_ingredients = ingredients_data.get("ingredients")
    if not isinstance(raw_ingredients, list):
        raise MealRemovalError("Ingredients data must contain an 'ingredients' list.")

    meals_by_id: dict[str, dict[str, Any]] = {}
    for meal in raw_meals:
        if isinstance(meal, dict) and isinstance(meal.get("id"), str):
            meals_by_id[meal["id"]] = meal

    # Deduplicate requested meal IDs while preserving CLI argument order.
    requested_ids: list[str] = []
    seen_ids: set[str] = set()
    for meal_id in meal_ids:
        cleaned = meal_id.strip()
        if not cleaned:
            raise MealRemovalError("Requested meal_id cannot be empty.")
        if cleaned not in seen_ids:
            seen_ids.add(cleaned)
            requested_ids.append(cleaned)

    missing_ids = [meal_id for meal_id in requested_ids if meal_id not in meals_by_id]
    if missing_ids:
        missing_str = ", ".join(missing_ids)
        raise MealRemovalError(f"Unknown meal_id(s) not found in meals.json: {missing_str}")

    remove_set = set(requested_ids)

    removed_meals: list[dict[str, str]] = []
    remaining_meals: list[dict[str, Any]] = []
    for meal in raw_meals:
        meal_id = meal.get("id")
        if meal_id in remove_set:
            removed_meals.append(
                {
                    "id": str(meal_id),
                    "name": str(meal.get("name", meal_id)),
                }
            )
        else:
            remaining_meals.append(deepcopy(meal))

    active_ingredient_ids: set[str] = set()
    for meal in remaining_meals:
        for ing_entry in meal.get("ingredients", []):
            if isinstance(ing_entry, dict) and isinstance(ing_entry.get("ingredient_id"), str):
                active_ingredient_ids.add(ing_entry["ingredient_id"])

    pruned_ingredients: list[dict[str, str]] = []
    remaining_ingredients: list[dict[str, Any]] = []
    for ingredient in raw_ingredients:
        ingredient_id = ingredient.get("id")
        if ingredient_id not in active_ingredient_ids:
            pruned_ingredients.append(
                {
                    "id": str(ingredient_id),
                    "name": str(ingredient.get("name", ingredient_id)),
                }
            )
        else:
            remaining_ingredients.append(deepcopy(ingredient))

    updated_meals_data = deepcopy(meals_data)
    updated_meals_data["meals"] = remaining_meals

    updated_ingredients_data = deepcopy(ingredients_data)
    updated_ingredients_data["ingredients"] = remaining_ingredients

    affected_slots = find_affected_weekly_plan_slots(weekly_plan_data, remove_set)

    return {
        "updated_meals_data": updated_meals_data,
        "updated_ingredients_data": updated_ingredients_data,
        "removed_meals": removed_meals,
        "pruned_ingredients": pruned_ingredients,
        "affected_slots": affected_slots,
        "remaining_meal_count": len(remaining_meals),
        "remaining_ingredient_count": len(remaining_ingredients),
    }


def remove_meals_in_dir(
    data_dir: Path | str,
    meal_ids: Sequence[str],
    *,
    dry_run: bool = False,
) -> dict[str, Any]:
    """Load JSON files from data_dir, remove meals/orphans, and inspect weekly-plan.json."""
    base = Path(data_dir)
    meals_path = base / "meals.json"
    ingredients_path = base / "ingredients.json"
    weekly_plan_path = base / "weekly-plan.json"

    meals_data = nutrition_engine.load_json_file(meals_path)
    ingredients_data = nutrition_engine.load_json_file(ingredients_path)
    weekly_plan_exists = weekly_plan_path.exists()
    weekly_plan_data = (
        nutrition_engine.load_json_file(weekly_plan_path) if weekly_plan_exists else None
    )

    result = compute_meal_removal(
        meals_data,
        ingredients_data,
        meal_ids,
        weekly_plan_data=weekly_plan_data,
    )
    result["weekly_plan_exists"] = weekly_plan_exists
    result["dry_run"] = dry_run

    if not dry_run:
        _write_json_file(meals_path, result["updated_meals_data"])
        _write_json_file(ingredients_path, result["updated_ingredients_data"])

    return result


def format_summary(result: dict[str, Any]) -> str:
    """Format a clear human-readable summary of removals, pruned ingredients, and plan impact."""
    dry_run = bool(result.get("dry_run", False))
    weekly_plan_exists = bool(result.get("weekly_plan_exists", True))
    removed_meals: list[dict[str, str]] = result["removed_meals"]
    pruned_ingredients: list[dict[str, str]] = result["pruned_ingredients"]
    affected_slots: list[dict[str, Any]] = result["affected_slots"]

    lines: list[str] = []
    if dry_run:
        lines.append("[DRY RUN] No files were modified.")
        lines.append("")

    meal_heading = "Meals to remove" if dry_run else "Removed meals"
    lines.append(f"{meal_heading} ({len(removed_meals)}):")
    for meal in removed_meals:
        lines.append(f"  - {meal['id']} — {meal['name']}")

    lines.append("")
    ing_heading = "Orphaned ingredients to prune" if dry_run else "Pruned orphaned ingredients"
    lines.append(f"{ing_heading} ({len(pruned_ingredients)}):")
    if pruned_ingredients:
        for ingredient in pruned_ingredients:
            lines.append(f"  - {ingredient['id']} — {ingredient['name']}")
    else:
        lines.append("  - None")

    lines.append("")
    lines.append(f"Affected weekly-plan.json slots ({len(affected_slots)}):")
    if not weekly_plan_exists:
        lines.append("  - No weekly-plan.json found (no slots affected).")
    elif affected_slots:
        for slot in affected_slots:
            extra_parts: list[str] = []
            if slot.get("is_leftover"):
                extra_parts.append("leftover")
            elif slot.get("household_multiplier") is not None:
                extra_parts.append(f"household_multiplier={slot['household_multiplier']}")
            extra = f" ({', '.join(extra_parts)})" if extra_parts else ""
            lines.append(
                f"  - {slot['date']} ({slot['day_of_week']}) | {slot['meal_type']} | "
                f"{slot['meal_id']}{extra}"
            )
    else:
        lines.append("  - None")

    lines.append("")
    lines.append(
        f"Remaining library: {result['remaining_meal_count']} meals, "
        f"{result['remaining_ingredient_count']} ingredients."
    )
    return "\n".join(lines)


def build_arg_parser() -> argparse.ArgumentParser:
    """Create the CLI argument parser."""
    parser = argparse.ArgumentParser(
        description=(
            "Deterministically remove one or more meals from data/meals.json, "
            "prune unreferenced ingredients from data/ingredients.json, and "
            "report any affected slots in data/weekly-plan.json."
        )
    )
    parser.add_argument(
        "meal_ids",
        nargs="+",
        metavar="meal_id",
        help="One or more meal IDs from data/meals.json to remove.",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Validate and report changes without modifying any files on disk.",
    )
    parser.add_argument(
        "--data-dir",
        type=Path,
        default=DEFAULT_DATA_DIR,
        help="Directory containing meals.json, ingredients.json, and optional weekly-plan.json.",
    )
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    """CLI entry point."""
    args = build_arg_parser().parse_args(argv)
    try:
        result = remove_meals_in_dir(args.data_dir, args.meal_ids, dry_run=args.dry_run)
    except (FileNotFoundError, MealRemovalError, nutrition_engine.NutritionEngineError) as exc:
        print(f"Error removing meals: {exc}", file=sys.stderr)
        return 1

    print(format_summary(result))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
