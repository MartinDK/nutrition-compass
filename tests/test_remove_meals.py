"""Unit tests for the deterministic scripts/remove_meals.py CLI tool."""

from __future__ import annotations

from contextlib import redirect_stderr, redirect_stdout
from io import StringIO
import json
from pathlib import Path
import tempfile
import unittest

from scripts import remove_meals


def make_fixture_ingredients() -> dict:
    """Return an isolated ingredients fixture with shared and meal-specific entries."""
    return {
        "schema_version": "1.0",
        "source": "In-memory test fixture",
        "ingredients": [
            {
                "id": "oats",
                "name": "Rolled oats (dry)",
                "category": "grains_and_legumes",
                "shopping_category": "Pantry & Grains",
                "default_unit": "g",
                "per_100g": {"kcal": 374, "protein_g": 13.0, "carbs_g": 58.0, "fat_g": 7.5, "fibre_g": 10.0},
            },
            {
                "id": "milk",
                "name": "Reduced-fat milk",
                "category": "dairy_and_alternatives",
                "shopping_category": "Dairy & Eggs",
                "default_unit": "ml",
                "density_g_per_ml": 1.03,
                "per_100g": {"kcal": 47, "protein_g": 3.6, "carbs_g": 5.0, "fat_g": 1.4, "fibre_g": 0.0},
            },
            {
                "id": "chicken",
                "name": "Chicken breast fillet (raw)",
                "category": "protein",
                "shopping_category": "Meat & Poultry",
                "default_unit": "g",
                "per_100g": {"kcal": 110, "protein_g": 22.5, "carbs_g": 0.0, "fat_g": 2.2, "fibre_g": 0.0},
            },
            {
                "id": "rice",
                "name": "Brown rice (dry)",
                "category": "grains_and_legumes",
                "shopping_category": "Pantry & Grains",
                "default_unit": "g",
                "per_100g": {"kcal": 362, "protein_g": 7.5, "carbs_g": 73.0, "fat_g": 2.7, "fibre_g": 3.5},
            },
            {
                "id": "cumin",
                "name": "Ground cumin",
                "category": "herbs_and_spices",
                "shopping_category": "Condiments & Spices",
                "default_unit": "g",
                "per_100g": {"kcal": 375, "protein_g": 17.8, "carbs_g": 33.7, "fat_g": 22.3, "fibre_g": 10.5},
            },
            {
                "id": "broccoli",
                "name": "Broccoli",
                "category": "produce",
                "shopping_category": "Produce",
                "default_unit": "g",
                "per_100g": {"kcal": 32, "protein_g": 3.3, "carbs_g": 2.0, "fat_g": 0.4, "fibre_g": 3.3},
            },
        ],
    }


def make_fixture_meals() -> dict:
    """Return an isolated meals fixture exercising shared and unique ingredients."""
    return {
        "schema_version": "1.0",
        "meals": [
            {
                "id": "protein_oats",
                "name": "Protein Oats",
                "meal_type": "breakfast",
                "season": "all",
                "batch_friendly": False,
                "default_servings": 1,
                "ingredients": [
                    {"ingredient_id": "oats", "quantity": 60, "unit": "g"},
                    {"ingredient_id": "milk", "quantity": 200, "unit": "ml"},
                ],
                "instructions": ["Mix oats and milk."],
            },
            {
                "id": "spiced_chicken_bowl",
                "name": "Spiced Chicken & Rice Bowl",
                "meal_type": "lunch",
                "season": "summer",
                "batch_friendly": True,
                "default_servings": 1,
                "ingredients": [
                    {"ingredient_id": "chicken", "quantity": 150, "unit": "g"},
                    {"ingredient_id": "rice", "quantity": 60, "unit": "g"},
                    {"ingredient_id": "cumin", "quantity": 3, "unit": "g"},
                ],
                "instructions": ["Cook rice and pan-sear spiced chicken."],
            },
            {
                "id": "roast_chicken_dinner",
                "name": "Roast Chicken, Rice & Broccoli",
                "meal_type": "dinner",
                "season": "all",
                "batch_friendly": False,
                "default_servings": 1,
                "ingredients": [
                    {"ingredient_id": "chicken", "quantity": 160, "unit": "g"},
                    {"ingredient_id": "rice", "quantity": 70, "unit": "g"},
                    {"ingredient_id": "broccoli", "quantity": 100, "unit": "g"},
                ],
                "instructions": ["Roast chicken and serve with rice and steamed broccoli."],
            },
        ],
    }


def make_fixture_weekly_plan() -> dict:
    """Return an isolated weekly plan referencing fixture meals across slots."""
    return {
        "schema_version": "1.0",
        "week_start_date": "2026-12-07",
        "notes": "Isolated test week",
        "days": [
            {
                "date": "2026-12-07",
                "day_of_week": "monday",
                "meals": [
                    {
                        "slot": "breakfast",
                        "meal_id": "protein_oats",
                        "personal_servings": 1,
                        "household_multiplier": 1,
                        "is_leftover": False,
                    },
                    {
                        "slot": "lunch",
                        "meal_id": "spiced_chicken_bowl",
                        "personal_servings": 1,
                        "household_multiplier": 2,
                        "is_leftover": False,
                    },
                    {
                        "slot": "dinner",
                        "meal_id": "roast_chicken_dinner",
                        "personal_servings": 1,
                        "household_multiplier": 3,
                        "is_leftover": False,
                    },
                ],
            },
            {
                "date": "2026-12-08",
                "day_of_week": "tuesday",
                "meals": [
                    {
                        "slot": "breakfast",
                        "meal_id": "protein_oats",
                        "personal_servings": 1,
                        "household_multiplier": 1,
                        "is_leftover": False,
                    },
                    {
                        "slot": "lunch",
                        "meal_id": "spiced_chicken_bowl",
                        "personal_servings": 1,
                        "household_multiplier": 0,
                        "is_leftover": True,
                    },
                    {
                        "slot": "dinner",
                        "meal_id": "roast_chicken_dinner",
                        "personal_servings": 1,
                        "household_multiplier": 3,
                        "is_leftover": False,
                    },
                ],
            },
        ],
    }


def write_fixture_dir(temp_dir: Path, *, include_weekly_plan: bool = True) -> None:
    """Write isolated fixture JSON files into a temporary directory."""
    (temp_dir / "ingredients.json").write_text(
        json.dumps(make_fixture_ingredients(), indent=2) + "\n",
        encoding="utf-8",
    )
    (temp_dir / "meals.json").write_text(
        json.dumps(make_fixture_meals(), indent=2) + "\n",
        encoding="utf-8",
    )
    if include_weekly_plan:
        (temp_dir / "weekly-plan.json").write_text(
            json.dumps(make_fixture_weekly_plan(), indent=2) + "\n",
            encoding="utf-8",
        )


class TestRemoveMealsTool(unittest.TestCase):
    """Test deterministic meal removal, orphan pruning, plan reporting, dry-run, and errors."""

    def test_remove_meal_keeps_shared_and_deletes_orphaned_ingredients(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            data_dir = Path(tmp)
            write_fixture_dir(data_dir)
            original_plan = (data_dir / "weekly-plan.json").read_text(encoding="utf-8")

            stdout = StringIO()
            stderr = StringIO()
            with redirect_stdout(stdout), redirect_stderr(stderr):
                exit_code = remove_meals.main(["--data-dir", str(data_dir), "spiced_chicken_bowl"])

            self.assertEqual(exit_code, 0)
            self.assertEqual(stderr.getvalue(), "")

            updated_meals = json.loads((data_dir / "meals.json").read_text(encoding="utf-8"))
            updated_ingredients = json.loads(
                (data_dir / "ingredients.json").read_text(encoding="utf-8")
            )

            remaining_meal_ids = [meal["id"] for meal in updated_meals["meals"]]
            remaining_ing_ids = [ing["id"] for ing in updated_ingredients["ingredients"]]

            self.assertEqual(remaining_meal_ids, ["protein_oats", "roast_chicken_dinner"])
            # cumin was used only by spiced_chicken_bowl -> deleted
            self.assertNotIn("cumin", remaining_ing_ids)
            # chicken and rice are still used by roast_chicken_dinner -> kept
            self.assertEqual(remaining_ing_ids, ["oats", "milk", "chicken", "rice", "broccoli"])
            # weekly-plan.json must remain untouched
            self.assertEqual(
                (data_dir / "weekly-plan.json").read_text(encoding="utf-8"),
                original_plan,
            )

            output = stdout.getvalue()
            self.assertIn("spiced_chicken_bowl — Spiced Chicken & Rice Bowl", output)
            self.assertIn("cumin — Ground cumin", output)
            self.assertIn("2026-12-07 (monday) | lunch | spiced_chicken_bowl", output)
            self.assertIn("2026-12-08 (tuesday) | lunch | spiced_chicken_bowl (leftover)", output)

    def test_remove_multiple_meals_prunes_ingredients_shared_only_between_them(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            data_dir = Path(tmp)
            write_fixture_dir(data_dir)

            stdout = StringIO()
            with redirect_stdout(stdout):
                exit_code = remove_meals.main(
                    ["--data-dir", str(data_dir), "spiced_chicken_bowl", "roast_chicken_dinner"]
                )

            self.assertEqual(exit_code, 0)
            updated_meals = json.loads((data_dir / "meals.json").read_text(encoding="utf-8"))
            updated_ingredients = json.loads(
                (data_dir / "ingredients.json").read_text(encoding="utf-8")
            )

            self.assertEqual([m["id"] for m in updated_meals["meals"]], ["protein_oats"])
            # chicken, rice, cumin, and broccoli are all orphaned now; oats and milk remain.
            self.assertEqual([i["id"] for i in updated_ingredients["ingredients"]], ["oats", "milk"])
            output = stdout.getvalue()
            self.assertIn("Removed meals (2):", output)
            self.assertIn("Pruned orphaned ingredients (4):", output)
            self.assertIn("Affected weekly-plan.json slots (4):", output)

    def test_dry_run_reports_changes_without_modifying_files(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            data_dir = Path(tmp)
            write_fixture_dir(data_dir)
            meals_before = (data_dir / "meals.json").read_text(encoding="utf-8")
            ingredients_before = (data_dir / "ingredients.json").read_text(encoding="utf-8")
            plan_before = (data_dir / "weekly-plan.json").read_text(encoding="utf-8")

            stdout = StringIO()
            with redirect_stdout(stdout):
                exit_code = remove_meals.main(
                    ["--data-dir", str(data_dir), "--dry-run", "spiced_chicken_bowl"]
                )

            self.assertEqual(exit_code, 0)
            self.assertEqual((data_dir / "meals.json").read_text(encoding="utf-8"), meals_before)
            self.assertEqual(
                (data_dir / "ingredients.json").read_text(encoding="utf-8"),
                ingredients_before,
            )
            self.assertEqual(
                (data_dir / "weekly-plan.json").read_text(encoding="utf-8"),
                plan_before,
            )

            output = stdout.getvalue()
            self.assertIn("[DRY RUN]", output)
            self.assertIn("spiced_chicken_bowl — Spiced Chicken & Rice Bowl", output)
            self.assertIn("cumin — Ground cumin", output)
            self.assertIn("2026-12-07 (monday) | lunch | spiced_chicken_bowl", output)

    def test_unknown_meal_id_fails_cleanly_without_modifying_files(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            data_dir = Path(tmp)
            write_fixture_dir(data_dir)
            meals_before = (data_dir / "meals.json").read_text(encoding="utf-8")
            ingredients_before = (data_dir / "ingredients.json").read_text(encoding="utf-8")

            stdout = StringIO()
            stderr = StringIO()
            with redirect_stdout(stdout), redirect_stderr(stderr):
                exit_code = remove_meals.main(
                    ["--data-dir", str(data_dir), "spiced_chicken_bowl", "nonexistent_meal"]
                )

            self.assertEqual(exit_code, 1)
            self.assertEqual(stdout.getvalue(), "")
            self.assertIn("nonexistent_meal", stderr.getvalue())
            # Must not modify anything when any requested meal_id is invalid
            self.assertEqual((data_dir / "meals.json").read_text(encoding="utf-8"), meals_before)
            self.assertEqual(
                (data_dir / "ingredients.json").read_text(encoding="utf-8"),
                ingredients_before,
            )

    def test_missing_weekly_plan_is_handled_gracefully(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            data_dir = Path(tmp)
            write_fixture_dir(data_dir, include_weekly_plan=False)

            stdout = StringIO()
            with redirect_stdout(stdout):
                exit_code = remove_meals.main(["--data-dir", str(data_dir), "protein_oats"])

            self.assertEqual(exit_code, 0)
            output = stdout.getvalue()
            self.assertIn("No weekly-plan.json found", output)
            self.assertIn("oats — Rolled oats (dry)", output)
            self.assertIn("milk — Reduced-fat milk", output)

    def test_duplicate_requested_meal_ids_are_deduplicated(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            data_dir = Path(tmp)
            write_fixture_dir(data_dir)

            stdout = StringIO()
            with redirect_stdout(stdout):
                exit_code = remove_meals.main(
                    ["--data-dir", str(data_dir), "spiced_chicken_bowl", "spiced_chicken_bowl"]
                )

            self.assertEqual(exit_code, 0)
            self.assertIn("Removed meals (1):", stdout.getvalue())


if __name__ == "__main__":
    unittest.main()
