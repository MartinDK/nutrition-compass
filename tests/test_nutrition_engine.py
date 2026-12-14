"""Unit tests for the Nutrition Compass calculation engine and CLI builder."""

from __future__ import annotations

from contextlib import redirect_stdout
from copy import deepcopy
from io import StringIO
from pathlib import Path
import unittest

from scripts import build_dashboard_data
from scripts import nutrition_engine as engine


REPO_ROOT = Path(__file__).resolve().parent.parent
DATA_DIR = REPO_ROOT / "data"


def make_fixture_ingredients() -> dict:
    """Return an in-memory ingredients fixture with solid, liquid, and pantry items."""
    return {
        "schema_version": "1.0",
        "source": "In-memory test fixture",
        "ingredients": [
            {
                "id": "oats",
                "name": "Rolled oats",
                "category": "grains_and_legumes",
                "shopping_category": "Pantry & Grains",
                "default_unit": "g",
                "per_100g": {
                    "kcal": 400.0,
                    "protein_g": 15.0,
                    "carbs_g": 60.0,
                    "fat_g": 8.0,
                    "fibre_g": 10.0,
                },
            },
            {
                "id": "milk",
                "name": "Reduced-fat milk",
                "category": "dairy_and_alternatives",
                "shopping_category": "Dairy & Eggs",
                "default_unit": "ml",
                "density_g_per_ml": 1.03,
                "per_100g": {
                    "kcal": 50.0,
                    "protein_g": 4.0,
                    "carbs_g": 5.0,
                    "fat_g": 1.5,
                    "fibre_g": 0.0,
                },
            },
            {
                "id": "chicken",
                "name": "Chicken breast (raw)",
                "category": "protein",
                "shopping_category": "Meat & Poultry",
                "default_unit": "g",
                "per_100g": {
                    "kcal": 110.0,
                    "protein_g": 23.0,
                    "carbs_g": 0.0,
                    "fat_g": 2.0,
                    "fibre_g": 0.0,
                },
            },
            {
                "id": "rice",
                "name": "Brown rice (dry)",
                "category": "grains_and_legumes",
                "shopping_category": "Pantry & Grains",
                "default_unit": "g",
                "per_100g": {
                    "kcal": 360.0,
                    "protein_g": 8.0,
                    "carbs_g": 75.0,
                    "fat_g": 3.0,
                    "fibre_g": 4.0,
                },
            },
            {
                "id": "olive_oil",
                "name": "Extra virgin olive oil",
                "category": "fats_and_oils",
                "shopping_category": "Condiments & Spices",
                "default_unit": "ml",
                "density_g_per_ml": 0.92,
                "per_100g": {
                    "kcal": 884.0,
                    "protein_g": 0.0,
                    "carbs_g": 0.0,
                    "fat_g": 100.0,
                    "fibre_g": 0.0,
                },
            },
            {
                "id": "cumin",
                "name": "Ground cumin",
                "category": "herbs_and_spices",
                "shopping_category": "Condiments & Spices",
                "default_unit": "g",
                "per_100g": {
                    "kcal": 375.0,
                    "protein_g": 18.0,
                    "carbs_g": 34.0,
                    "fat_g": 22.0,
                    "fibre_g": 10.0,
                },
            },
            {
                "id": "broccoli",
                "name": "Broccoli",
                "category": "produce",
                "shopping_category": "Produce",
                "default_unit": "g",
                "per_100g": {
                    "kcal": 30.0,
                    "protein_g": 3.0,
                    "carbs_g": 2.0,
                    "fat_g": 0.5,
                    "fibre_g": 4.0,
                },
            },
            {
                "id": "whey",
                "name": "Whey protein powder",
                "category": "protein",
                "shopping_category": "Pantry & Grains",
                "default_unit": "g",
                "per_100g": {
                    "kcal": 400.0,
                    "protein_g": 80.0,
                    "carbs_g": 8.0,
                    "fat_g": 5.0,
                    "fibre_g": 0.0,
                },
            },
        ],
    }


def make_fixture_meals() -> dict:
    """Return an in-memory meals fixture covering batch, non-batch, and multi-serve recipes."""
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
                "prep_time_min": 5,
                "ingredients": [
                    {"ingredient_id": "oats", "quantity": 100, "unit": "g"},
                    {"ingredient_id": "milk", "quantity": 200, "unit": "ml"},
                    {"ingredient_id": "whey", "quantity": 40, "unit": "g"},
                ],
                "instructions": ["Mix oats, milk, and whey.", "Serve chilled."],
            },
            {
                "id": "chicken_rice_bowl",
                "name": "Spiced Chicken Rice Bowl",
                "meal_type": "lunch",
                "season": "all",
                "batch_friendly": True,
                "default_servings": 2,
                "prep_time_min": 25,
                "ingredients": [
                    {"ingredient_id": "chicken", "quantity": 400, "unit": "g", "prep_note": "diced"},
                    {"ingredient_id": "rice", "quantity": 200, "unit": "g"},
                    {"ingredient_id": "broccoli", "quantity": 300, "unit": "g", "prep_note": "florets"},
                    {"ingredient_id": "olive_oil", "quantity": 20, "unit": "ml"},
                    {"ingredient_id": "cumin", "quantity": 10, "unit": "g"},
                ],
                "instructions": [
                    "Cook brown rice.",
                    "Pan-sear spiced chicken in olive oil.",
                    "Steam broccoli and portion into containers.",
                ],
            },
            {
                "id": "family_chicken_dinner",
                "name": "Family Roast Chicken & Greens",
                "meal_type": "dinner",
                "season": "summer",
                "batch_friendly": True,
                "default_servings": 1,
                "prep_time_min": 30,
                "ingredients": [
                    {"ingredient_id": "chicken", "quantity": 200, "unit": "g"},
                    {"ingredient_id": "rice", "quantity": 100, "unit": "g"},
                    {"ingredient_id": "broccoli", "quantity": 200, "unit": "g"},
                    {"ingredient_id": "olive_oil", "quantity": 15, "unit": "ml"},
                ],
                "instructions": ["Roast chicken and broccoli.", "Serve with steamed rice."],
            },
            {
                "id": "single_batch_snack",
                "name": "Single Batch Oat Cup",
                "meal_type": "snack",
                "season": "all",
                "batch_friendly": True,
                "default_servings": 1,
                "prep_time_min": 3,
                "ingredients": [
                    {"ingredient_id": "oats", "quantity": 50, "unit": "g"},
                    {"ingredient_id": "whey", "quantity": 25, "unit": "g"},
                ],
                "instructions": ["Combine oats and whey."],
            },
        ],
    }


def make_fixture_preferences() -> dict:
    """Return an in-memory preferences fixture."""
    return {
        "schema_version": "1.0",
        "daily_targets": {
            "kcal": 2000,
            "protein_g": 150,
            "carbs_g": 215,
            "fat_g": 60,
            "fibre_g": 30,
        },
        "tolerances": {
            "kcal_pct": 5,
            "protein_pct": 7,
            "carbs_pct": 15,
            "fat_pct": 15,
            "fibre_min_pct": 90,
            "daily_kcal_delta": 100,
            "daily_protein_min_g": 140,
            "weekly_average_pct": 5,
        },
        "dietary_exclusions": [],
        "household_servings": {
            "breakfast": 1,
            "lunch": 1,
            "dinner": 3,
            "snack": 1,
        },
    }


def make_fixture_weekly_plan() -> dict:
    """Return a valid 7-day weekly plan fixture exercising integer, float, and 0 multipliers."""
    days_spec = [
        ("2026-12-07", "monday"),
        ("2026-12-08", "tuesday"),
        ("2026-12-09", "wednesday"),
        ("2026-12-10", "thursday"),
        ("2026-12-11", "friday"),
        ("2026-12-12", "saturday"),
        ("2026-12-13", "sunday"),
    ]
    days = []
    for index, (day_date, day_name) in enumerate(days_spec):
        # Lunch: batch-cooked 4 portions on Monday, consumed as leftovers Tue-Thu (multiplier 0),
        # then cooked fresh 1x Fri-Sun.
        if index == 0:
            lunch_entry = {
                "slot": "lunch",
                "meal_id": "chicken_rice_bowl",
                "personal_servings": 1,
                "household_multiplier": 4,
                "is_leftover": False,
            }
        elif index in (1, 2, 3):
            lunch_entry = {
                "slot": "lunch",
                "meal_id": "chicken_rice_bowl",
                "personal_servings": 1,
                "household_multiplier": 0,
                "is_leftover": True,
            }
        else:
            lunch_entry = {
                "slot": "lunch",
                "meal_id": "chicken_rice_bowl",
                "personal_servings": 1,
                "household_multiplier": 1,
                "is_leftover": False,
            }

        # Dinner: integer multiplier 3 on odd days, decimal multiplier 2.5 on even days.
        dinner_multiplier = 2.5 if index % 2 == 0 else 3
        meals = [
            {
                "slot": "breakfast",
                "meal_id": "protein_oats",
                "personal_servings": 1,
                "household_multiplier": 1,
                "is_leftover": False,
            },
            lunch_entry,
            {
                "slot": "dinner",
                "meal_id": "family_chicken_dinner",
                "personal_servings": 1,
                "household_multiplier": dinner_multiplier,
                "is_leftover": False,
            },
        ]

        # Single occurrence of a batch_friendly snack on Monday (must NOT appear in batch prep).
        if index == 0:
            meals.append(
                {
                    "slot": "snack",
                    "meal_id": "single_batch_snack",
                    "personal_servings": 1,
                    "household_multiplier": 1,
                    "is_leftover": False,
                }
            )

        days.append(
            {
                "date": day_date,
                "day_of_week": day_name,
                "meals": meals,
            }
        )

    return {
        "schema_version": "1.0",
        "week_start_date": "2026-12-07",
        "notes": "In-memory test week",
        "days": days,
    }


class TestMacroCalculations(unittest.TestCase):
    """Test exact deterministic per-serving macro mathematics."""

    def setUp(self) -> None:
        self.ingredients_by_id = engine.validate_ingredients(make_fixture_ingredients())
        self.meals_by_id = engine.validate_meals(make_fixture_meals(), self.ingredients_by_id)

    def test_exact_per_serving_macros_with_grams_and_liquid_density(self) -> None:
        # protein_oats (default_servings = 1):
        #   oats 100g:       kcal=400.0, protein=15.0, carbs=60.0, fat=8.0, fibre=10.0
        #   milk 200ml * 1.03 = 206g (factor 2.06):
        #                    kcal=103.0, protein=8.24, carbs=10.3, fat=3.09, fibre=0.0
        #   whey 40g (0.4):  kcal=160.0, protein=32.0, carbs=3.2, fat=2.0, fibre=0.0
        #   totals:          kcal=663.0, protein=55.24, carbs=73.5, fat=13.09, fibre=10.0
        raw = engine.calculate_meal_macros_raw(self.meals_by_id["protein_oats"], self.ingredients_by_id)
        self.assertAlmostEqual(raw["kcal"], 663.0, places=6)
        self.assertAlmostEqual(raw["protein_g"], 55.24, places=6)
        self.assertAlmostEqual(raw["carbs_g"], 73.5, places=6)
        self.assertAlmostEqual(raw["fat_g"], 13.09, places=6)
        self.assertAlmostEqual(raw["fibre_g"], 10.0, places=6)

        rounded = engine.calculate_meal_macros(self.meals_by_id["protein_oats"], self.ingredients_by_id)
        self.assertEqual(
            rounded,
            {
                "kcal": 663.0,
                "protein_g": 55.2,
                "carbs_g": 73.5,
                "fat_g": 13.1,
                "fibre_g": 10.0,
            },
        )

    def test_exact_per_serving_macros_divides_by_default_servings(self) -> None:
        # chicken_rice_bowl (default_servings = 2):
        #   chicken 400g:       kcal=440.0, protein=92.0, carbs=0.0,   fat=8.0,    fibre=0.0
        #   rice 200g:          kcal=720.0, protein=16.0, carbs=150.0, fat=6.0,    fibre=8.0
        #   broccoli 300g:      kcal=90.0,  protein=9.0,  carbs=6.0,   fat=1.5,    fibre=12.0
        #   olive_oil 20ml*0.92=18.4g (0.184):
        #                       kcal=162.656, protein=0, carbs=0, fat=18.4, fibre=0
        #   cumin 10g (0.1):    kcal=37.5,  protein=1.8,  carbs=3.4,   fat=2.2,    fibre=1.0
        #   2-serving total:    kcal=1450.156, protein=118.8, carbs=159.4, fat=36.1, fibre=21.0
        #   per serving (/2):   kcal=725.078,  protein=59.4,  carbs=79.7,  fat=18.05, fibre=10.5
        raw = engine.calculate_meal_macros_raw(
            self.meals_by_id["chicken_rice_bowl"], self.ingredients_by_id
        )
        self.assertAlmostEqual(raw["kcal"], 725.078, places=6)
        self.assertAlmostEqual(raw["protein_g"], 59.4, places=6)
        self.assertAlmostEqual(raw["carbs_g"], 79.7, places=6)
        self.assertAlmostEqual(raw["fat_g"], 18.05, places=6)
        self.assertAlmostEqual(raw["fibre_g"], 10.5, places=6)

    def test_liquid_density_defaults_to_one_when_omitted(self) -> None:
        ingredients = make_fixture_ingredients()
        del ingredients["ingredients"][1]["density_g_per_ml"]
        ingredients_by_id = engine.validate_ingredients(ingredients)
        grams = engine.quantity_to_grams(200, "ml", ingredients_by_id["milk"])
        self.assertAlmostEqual(grams, 200.0, places=6)

    def test_ingredient_per_serving_macros_with_grams_and_liquid_density(self) -> None:
        breakdown = engine.calculate_meal_ingredients(
            self.meals_by_id["protein_oats"], self.ingredients_by_id
        )
        by_id = {item["ingredient_id"]: item for item in breakdown}

        self.assertEqual(
            by_id["oats"],
            {
                "ingredient_id": "oats",
                "name": "Rolled oats",
                "quantity": 100,
                "unit": "g",
                "kcal": 400.0,
                "protein_g": 15.0,
                "carbs_g": 60.0,
                "fat_g": 8.0,
                "fibre_g": 10.0,
            },
        )
        # milk: 200 ml * 1.03 = 206 g -> kcal=103.0, protein=8.24->8.2, carbs=10.3, fat=3.09->3.1, fibre=0.0
        self.assertEqual(
            by_id["milk"],
            {
                "ingredient_id": "milk",
                "name": "Reduced-fat milk",
                "quantity": 200,
                "unit": "ml",
                "kcal": 103.0,
                "protein_g": 8.2,
                "carbs_g": 10.3,
                "fat_g": 3.1,
                "fibre_g": 0.0,
            },
        )
        self.assertEqual(
            by_id["whey"],
            {
                "ingredient_id": "whey",
                "name": "Whey protein powder",
                "quantity": 40,
                "unit": "g",
                "kcal": 160.0,
                "protein_g": 32.0,
                "carbs_g": 3.2,
                "fat_g": 2.0,
                "fibre_g": 0.0,
            },
        )

    def test_ingredient_per_serving_macros_divides_by_default_servings_and_liquid_density(self) -> None:
        # chicken_rice_bowl has default_servings = 2 and olive_oil in ml (density 0.92).
        recipe_breakdown = engine.calculate_meal_ingredients(
            self.meals_by_id["chicken_rice_bowl"],
            self.ingredients_by_id,
            per_serving_quantity=False,
        )
        recipe_by_id = {item["ingredient_id"]: item for item in recipe_breakdown}

        self.assertEqual(recipe_by_id["chicken"]["quantity"], 400)
        self.assertEqual(recipe_by_id["chicken"]["unit"], "g")
        self.assertEqual(recipe_by_id["chicken"]["kcal"], 220.0)
        self.assertEqual(recipe_by_id["chicken"]["protein_g"], 46.0)
        self.assertEqual(recipe_by_id["chicken"]["carbs_g"], 0.0)
        self.assertEqual(recipe_by_id["chicken"]["fat_g"], 4.0)
        self.assertEqual(recipe_by_id["chicken"]["fibre_g"], 0.0)

        # olive_oil: 20 ml * 0.92 = 18.4 g total -> 9.2 g per serving
        # kcal = 884 * 0.092 = 81.328 -> 81.3, fat = 100 * 0.092 = 9.2
        self.assertEqual(recipe_by_id["olive_oil"]["quantity"], 20)
        self.assertEqual(recipe_by_id["olive_oil"]["unit"], "ml")
        self.assertEqual(recipe_by_id["olive_oil"]["kcal"], 81.3)
        self.assertEqual(recipe_by_id["olive_oil"]["protein_g"], 0.0)
        self.assertEqual(recipe_by_id["olive_oil"]["carbs_g"], 0.0)
        self.assertEqual(recipe_by_id["olive_oil"]["fat_g"], 9.2)
        self.assertEqual(recipe_by_id["olive_oil"]["fibre_g"], 0.0)

        self.assertEqual(recipe_by_id["broccoli"]["kcal"], 45.0)
        self.assertEqual(recipe_by_id["broccoli"]["protein_g"], 4.5)
        self.assertEqual(recipe_by_id["broccoli"]["carbs_g"], 3.0)
        self.assertEqual(recipe_by_id["broccoli"]["fat_g"], 0.8)
        self.assertEqual(recipe_by_id["broccoli"]["fibre_g"], 6.0)

        self.assertEqual(recipe_by_id["cumin"]["kcal"], 18.8)
        self.assertEqual(recipe_by_id["cumin"]["protein_g"], 0.9)
        self.assertEqual(recipe_by_id["cumin"]["carbs_g"], 1.7)
        self.assertEqual(recipe_by_id["cumin"]["fat_g"], 1.1)
        self.assertEqual(recipe_by_id["cumin"]["fibre_g"], 0.5)

        per_serving_breakdown = engine.calculate_meal_ingredients(
            self.meals_by_id["chicken_rice_bowl"],
            self.ingredients_by_id,
            per_serving_quantity=True,
        )
        per_serving_by_id = {item["ingredient_id"]: item for item in per_serving_breakdown}
        self.assertEqual(per_serving_by_id["chicken"]["quantity"], 200.0)
        self.assertEqual(per_serving_by_id["olive_oil"]["quantity"], 10.0)
        for macro_key in engine.MACRO_KEYS:
            self.assertEqual(
                per_serving_by_id["olive_oil"][macro_key],
                recipe_by_id["olive_oil"][macro_key],
            )


class TestShoppingListAndHouseholdScaling(unittest.TestCase):
    """Test household multiplier scaling (int, float, zero), consolidation, and grouping."""

    def setUp(self) -> None:
        self.ingredients_by_id = engine.validate_ingredients(make_fixture_ingredients())
        self.meals_by_id = engine.validate_meals(make_fixture_meals(), self.ingredients_by_id)
        self.weekly_plan = engine.validate_weekly_plan(make_fixture_weekly_plan(), self.meals_by_id)

    def test_shopping_list_consolidation_decimal_multipliers_and_pantry_staples(self) -> None:
        shopping = engine.generate_shopping_list(
            self.weekly_plan, self.meals_by_id, self.ingredients_by_id
        )

        # Flatten by ingredient_id for exact quantity verification.
        items_by_id = {
            item["ingredient_id"]: item
            for group in shopping["categories"]
            for item in group["items"]
        }

        # Total household portions across the week:
        # - protein_oats (default_servings=1): 7 * 1 = 7 serves
        # - chicken_rice_bowl (default_servings=2): 4 + 0 + 0 + 0 + 1 + 1 + 1 = 7 serves -> scale 3.5
        # - family_chicken_dinner (default_servings=1): 4 days * 2.5 + 3 days * 3 = 19.0 serves
        # - single_batch_snack (default_servings=1): 1 serve
        #
        # Expected consolidated quantities:
        # - chicken: 400 * 3.5 + 200 * 19.0 = 1400 + 3800 = 5200.0 g
        # - rice:    200 * 3.5 + 100 * 19.0 = 700 + 1900 = 2600.0 g
        # - broccoli:300 * 3.5 + 200 * 19.0 = 1050 + 3800 = 4850.0 g
        # - olive_oil: 20 * 3.5 + 15 * 19.0 = 70 + 285 = 355.0 ml (pantry/oil staple included!)
        # - cumin:   10 * 3.5 = 35.0 g (spice staple included!)
        # - oats:    100 * 7 + 50 * 1 = 750.0 g
        # - milk:    200 * 7 = 1400.0 ml
        # - whey:    40 * 7 + 25 * 1 = 305.0 g
        self.assertEqual(shopping["total_items"], 8)
        self.assertEqual(items_by_id["chicken"]["total_quantity"], 5200.0)
        self.assertEqual(items_by_id["chicken"]["unit"], "g")
        self.assertEqual(items_by_id["rice"]["total_quantity"], 2600.0)
        self.assertEqual(items_by_id["broccoli"]["total_quantity"], 4850.0)
        self.assertEqual(items_by_id["olive_oil"]["total_quantity"], 355.0)
        self.assertEqual(items_by_id["olive_oil"]["unit"], "ml")
        self.assertEqual(items_by_id["cumin"]["total_quantity"], 35.0)
        self.assertEqual(items_by_id["oats"]["total_quantity"], 750.0)
        self.assertEqual(items_by_id["milk"]["total_quantity"], 1400.0)
        self.assertEqual(items_by_id["milk"]["unit"], "ml")
        self.assertEqual(items_by_id["whey"]["total_quantity"], 305.0)

    def test_shopping_list_grouped_by_shopping_category(self) -> None:
        shopping = engine.generate_shopping_list(
            self.weekly_plan, self.meals_by_id, self.ingredients_by_id
        )
        categories_map = {
            group["shopping_category"]: [item["ingredient_id"] for item in group["items"]]
            for group in shopping["categories"]
        }

        self.assertEqual(
            list(categories_map.keys()),
            [
                "Produce",
                "Meat & Poultry",
                "Dairy & Eggs",
                "Pantry & Grains",
                "Condiments & Spices",
            ],
        )
        self.assertEqual(categories_map["Produce"], ["broccoli"])
        self.assertEqual(categories_map["Meat & Poultry"], ["chicken"])
        self.assertEqual(categories_map["Dairy & Eggs"], ["milk"])
        # Sorted alphabetically by display name: Brown rice, Rolled oats, Whey protein powder
        self.assertEqual(categories_map["Pantry & Grains"], ["rice", "oats", "whey"])
        # Pantry staples (olive oil, cumin) are included under Condiments & Spices
        self.assertEqual(categories_map["Condiments & Spices"], ["olive_oil", "cumin"])

    def test_shopping_category_falls_back_when_field_omitted(self) -> None:
        ingredient = {"id": "spinach", "name": "Spinach", "category": "produce", "default_unit": "g"}
        self.assertEqual(engine.resolve_shopping_category(ingredient), "Produce")


class TestBatchPrepSummary(unittest.TestCase):
    """Test batch meal-prep derivation and ingredient scaling."""

    def setUp(self) -> None:
        self.ingredients_by_id = engine.validate_ingredients(make_fixture_ingredients())
        self.meals_by_id = engine.validate_meals(make_fixture_meals(), self.ingredients_by_id)
        self.weekly_plan = engine.validate_weekly_plan(make_fixture_weekly_plan(), self.meals_by_id)

    def test_batch_prep_includes_only_repeated_batch_friendly_meals(self) -> None:
        summary = engine.generate_batch_prep_summary(
            self.weekly_plan, self.meals_by_id, self.ingredients_by_id
        )
        meal_ids = [item["meal_id"] for item in summary]

        # protein_oats appears 7 times but batch_friendly=False -> excluded.
        # single_batch_snack has batch_friendly=True but appears only once -> excluded.
        # chicken_rice_bowl and family_chicken_dinner appear 7 times and batch_friendly=True -> included.
        self.assertEqual(set(meal_ids), {"chicken_rice_bowl", "family_chicken_dinner"})

        by_id = {item["meal_id"]: item for item in summary}

        # chicken_rice_bowl: 7 occurrences (4 + 0 + 0 + 0 + 1 + 1 + 1 = 7 portions), default_servings=2 -> scale 3.5
        bowl = by_id["chicken_rice_bowl"]
        self.assertEqual(bowl["occurrences"], 7)
        self.assertEqual(bowl["total_portions"], 7.0)
        self.assertEqual(bowl["total_personal_servings"], 7.0)
        self.assertEqual(len(bowl["instructions"]), 3)
        bowl_ings = {ing["ingredient_id"]: ing["quantity"] for ing in bowl["scaled_ingredients"]}
        self.assertEqual(bowl_ings["chicken"], 1400.0)
        self.assertEqual(bowl_ings["rice"], 700.0)
        self.assertEqual(bowl_ings["broccoli"], 1050.0)
        self.assertEqual(bowl_ings["olive_oil"], 70.0)
        self.assertEqual(bowl_ings["cumin"], 35.0)

        # family_chicken_dinner: 7 occurrences (4 * 2.5 + 3 * 3 = 19.0 portions), default_servings=1 -> scale 19.0
        dinner = by_id["family_chicken_dinner"]
        self.assertEqual(dinner["occurrences"], 7)
        self.assertEqual(dinner["total_portions"], 19.0)
        dinner_ings = {ing["ingredient_id"]: ing["quantity"] for ing in dinner["scaled_ingredients"]}
        self.assertEqual(dinner_ings["chicken"], 3800.0)
        self.assertEqual(dinner_ings["rice"], 1900.0)
        self.assertEqual(dinner_ings["broccoli"], 3800.0)
        self.assertEqual(dinner_ings["olive_oil"], 285.0)


class TestDailyAndWeeklyTolerances(unittest.TestCase):
    """Test personal 1x daily totals, 7-day averages, and tolerance pass/warning flags."""

    def setUp(self) -> None:
        self.preferences = engine.validate_preferences(make_fixture_preferences())

    def test_daily_tolerance_pass_including_high_fibre(self) -> None:
        # Fibre above target (e.g. 42g vs 30g target) must pass because fibre is minimum-only.
        actual = {
            "kcal": 2050.0,
            "protein_g": 148.0,
            "carbs_g": 220.0,
            "fat_g": 62.0,
            "fibre_g": 42.0,
        }
        result = engine.evaluate_macros_against_targets(actual, self.preferences, scope="daily")
        self.assertEqual(result["status"], "pass")
        self.assertEqual(result["warnings"], [])
        self.assertEqual(result["metrics"]["fibre_g"]["status"], "pass")
        self.assertIsNone(result["metrics"]["fibre_g"]["max_allowed"])

    def test_daily_tolerance_warnings_for_kcal_protein_and_low_fibre(self) -> None:
        # kcal=1850 (< 1900 via daily_kcal_delta=100), protein=138 (< daily_protein_min_g=140),
        # carbs=260 (> 247.25), fat=45 (< 51), fibre=25 (< 27 via fibre_min_pct=90)
        actual = {
            "kcal": 1850.0,
            "protein_g": 138.0,
            "carbs_g": 260.0,
            "fat_g": 45.0,
            "fibre_g": 25.0,
        }
        result = engine.evaluate_macros_against_targets(actual, self.preferences, scope="daily")
        self.assertEqual(result["status"], "warning")
        self.assertEqual(len(result["warnings"]), 5)
        self.assertEqual(result["metrics"]["kcal"]["direction"], "below")
        self.assertEqual(result["metrics"]["protein_g"]["direction"], "below")
        self.assertEqual(result["metrics"]["carbs_g"]["direction"], "above")
        self.assertEqual(result["metrics"]["fat_g"]["direction"], "below")
        self.assertEqual(result["metrics"]["fibre_g"]["direction"], "below")

    def test_daily_totals_use_personal_serving_not_household_multiplier(self) -> None:
        ingredients_by_id = engine.validate_ingredients(make_fixture_ingredients())
        meals_by_id = engine.validate_meals(make_fixture_meals(), ingredients_by_id)
        weekly_plan = engine.validate_weekly_plan(make_fixture_weekly_plan(), meals_by_id)

        daily_menus, weekly_summary = engine.calculate_daily_and_weekly_nutrition(
            weekly_plan, meals_by_id, ingredients_by_id, self.preferences
        )

        # Tuesday (index 1: household_multiplier dinner=3, lunch=0 leftover) and
        # Friday (index 4: household_multiplier dinner=2.5, lunch=1) have identical personal 1x meals!
        tuesday_totals = daily_menus[1]["daily_totals"]
        friday_totals = daily_menus[4]["daily_totals"]
        self.assertEqual(tuesday_totals, friday_totals)

        # Verify 7-day average math equals weekly_totals / 7.
        self.assertEqual(weekly_summary["day_count"], 7)
        for key in engine.MACRO_KEYS:
            expected_avg = round(weekly_summary["weekly_totals"][key] / 7.0, 1)
            self.assertAlmostEqual(weekly_summary["daily_averages"][key], expected_avg, delta=0.11)

    def test_weekly_average_uses_weekly_average_pct_for_kcal(self) -> None:
        prefs = deepcopy(self.preferences)
        prefs["tolerances"]["daily_kcal_delta"] = 200  # wide daily band
        prefs["tolerances"]["weekly_average_pct"] = 2  # tight weekly band (+/- 40 kcal)

        actual = {
            "kcal": 2080.0,  # passes daily (<= 2200) but fails weekly (> 2040)
            "protein_g": 150.0,
            "carbs_g": 215.0,
            "fat_g": 60.0,
            "fibre_g": 32.0,
        }
        daily_result = engine.evaluate_macros_against_targets(actual, prefs, scope="daily")
        weekly_result = engine.evaluate_macros_against_targets(actual, prefs, scope="weekly_average")
        self.assertEqual(daily_result["status"], "pass")
        self.assertEqual(weekly_result["status"], "warning")
        self.assertEqual(weekly_result["metrics"]["kcal"]["status"], "warning")


class TestValidationAndErrorHandling(unittest.TestCase):
    """Test clear errors for missing IDs, incompatible units, and invalid schemas."""

    def setUp(self) -> None:
        self.ingredients_data = make_fixture_ingredients()
        self.meals_data = make_fixture_meals()
        self.preferences_data = make_fixture_preferences()
        self.weekly_plan_data = make_fixture_weekly_plan()

    def test_missing_ingredient_id_raises_clear_error(self) -> None:
        ingredients_by_id = engine.validate_ingredients(self.ingredients_data)
        bad_meals = deepcopy(self.meals_data)
        bad_meals["meals"][0]["ingredients"].append(
            {"ingredient_id": "nonexistent_spice", "quantity": 5, "unit": "g"}
        )
        with self.assertRaises(engine.MissingIngredientError) as ctx:
            engine.validate_meals(bad_meals, ingredients_by_id)
        self.assertIn("nonexistent_spice", str(ctx.exception))

    def test_missing_meal_id_raises_clear_error(self) -> None:
        ingredients_by_id = engine.validate_ingredients(self.ingredients_data)
        meals_by_id = engine.validate_meals(self.meals_data, ingredients_by_id)
        bad_plan = deepcopy(self.weekly_plan_data)
        bad_plan["days"][2]["meals"][0]["meal_id"] = "mystery_meal"
        with self.assertRaises(engine.MissingMealError) as ctx:
            engine.validate_weekly_plan(bad_plan, meals_by_id)
        self.assertIn("mystery_meal", str(ctx.exception))

    def test_incompatible_unit_mismatch_raises_clear_error(self) -> None:
        ingredients_by_id = engine.validate_ingredients(self.ingredients_data)
        bad_meals = deepcopy(self.meals_data)
        # oats has default_unit='g', using 'ml' must fail
        bad_meals["meals"][0]["ingredients"][0]["unit"] = "ml"
        with self.assertRaises(engine.IncompatibleUnitError) as ctx:
            engine.validate_meals(bad_meals, ingredients_by_id)
        self.assertIn("oats", str(ctx.exception))
        self.assertIn("ml", str(ctx.exception))

    def test_unsupported_non_metric_unit_raises_clear_error(self) -> None:
        ingredients_by_id = engine.validate_ingredients(self.ingredients_data)
        bad_meals = deepcopy(self.meals_data)
        bad_meals["meals"][0]["ingredients"][0]["unit"] = "cup"
        with self.assertRaises(engine.IncompatibleUnitError) as ctx:
            engine.validate_meals(bad_meals, ingredients_by_id)
        self.assertIn("cup", str(ctx.exception))

    def test_weekly_plan_wrong_day_count_raises_validation_error(self) -> None:
        ingredients_by_id = engine.validate_ingredients(self.ingredients_data)
        meals_by_id = engine.validate_meals(self.meals_data, ingredients_by_id)
        bad_plan = deepcopy(self.weekly_plan_data)
        bad_plan["days"] = bad_plan["days"][:5]
        with self.assertRaises(engine.ValidationError):
            engine.validate_weekly_plan(bad_plan, meals_by_id)

    def test_negative_household_multiplier_raises_validation_error(self) -> None:
        ingredients_by_id = engine.validate_ingredients(self.ingredients_data)
        meals_by_id = engine.validate_meals(self.meals_data, ingredients_by_id)
        bad_plan = deepcopy(self.weekly_plan_data)
        bad_plan["days"][0]["meals"][0]["household_multiplier"] = -1
        with self.assertRaises(engine.ValidationError):
            engine.validate_weekly_plan(bad_plan, meals_by_id)


class TestDashboardPayloadAndRealDataValidation(unittest.TestCase):
    """Test full dashboard payload assembly, CLI missing-plan handling, and real data/ files."""

    def test_build_dashboard_payload_contains_all_required_sections(self) -> None:
        payload = engine.build_dashboard_payload(
            make_fixture_ingredients(),
            make_fixture_meals(),
            make_fixture_preferences(),
            make_fixture_weekly_plan(),
            generated_at="2026-12-05T14:30:00+11:00",
        )
        expected_keys = {
            "schema_version",
            "generated_at",
            "plan_metadata",
            "daily_menus",
            "weekly_summary",
            "shopping_list",
            "batch_prep_summary",
            "meal_library",
        }
        self.assertEqual(set(payload.keys()), expected_keys)
        self.assertEqual(len(payload["daily_menus"]), 7)
        self.assertEqual(len(payload["meal_library"]), 4)
        for meal in payload["meal_library"]:
            self.assertIn("per_serving_macros", meal)
            self.assertGreater(meal["per_serving_macros"]["kcal"], 0)
            self.assertGreater(len(meal["ingredients"]), 0)
            for ing in meal["ingredients"]:
                for macro_key in engine.MACRO_KEYS:
                    self.assertIn(macro_key, ing)
                    self.assertGreaterEqual(ing[macro_key], 0)

        library_by_id = {meal["id"]: meal for meal in payload["meal_library"]}
        library_bowl_ings = {
            ing["ingredient_id"]: ing for ing in library_by_id["chicken_rice_bowl"]["ingredients"]
        }
        self.assertEqual(library_bowl_ings["chicken"]["quantity"], 400)
        self.assertEqual(library_bowl_ings["chicken"]["kcal"], 220.0)
        self.assertEqual(library_bowl_ings["olive_oil"]["kcal"], 81.3)
        self.assertEqual(library_bowl_ings["olive_oil"]["fat_g"], 9.2)

        for day in payload["daily_menus"]:
            for meal in day["meals"]:
                self.assertIn("ingredients", meal)
                self.assertGreater(len(meal["ingredients"]), 0)
                for ing in meal["ingredients"]:
                    for macro_key in engine.MACRO_KEYS:
                        self.assertIn(macro_key, ing)
                        self.assertGreaterEqual(ing[macro_key], 0)

        monday_meals = {meal["slot"]: meal for meal in payload["daily_menus"][0]["meals"]}
        daily_bowl_ings = {
            ing["ingredient_id"]: ing for ing in monday_meals["lunch"]["ingredients"]
        }
        self.assertEqual(daily_bowl_ings["chicken"]["quantity"], 200.0)
        self.assertEqual(daily_bowl_ings["chicken"]["kcal"], 220.0)
        self.assertEqual(daily_bowl_ings["olive_oil"]["quantity"], 10.0)
        self.assertEqual(daily_bowl_ings["olive_oil"]["kcal"], 81.3)
        self.assertEqual(daily_bowl_ings["olive_oil"]["fat_g"], 9.2)

        daily_oats_ings = {
            ing["ingredient_id"]: ing for ing in monday_meals["breakfast"]["ingredients"]
        }
        self.assertEqual(daily_oats_ings["milk"]["quantity"], 200.0)
        self.assertEqual(daily_oats_ings["milk"]["unit"], "ml")
        self.assertEqual(daily_oats_ings["milk"]["kcal"], 103.0)
        self.assertEqual(daily_oats_ings["milk"]["protein_g"], 8.2)

    def test_build_dashboard_cli_exits_cleanly_when_weekly_plan_missing(self) -> None:
        missing_dir = DATA_DIR / "_nonexistent_plan_dir"
        output_capture = StringIO()
        with redirect_stdout(output_capture):
            exit_code = build_dashboard_data.main(["--data-dir", str(missing_dir)])
        self.assertEqual(exit_code, 0)
        self.assertIn("No weekly plan found", output_capture.getvalue())

    def test_real_repository_data_files_validate_and_compute_macros(self) -> None:
        ingredients_data = engine.load_json_file(DATA_DIR / "ingredients.json")
        meals_data = engine.load_json_file(DATA_DIR / "meals.json")
        preferences_data = engine.load_json_file(DATA_DIR / "preferences.json")

        ingredients_by_id = engine.validate_ingredients(ingredients_data)
        meals_by_id = engine.validate_meals(meals_data, ingredients_by_id)
        preferences = engine.validate_preferences(preferences_data)

        self.assertGreater(len(ingredients_by_id), 0)
        self.assertGreater(len(meals_by_id), 0)
        self.assertEqual(preferences["daily_targets"]["kcal"], 2000)

        # Every ingredient in data/ingredients.json should resolve to a shopping category.
        for ingredient in ingredients_by_id.values():
            self.assertTrue(engine.resolve_shopping_category(ingredient))

        # Every meal in data/meals.json should compute positive macros deterministically.
        meal_library = engine.build_meal_library(meals_data, ingredients_by_id)
        self.assertEqual(len(meal_library), len(meals_by_id))
        for meal in meal_library:
            macros = meal["per_serving_macros"]
            self.assertGreater(macros["kcal"], 0, f"Expected > 0 kcal for meal {meal['id']}")
            self.assertGreater(macros["protein_g"], 0, f"Expected > 0 protein for meal {meal['id']}")
            for ing in meal["ingredients"]:
                for macro_key in engine.MACRO_KEYS:
                    self.assertIn(macro_key, ing, f"Missing {macro_key} on ingredient {ing['ingredient_id']}")
                    self.assertGreaterEqual(ing[macro_key], 0)


if __name__ == "__main__":
    unittest.main()
