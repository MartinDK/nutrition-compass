"""Deterministic nutrition calculation engine for Nutrition Compass.

Uses the Python standard library only. Loads and validates local JSON data
files, calculates per-serving meal macros from ingredient quantities, evaluates
daily and 7-day weekly totals against target tolerances, consolidates weekly
household shopping lists, and derives batch meal-prep summaries.
"""

from __future__ import annotations

from collections import defaultdict
from datetime import date, datetime
import json
from pathlib import Path
from typing import Any


MACRO_KEYS: tuple[str, ...] = (
    "kcal",
    "protein_g",
    "carbs_g",
    "fat_g",
    "fibre_g",
)

VALID_UNITS: frozenset[str] = frozenset({"g", "ml"})
VALID_MEAL_TYPES: frozenset[str] = frozenset({"breakfast", "lunch", "dinner", "snack"})
VALID_DAYS_OF_WEEK: frozenset[str] = frozenset(
    {
        "monday",
        "tuesday",
        "wednesday",
        "thursday",
        "friday",
        "saturday",
        "sunday",
    }
)

DEFAULT_SHOPPING_CATEGORY_ORDER: tuple[str, ...] = (
    "Produce",
    "Meat & Poultry",
    "Dairy & Eggs",
    "Bakery",
    "Pantry & Grains",
    "Canned & Legumes",
    "Frozen",
    "Condiments & Spices",
    "Other",
)

CATEGORY_TO_SHOPPING_CATEGORY: dict[str, str] = {
    "produce": "Produce",
    "protein": "Meat & Poultry",
    "dairy_and_alternatives": "Dairy & Eggs",
    "grains_and_legumes": "Pantry & Grains",
    "pantry": "Pantry & Grains",
    "fats_and_oils": "Condiments & Spices",
    "herbs_and_spices": "Condiments & Spices",
    "other": "Other",
}


class NutritionEngineError(ValueError):
    """Base exception raised for validation or calculation errors."""


class ValidationError(NutritionEngineError):
    """Raised when input data fails structural or value validation."""


class MissingIngredientError(NutritionEngineError):
    """Raised when a meal references an unknown ingredient_id."""


class MissingMealError(NutritionEngineError):
    """Raised when a weekly plan references an unknown meal_id."""


class IncompatibleUnitError(NutritionEngineError):
    """Raised when an unsupported or mismatched measurement unit is encountered."""


def _is_number(value: Any) -> bool:
    """Return True if value is an int or float (excluding bool)."""
    return isinstance(value, (int, float)) and not isinstance(value, bool)


def _round_macros(macros: dict[str, float], decimals: int = 1) -> dict[str, float]:
    """Return a rounded copy of a macro dictionary."""
    return {key: round(float(macros[key]), decimals) for key in MACRO_KEYS}


def _zero_macros() -> dict[str, float]:
    """Return a zeroed macro dictionary."""
    return {key: 0.0 for key in MACRO_KEYS}


def _validate_iso_date(value: Any, field_name: str) -> date:
    """Validate an ISO 8601 YYYY-MM-DD date string."""
    if not isinstance(value, str):
        raise ValidationError(f"Expected ISO date string for '{field_name}', got {type(value).__name__}.")
    try:
        return date.fromisoformat(value)
    except ValueError as exc:
        raise ValidationError(f"Invalid ISO date '{value}' for '{field_name}'.") from exc


def load_json_file(path: Path | str) -> dict[str, Any]:
    """Load and parse a UTF-8 JSON object from disk."""
    file_path = Path(path)
    try:
        with file_path.open("r", encoding="utf-8") as handle:
            data = json.load(handle)
    except FileNotFoundError as exc:
        raise FileNotFoundError(f"Required data file not found: {file_path}") from exc
    except json.JSONDecodeError as exc:
        raise ValidationError(f"Invalid JSON in {file_path}: {exc}") from exc

    if not isinstance(data, dict):
        raise ValidationError(f"Expected top-level JSON object in {file_path}.")
    return data


def resolve_shopping_category(ingredient: dict[str, Any]) -> str:
    """Return the shopping category label for an ingredient."""
    explicit = ingredient.get("shopping_category")
    if isinstance(explicit, str) and explicit.strip():
        return explicit.strip()

    category = ingredient.get("category")
    if isinstance(category, str) and category.strip():
        mapped = CATEGORY_TO_SHOPPING_CATEGORY.get(category.strip())
        if mapped:
            return mapped
        return category.strip().replace("_", " ").title()

    return "Other"


def validate_ingredients(ingredients_data: dict[str, Any]) -> dict[str, dict[str, Any]]:
    """Validate ingredients.json data and return a lookup keyed by ingredient id."""
    if not isinstance(ingredients_data, dict):
        raise ValidationError("Ingredients data must be a JSON object.")

    raw_list = ingredients_data.get("ingredients")
    if not isinstance(raw_list, list) or not raw_list:
        raise ValidationError("Ingredients data must contain a non-empty 'ingredients' list.")

    ingredients_by_id: dict[str, dict[str, Any]] = {}
    for index, item in enumerate(raw_list):
        if not isinstance(item, dict):
            raise ValidationError(f"Ingredient at index {index} must be an object.")

        ingredient_id = item.get("id")
        if not isinstance(ingredient_id, str) or not ingredient_id.strip():
            raise ValidationError(f"Ingredient at index {index} is missing a valid 'id'.")
        if ingredient_id in ingredients_by_id:
            raise ValidationError(f"Duplicate ingredient id: '{ingredient_id}'.")

        name = item.get("name")
        if not isinstance(name, str) or not name.strip():
            raise ValidationError(f"Ingredient '{ingredient_id}' is missing a valid 'name'.")

        default_unit = item.get("default_unit")
        if default_unit not in VALID_UNITS:
            raise IncompatibleUnitError(
                f"Ingredient '{ingredient_id}' has unsupported default_unit '{default_unit}'. "
                f"Expected one of {sorted(VALID_UNITS)}."
            )

        density = item.get("density_g_per_ml")
        if density is not None:
            if not _is_number(density) or float(density) <= 0:
                raise ValidationError(
                    f"Ingredient '{ingredient_id}' has invalid density_g_per_ml '{density}'. Must be > 0."
                )

        per_100g = item.get("per_100g")
        if not isinstance(per_100g, dict):
            raise ValidationError(f"Ingredient '{ingredient_id}' is missing a 'per_100g' object.")

        for macro_key in MACRO_KEYS:
            value = per_100g.get(macro_key)
            if not _is_number(value) or float(value) < 0:
                raise ValidationError(
                    f"Ingredient '{ingredient_id}' has invalid per_100g['{macro_key}'] value '{value}'. "
                    "Must be a number >= 0."
                )

        ingredients_by_id[ingredient_id] = item

    return ingredients_by_id


def validate_meals(
    meals_data: dict[str, Any],
    ingredients_by_id: dict[str, dict[str, Any]],
) -> dict[str, dict[str, Any]]:
    """Validate meals.json data against the ingredient index and return lookup by meal id."""
    if not isinstance(meals_data, dict):
        raise ValidationError("Meals data must be a JSON object.")

    raw_meals = meals_data.get("meals")
    if not isinstance(raw_meals, list) or not raw_meals:
        raise ValidationError("Meals data must contain a non-empty 'meals' list.")

    meals_by_id: dict[str, dict[str, Any]] = {}
    for index, meal in enumerate(raw_meals):
        if not isinstance(meal, dict):
            raise ValidationError(f"Meal at index {index} must be an object.")

        meal_id = meal.get("id")
        if not isinstance(meal_id, str) or not meal_id.strip():
            raise ValidationError(f"Meal at index {index} is missing a valid 'id'.")
        if meal_id in meals_by_id:
            raise ValidationError(f"Duplicate meal id: '{meal_id}'.")

        name = meal.get("name")
        if not isinstance(name, str) or not name.strip():
            raise ValidationError(f"Meal '{meal_id}' is missing a valid 'name'.")

        meal_type = meal.get("meal_type")
        if meal_type not in VALID_MEAL_TYPES:
            raise ValidationError(
                f"Meal '{meal_id}' has invalid meal_type '{meal_type}'. "
                f"Expected one of {sorted(VALID_MEAL_TYPES)}."
            )

        if not isinstance(meal.get("batch_friendly"), bool):
            raise ValidationError(f"Meal '{meal_id}' must define boolean 'batch_friendly'.")

        default_servings = meal.get("default_servings")
        if not _is_number(default_servings) or float(default_servings) <= 0:
            raise ValidationError(
                f"Meal '{meal_id}' has invalid default_servings '{default_servings}'. Must be > 0."
            )

        instructions = meal.get("instructions")
        if not isinstance(instructions, list) or not all(isinstance(step, str) for step in instructions):
            raise ValidationError(f"Meal '{meal_id}' must define 'instructions' as a list of strings.")

        meal_ingredients = meal.get("ingredients")
        if not isinstance(meal_ingredients, list) or not meal_ingredients:
            raise ValidationError(f"Meal '{meal_id}' must contain a non-empty 'ingredients' list.")

        for ing_index, ing_entry in enumerate(meal_ingredients):
            if not isinstance(ing_entry, dict):
                raise ValidationError(
                    f"Meal '{meal_id}' ingredient at index {ing_index} must be an object."
                )

            ingredient_id = ing_entry.get("ingredient_id")
            if not isinstance(ingredient_id, str) or ingredient_id not in ingredients_by_id:
                raise MissingIngredientError(
                    f"Meal '{meal_id}' references unknown ingredient_id '{ingredient_id}'."
                )

            quantity = ing_entry.get("quantity")
            if not _is_number(quantity) or float(quantity) <= 0:
                raise ValidationError(
                    f"Meal '{meal_id}' ingredient '{ingredient_id}' has invalid quantity '{quantity}'. "
                    "Must be > 0."
                )

            unit = ing_entry.get("unit")
            expected_unit = ingredients_by_id[ingredient_id]["default_unit"]
            if unit not in VALID_UNITS:
                raise IncompatibleUnitError(
                    f"Meal '{meal_id}' ingredient '{ingredient_id}' uses unsupported unit '{unit}'. "
                    f"Expected canonical metric unit '{expected_unit}'."
                )
            if unit != expected_unit:
                raise IncompatibleUnitError(
                    f"Meal '{meal_id}' ingredient '{ingredient_id}' uses unit '{unit}', "
                    f"which is incompatible with ingredient default_unit '{expected_unit}'."
                )

        meals_by_id[meal_id] = meal

    return meals_by_id


def validate_preferences(preferences_data: dict[str, Any]) -> dict[str, Any]:
    """Validate preferences.json structure, targets, tolerances, and household servings."""
    if not isinstance(preferences_data, dict):
        raise ValidationError("Preferences data must be a JSON object.")

    daily_targets = preferences_data.get("daily_targets")
    if not isinstance(daily_targets, dict):
        raise ValidationError("Preferences must contain a 'daily_targets' object.")
    for macro_key in MACRO_KEYS:
        value = daily_targets.get(macro_key)
        if not _is_number(value) or float(value) <= 0:
            raise ValidationError(
                f"Preferences daily_targets['{macro_key}'] must be a number > 0, got '{value}'."
            )

    tolerances = preferences_data.get("tolerances")
    if not isinstance(tolerances, dict):
        raise ValidationError("Preferences must contain a 'tolerances' object.")

    required_tolerance_keys = ("kcal_pct", "protein_pct", "carbs_pct", "fat_pct", "fibre_min_pct")
    for key in required_tolerance_keys:
        value = tolerances.get(key)
        if not _is_number(value) or float(value) < 0:
            raise ValidationError(
                f"Preferences tolerances['{key}'] must be a number >= 0, got '{value}'."
            )

    optional_tolerance_keys = ("daily_kcal_delta", "daily_protein_min_g", "weekly_average_pct")
    for key in optional_tolerance_keys:
        if key in tolerances and tolerances[key] is not None:
            value = tolerances[key]
            if not _is_number(value) or float(value) < 0:
                raise ValidationError(
                    f"Preferences tolerances['{key}'] must be a number >= 0, got '{value}'."
                )

    household_servings = preferences_data.get("household_servings")
    if not isinstance(household_servings, dict):
        raise ValidationError("Preferences must contain a 'household_servings' object.")
    for slot, servings in household_servings.items():
        if not _is_number(servings) or float(servings) < 0:
            raise ValidationError(
                f"Preferences household_servings['{slot}'] must be a number >= 0, got '{servings}'."
            )

    return preferences_data


def validate_weekly_plan(
    weekly_plan_data: dict[str, Any],
    meals_by_id: dict[str, dict[str, Any]],
) -> dict[str, Any]:
    """Validate weekly-plan.json against the meal library."""
    if not isinstance(weekly_plan_data, dict):
        raise ValidationError("Weekly plan data must be a JSON object.")

    _validate_iso_date(weekly_plan_data.get("week_start_date"), "week_start_date")

    days = weekly_plan_data.get("days")
    if not isinstance(days, list) or len(days) != 7:
        count = len(days) if isinstance(days, list) else type(days).__name__
        raise ValidationError(f"Weekly plan must contain exactly 7 days in 'days', got {count}.")

    for day_index, day in enumerate(days):
        if not isinstance(day, dict):
            raise ValidationError(f"Day at index {day_index} must be an object.")

        day_date = _validate_iso_date(day.get("date"), f"days[{day_index}].date")
        day_of_week = day.get("day_of_week")
        if day_of_week not in VALID_DAYS_OF_WEEK:
            raise ValidationError(
                f"Day '{day_date.isoformat()}' has invalid day_of_week '{day_of_week}'."
            )

        scheduled_meals = day.get("meals")
        if not isinstance(scheduled_meals, list):
            raise ValidationError(f"Day '{day_date.isoformat()}' must contain a 'meals' list.")

        for entry_index, entry in enumerate(scheduled_meals):
            if not isinstance(entry, dict):
                raise ValidationError(
                    f"Day '{day_date.isoformat()}' meal at index {entry_index} must be an object."
                )

            slot = entry.get("slot")
            if slot not in VALID_MEAL_TYPES:
                raise ValidationError(
                    f"Day '{day_date.isoformat()}' meal at index {entry_index} has invalid slot '{slot}'."
                )

            meal_id = entry.get("meal_id")
            if not isinstance(meal_id, str) or meal_id not in meals_by_id:
                raise MissingMealError(
                    f"Day '{day_date.isoformat()}' ({day_of_week}, slot '{slot}') "
                    f"references unknown meal_id '{meal_id}'."
                )

            personal_servings = entry.get("personal_servings", 1)
            if not _is_number(personal_servings) or float(personal_servings) <= 0:
                raise ValidationError(
                    f"Day '{day_date.isoformat()}' meal '{meal_id}' has invalid "
                    f"personal_servings '{personal_servings}'. Must be > 0."
                )

            if "household_multiplier" not in entry:
                raise ValidationError(
                    f"Day '{day_date.isoformat()}' meal '{meal_id}' is missing 'household_multiplier'."
                )
            household_multiplier = entry["household_multiplier"]
            if not _is_number(household_multiplier) or float(household_multiplier) < 0:
                raise ValidationError(
                    f"Day '{day_date.isoformat()}' meal '{meal_id}' has invalid "
                    f"household_multiplier '{household_multiplier}'. Must be >= 0."
                )

            is_leftover = entry.get("is_leftover", False)
            if not isinstance(is_leftover, bool):
                raise ValidationError(
                    f"Day '{day_date.isoformat()}' meal '{meal_id}' has non-boolean 'is_leftover'."
                )

    return weekly_plan_data


def quantity_to_grams(quantity: float, unit: str, ingredient: dict[str, Any]) -> float:
    """Convert a recipe ingredient quantity in canonical metric units to grams."""
    expected_unit = ingredient["default_unit"]
    if unit not in VALID_UNITS or unit != expected_unit:
        raise IncompatibleUnitError(
            f"Ingredient '{ingredient['id']}' expects unit '{expected_unit}', got '{unit}'."
        )

    if unit == "g":
        return float(quantity)

    density = ingredient.get("density_g_per_ml")
    density_factor = 1.0 if density is None else float(density)
    return float(quantity) * density_factor


def calculate_ingredient_macros_raw(
    ing_entry: dict[str, Any],
    ingredients_by_id: dict[str, dict[str, Any]],
    *,
    servings: float = 1.0,
    meal_id: str = "",
) -> dict[str, float]:
    """Calculate unrounded per-serving macros for a single meal ingredient entry."""
    ingredient_id = ing_entry["ingredient_id"]
    if ingredient_id not in ingredients_by_id:
        context = f"Meal '{meal_id}'" if meal_id else "Meal"
        raise MissingIngredientError(
            f"{context} references unknown ingredient_id '{ingredient_id}'."
        )
    ingredient = ingredients_by_id[ingredient_id]
    grams = quantity_to_grams(float(ing_entry["quantity"]), ing_entry["unit"], ingredient)
    factor = grams / 100.0
    per_100g = ingredient["per_100g"]
    divisor = float(servings)
    return {macro_key: (float(per_100g[macro_key]) * factor) / divisor for macro_key in MACRO_KEYS}


def calculate_meal_ingredients(
    meal: dict[str, Any],
    ingredients_by_id: dict[str, dict[str, Any]],
    *,
    per_serving_quantity: bool = False,
    decimals: int = 1,
) -> list[dict[str, Any]]:
    """Build enriched ingredient entries with calculated per-serving macros."""
    servings = float(meal["default_servings"])
    enriched_ingredients: list[dict[str, Any]] = []
    for ing_entry in meal["ingredients"]:
        ingredient_id = ing_entry["ingredient_id"]
        macros_raw = calculate_ingredient_macros_raw(
            ing_entry,
            ingredients_by_id,
            servings=servings,
            meal_id=meal["id"],
        )
        macros = _round_macros(macros_raw, decimals=decimals)
        ingredient = ingredients_by_id[ingredient_id]

        quantity: float | int
        if per_serving_quantity:
            quantity = round(float(ing_entry["quantity"]) / servings, decimals)
        else:
            quantity = ing_entry["quantity"]

        item: dict[str, Any] = {
            "ingredient_id": ingredient_id,
            "name": ingredient["name"],
            "quantity": quantity,
            "unit": ing_entry["unit"],
            "kcal": macros["kcal"],
            "protein_g": macros["protein_g"],
            "carbs_g": macros["carbs_g"],
            "fat_g": macros["fat_g"],
            "fibre_g": macros["fibre_g"],
        }
        if ing_entry.get("prep_note"):
            item["prep_note"] = ing_entry["prep_note"]
        if ing_entry.get("display_note") and (not per_serving_quantity or servings == 1.0):
            item["display_note"] = ing_entry["display_note"]
        enriched_ingredients.append(item)

    return enriched_ingredients


def calculate_meal_macros_raw(
    meal: dict[str, Any],
    ingredients_by_id: dict[str, dict[str, Any]],
) -> dict[str, float]:
    """Calculate unrounded per-serving macros for a single meal."""
    totals = _zero_macros()
    for item in meal["ingredients"]:
        ingredient_id = item["ingredient_id"]
        if ingredient_id not in ingredients_by_id:
            raise MissingIngredientError(
                f"Meal '{meal['id']}' references unknown ingredient_id '{ingredient_id}'."
            )
        ingredient = ingredients_by_id[ingredient_id]
        grams = quantity_to_grams(float(item["quantity"]), item["unit"], ingredient)
        factor = grams / 100.0
        per_100g = ingredient["per_100g"]
        for macro_key in MACRO_KEYS:
            totals[macro_key] += float(per_100g[macro_key]) * factor

    servings = float(meal["default_servings"])
    return {key: totals[key] / servings for key in MACRO_KEYS}


def calculate_meal_macros(
    meal: dict[str, Any],
    ingredients_by_id: dict[str, dict[str, Any]],
    decimals: int = 1,
) -> dict[str, float]:
    """Calculate rounded per-serving macros for a single meal."""
    return _round_macros(calculate_meal_macros_raw(meal, ingredients_by_id), decimals=decimals)


def evaluate_macros_against_targets(
    actual_macros: dict[str, float],
    preferences: dict[str, Any],
    *,
    scope: str = "daily",
) -> dict[str, Any]:
    """Compare actual macros against preferences targets and tolerances.

    Parameters
    ----------
    actual_macros:
        Mapping with kcal, protein_g, carbs_g, fat_g, fibre_g values.
    preferences:
        Validated preferences dictionary containing daily_targets and tolerances.
    scope:
        Either "daily" or "weekly_average".
    """
    if scope not in {"daily", "weekly_average"}:
        raise ValidationError(f"Unsupported evaluation scope '{scope}'.")

    targets = preferences["daily_targets"]
    tolerances = preferences["tolerances"]

    metrics: dict[str, dict[str, Any]] = {}
    warnings: list[str] = []

    for macro_key in MACRO_KEYS:
        actual = float(actual_macros[macro_key])
        target = float(targets[macro_key])
        delta = actual - target
        pct_of_target = (actual / target * 100.0) if target > 0 else 0.0

        min_allowed: float
        max_allowed: float | None

        if macro_key == "kcal":
            if scope == "daily" and tolerances.get("daily_kcal_delta") is not None:
                kcal_band = float(tolerances["daily_kcal_delta"])
            elif scope == "weekly_average" and tolerances.get("weekly_average_pct") is not None:
                kcal_band = target * (float(tolerances["weekly_average_pct"]) / 100.0)
            else:
                kcal_band = target * (float(tolerances["kcal_pct"]) / 100.0)
            min_allowed = target - kcal_band
            max_allowed = target + kcal_band
        elif macro_key == "protein_g":
            protein_band = target * (float(tolerances["protein_pct"]) / 100.0)
            if scope == "daily" and tolerances.get("daily_protein_min_g") is not None:
                min_allowed = float(tolerances["daily_protein_min_g"])
            else:
                min_allowed = target - protein_band
            max_allowed = target + protein_band
        elif macro_key == "carbs_g":
            carbs_band = target * (float(tolerances["carbs_pct"]) / 100.0)
            min_allowed = target - carbs_band
            max_allowed = target + carbs_band
        elif macro_key == "fat_g":
            fat_band = target * (float(tolerances["fat_pct"]) / 100.0)
            min_allowed = target - fat_band
            max_allowed = target + fat_band
        elif macro_key == "fibre_g":
            min_allowed = target * (float(tolerances["fibre_min_pct"]) / 100.0)
            max_allowed = None
        else:  # pragma: no cover - guarded by MACRO_KEYS
            raise ValidationError(f"Unexpected macro key '{macro_key}'.")

        # Small epsilon avoids spurious float representation failures at exact bounds.
        eps = 1e-9
        if actual < min_allowed - eps:
            status = "warning"
            direction = "below"
            message = f"{macro_key} is below target minimum ({actual:.1f} vs min {min_allowed:.1f})."
            warnings.append(message)
        elif max_allowed is not None and actual > max_allowed + eps:
            status = "warning"
            direction = "above"
            message = f"{macro_key} is above target maximum ({actual:.1f} vs max {max_allowed:.1f})."
            warnings.append(message)
        else:
            status = "pass"
            direction = "within_range"
            if max_allowed is None:
                message = f"{macro_key} meets minimum target (>= {min_allowed:.1f})."
            else:
                message = f"{macro_key} is within target range ({min_allowed:.1f}–{max_allowed:.1f})."

        metrics[macro_key] = {
            "actual": round(actual, 1),
            "target": round(target, 1),
            "delta": round(delta, 1),
            "pct_of_target": round(pct_of_target, 1),
            "min_allowed": round(min_allowed, 1),
            "max_allowed": round(max_allowed, 1) if max_allowed is not None else None,
            "status": status,
            "direction": direction,
            "message": message,
        }

    overall_status = "pass" if not warnings else "warning"
    return {
        "status": overall_status,
        "warnings": warnings,
        "metrics": metrics,
    }


def calculate_daily_and_weekly_nutrition(
    weekly_plan: dict[str, Any],
    meals_by_id: dict[str, dict[str, Any]],
    ingredients_by_id: dict[str, dict[str, Any]],
    preferences: dict[str, Any],
) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    """Calculate daily menus, daily totals, 7-day averages, and target comparisons."""
    meal_macros_cache: dict[str, dict[str, float]] = {
        meal_id: calculate_meal_macros_raw(meal, ingredients_by_id)
        for meal_id, meal in meals_by_id.items()
    }
    meal_ingredients_cache: dict[str, list[dict[str, Any]]] = {
        meal_id: calculate_meal_ingredients(meal, ingredients_by_id, per_serving_quantity=True)
        for meal_id, meal in meals_by_id.items()
    }

    daily_menus: list[dict[str, Any]] = []
    weekly_totals_raw = _zero_macros()
    daily_status_counts = {"pass": 0, "warning": 0}

    for day in weekly_plan["days"]:
        day_totals_raw = _zero_macros()
        enriched_meals: list[dict[str, Any]] = []

        for entry in day["meals"]:
            meal_id = entry["meal_id"]
            meal = meals_by_id[meal_id]
            personal_servings = float(entry.get("personal_servings", 1))
            household_multiplier = float(entry["household_multiplier"])
            is_leftover = bool(entry.get("is_leftover", False))

            per_serving_raw = meal_macros_cache[meal_id]
            personal_raw = {key: per_serving_raw[key] * personal_servings for key in MACRO_KEYS}

            for macro_key in MACRO_KEYS:
                day_totals_raw[macro_key] += personal_raw[macro_key]

            enriched_meals.append(
                {
                    "slot": entry["slot"],
                    "meal_id": meal_id,
                    "name": meal["name"],
                    "meal_type": meal["meal_type"],
                    "batch_friendly": meal["batch_friendly"],
                    "personal_servings": personal_servings,
                    "household_multiplier": household_multiplier,
                    "is_leftover": is_leftover,
                    "per_serving_macros": _round_macros(per_serving_raw),
                    "personal_macros": _round_macros(personal_raw),
                    "ingredients": [dict(item) for item in meal_ingredients_cache[meal_id]],
                }
            )

        for macro_key in MACRO_KEYS:
            weekly_totals_raw[macro_key] += day_totals_raw[macro_key]

        day_comparison = evaluate_macros_against_targets(
            day_totals_raw,
            preferences,
            scope="daily",
        )
        daily_status_counts[day_comparison["status"]] += 1

        daily_menus.append(
            {
                "date": day["date"],
                "day_of_week": day["day_of_week"],
                "meals": enriched_meals,
                "daily_totals": _round_macros(day_totals_raw),
                "target_comparison": day_comparison,
            }
        )

    day_count = len(weekly_plan["days"])
    weekly_averages_raw = {key: weekly_totals_raw[key] / float(day_count) for key in MACRO_KEYS}
    weekly_comparison = evaluate_macros_against_targets(
        weekly_averages_raw,
        preferences,
        scope="weekly_average",
    )

    weekly_summary = {
        "day_count": day_count,
        "weekly_totals": _round_macros(weekly_totals_raw),
        "daily_averages": _round_macros(weekly_averages_raw),
        "daily_status_counts": daily_status_counts,
        "target_comparison": weekly_comparison,
    }

    return daily_menus, weekly_summary


def generate_shopping_list(
    weekly_plan: dict[str, Any],
    meals_by_id: dict[str, dict[str, Any]],
    ingredients_by_id: dict[str, dict[str, Any]],
) -> dict[str, Any]:
    """Generate a consolidated weekly household shopping list grouped by shopping_category.

    Includes all ingredients (including pantry staples), scales by each entry's
    household_multiplier (supporting integers and floats like 2.5), and combines
    duplicate ingredients with compatible units.
    """
    totals_by_ingredient: dict[str, float] = {}
    units_by_ingredient: dict[str, str] = {}
    meal_names_by_ingredient: dict[str, set[str]] = defaultdict(set)

    for day in weekly_plan["days"]:
        for entry in day["meals"]:
            household_multiplier = float(entry["household_multiplier"])
            if household_multiplier == 0:
                continue

            meal_id = entry["meal_id"]
            if meal_id not in meals_by_id:
                raise MissingMealError(f"Unknown meal_id '{meal_id}' in weekly plan.")
            meal = meals_by_id[meal_id]
            scale = household_multiplier / float(meal["default_servings"])

            for ing_entry in meal["ingredients"]:
                ingredient_id = ing_entry["ingredient_id"]
                if ingredient_id not in ingredients_by_id:
                    raise MissingIngredientError(
                        f"Meal '{meal_id}' references unknown ingredient_id '{ingredient_id}'."
                    )

                ingredient = ingredients_by_id[ingredient_id]
                unit = ing_entry["unit"]
                expected_unit = ingredient["default_unit"]
                if unit not in VALID_UNITS or unit != expected_unit:
                    raise IncompatibleUnitError(
                        f"Incompatible unit '{unit}' for ingredient '{ingredient_id}' "
                        f"in meal '{meal_id}'; expected '{expected_unit}'."
                    )

                if ingredient_id in units_by_ingredient and units_by_ingredient[ingredient_id] != unit:
                    raise IncompatibleUnitError(
                        f"Conflicting units for ingredient '{ingredient_id}': "
                        f"'{units_by_ingredient[ingredient_id]}' vs '{unit}'."
                    )

                scaled_quantity = float(ing_entry["quantity"]) * scale
                units_by_ingredient[ingredient_id] = unit
                totals_by_ingredient[ingredient_id] = totals_by_ingredient.get(ingredient_id, 0.0) + scaled_quantity
                meal_names_by_ingredient[ingredient_id].add(meal["name"])

    grouped: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for ingredient_id, total_quantity in totals_by_ingredient.items():
        ingredient = ingredients_by_id[ingredient_id]
        shopping_category = resolve_shopping_category(ingredient)

        item_record: dict[str, Any] = {
            "ingredient_id": ingredient_id,
            "name": ingredient["name"],
            "category": ingredient.get("category", "other"),
            "shopping_category": shopping_category,
            "total_quantity": round(total_quantity, 1),
            "unit": units_by_ingredient[ingredient_id],
            "used_in_meals": sorted(meal_names_by_ingredient[ingredient_id]),
        }
        if ingredient.get("unit_conversions"):
            item_record["unit_conversions"] = ingredient["unit_conversions"]
        if ingredient.get("notes"):
            item_record["notes"] = ingredient["notes"]

        grouped[shopping_category].append(item_record)

    ordered_category_names: list[str] = [
        name for name in DEFAULT_SHOPPING_CATEGORY_ORDER if name in grouped
    ]
    extra_categories = sorted(name for name in grouped if name not in DEFAULT_SHOPPING_CATEGORY_ORDER)
    ordered_category_names.extend(extra_categories)

    categories: list[dict[str, Any]] = []
    for category_name in ordered_category_names:
        items = sorted(grouped[category_name], key=lambda item: item["name"].lower())
        categories.append(
            {
                "shopping_category": category_name,
                "items": items,
            }
        )

    return {
        "total_items": len(totals_by_ingredient),
        "categories": categories,
    }


def generate_batch_prep_summary(
    weekly_plan: dict[str, Any],
    meals_by_id: dict[str, dict[str, Any]],
    ingredients_by_id: dict[str, dict[str, Any]],
) -> list[dict[str, Any]]:
    """Derive a batch meal-prep summary for batch_friendly meals appearing more than once."""
    occurrences_by_meal: dict[str, list[dict[str, Any]]] = defaultdict(list)

    for day in weekly_plan["days"]:
        for entry in day["meals"]:
            meal_id = entry["meal_id"]
            if meal_id not in meals_by_id:
                raise MissingMealError(f"Unknown meal_id '{meal_id}' in weekly plan.")
            meal = meals_by_id[meal_id]
            if not meal["batch_friendly"]:
                continue

            occurrences_by_meal[meal_id].append(
                {
                    "date": day["date"],
                    "day_of_week": day["day_of_week"],
                    "slot": entry["slot"],
                    "personal_servings": float(entry.get("personal_servings", 1)),
                    "household_multiplier": float(entry["household_multiplier"]),
                    "is_leftover": bool(entry.get("is_leftover", False)),
                }
            )

    summaries: list[dict[str, Any]] = []
    for meal_id, appearances in occurrences_by_meal.items():
        if len(appearances) <= 1:
            continue

        meal = meals_by_id[meal_id]
        total_portions = sum(item["household_multiplier"] for item in appearances)
        total_personal_servings = sum(item["personal_servings"] for item in appearances)
        scale = total_portions / float(meal["default_servings"])

        scaled_ingredients: list[dict[str, Any]] = []
        for ing_entry in meal["ingredients"]:
            ingredient = ingredients_by_id[ing_entry["ingredient_id"]]
            scaled_item: dict[str, Any] = {
                "ingredient_id": ing_entry["ingredient_id"],
                "name": ingredient["name"],
                "quantity": round(float(ing_entry["quantity"]) * scale, 1),
                "unit": ing_entry["unit"],
            }
            if ing_entry.get("prep_note"):
                scaled_item["prep_note"] = ing_entry["prep_note"]
            if ing_entry.get("display_note"):
                scaled_item["display_note"] = ing_entry["display_note"]
            scaled_ingredients.append(scaled_item)

        summary_entry: dict[str, Any] = {
            "meal_id": meal_id,
            "name": meal["name"],
            "meal_type": meal["meal_type"],
            "occurrences": len(appearances),
            "total_portions": round(total_portions, 2),
            "total_personal_servings": round(total_personal_servings, 2),
            "scheduled_days": appearances,
            "scaled_ingredients": scaled_ingredients,
            "per_serving_macros": calculate_meal_macros(meal, ingredients_by_id),
            "instructions": list(meal["instructions"]),
        }
        if meal.get("prep_time_min") is not None:
            summary_entry["prep_time_min"] = meal["prep_time_min"]

        summaries.append(summary_entry)

    summaries.sort(key=lambda item: (-item["total_portions"], item["name"].lower()))
    return summaries


def build_meal_library(
    meals_data: dict[str, Any],
    ingredients_by_id: dict[str, dict[str, Any]],
) -> list[dict[str, Any]]:
    """Return the full meal library enriched with calculated per-serving macros."""
    library: list[dict[str, Any]] = []
    for meal in meals_data["meals"]:
        enriched_ingredients = calculate_meal_ingredients(
            meal,
            ingredients_by_id,
            per_serving_quantity=False,
        )

        entry: dict[str, Any] = {
            "id": meal["id"],
            "name": meal["name"],
            "meal_type": meal["meal_type"],
            "season": meal.get("season", "all"),
            "batch_friendly": meal["batch_friendly"],
            "default_servings": meal["default_servings"],
            "ingredients": enriched_ingredients,
            "instructions": list(meal["instructions"]),
            "per_serving_macros": calculate_meal_macros(meal, ingredients_by_id),
        }
        if meal.get("prep_time_min") is not None:
            entry["prep_time_min"] = meal["prep_time_min"]
        if meal.get("tags") is not None:
            entry["tags"] = list(meal["tags"])

        library.append(entry)

    return library


def build_dashboard_payload(
    ingredients_data: dict[str, Any],
    meals_data: dict[str, Any],
    preferences_data: dict[str, Any],
    weekly_plan_data: dict[str, Any],
    *,
    generated_at: str | None = None,
) -> dict[str, Any]:
    """Validate all inputs and compute the complete derived dashboard payload."""
    ingredients_by_id = validate_ingredients(ingredients_data)
    meals_by_id = validate_meals(meals_data, ingredients_by_id)
    preferences = validate_preferences(preferences_data)
    weekly_plan = validate_weekly_plan(weekly_plan_data, meals_by_id)

    daily_menus, weekly_summary = calculate_daily_and_weekly_nutrition(
        weekly_plan,
        meals_by_id,
        ingredients_by_id,
        preferences,
    )
    shopping_list = generate_shopping_list(weekly_plan, meals_by_id, ingredients_by_id)
    batch_prep_summary = generate_batch_prep_summary(weekly_plan, meals_by_id, ingredients_by_id)
    meal_library = build_meal_library(meals_data, ingredients_by_id)

    timestamp = generated_at or datetime.now().astimezone().isoformat(timespec="seconds")
    plan_metadata: dict[str, Any] = {
        "schema_version": weekly_plan.get("schema_version", "1.0"),
        "week_start_date": weekly_plan["week_start_date"],
        "week_end_date": weekly_plan["days"][-1]["date"],
        "day_count": len(weekly_plan["days"]),
        "notes": weekly_plan.get("notes", ""),
        "daily_targets": dict(preferences["daily_targets"]),
        "tolerances": dict(preferences["tolerances"]),
        "household_servings": dict(preferences["household_servings"]),
    }
    if preferences.get("weekly_budget_aud") is not None:
        plan_metadata["weekly_budget_aud"] = preferences["weekly_budget_aud"]
    if preferences.get("budget_note"):
        plan_metadata["budget_note"] = preferences["budget_note"]

    return {
        "schema_version": "1.0",
        "generated_at": timestamp,
        "plan_metadata": plan_metadata,
        "daily_menus": daily_menus,
        "weekly_summary": weekly_summary,
        "shopping_list": shopping_list,
        "batch_prep_summary": batch_prep_summary,
        "meal_library": meal_library,
    }


def load_and_build_dashboard_payload(
    data_dir: Path | str,
    *,
    generated_at: str | None = None,
) -> dict[str, Any]:
    """Load all four JSON files from data_dir and compute the dashboard payload."""
    base = Path(data_dir)
    ingredients_data = load_json_file(base / "ingredients.json")
    meals_data = load_json_file(base / "meals.json")
    preferences_data = load_json_file(base / "preferences.json")
    weekly_plan_data = load_json_file(base / "weekly-plan.json")
    return build_dashboard_payload(
        ingredients_data,
        meals_data,
        preferences_data,
        weekly_plan_data,
        generated_at=generated_at,
    )
