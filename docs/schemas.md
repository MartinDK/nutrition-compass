# Data Schemas (V1)

This document defines the JSON schemas for all V1 data files stored in `data/`.

## Global Conventions

- **Units:** Metric only (`g`, `ml`, `kcal`).
- **Identifiers:** Stable, unique `snake_case` strings (e.g. `rolled_oats`, `example_oats_bowl`).
- **Dates:** ISO 8601 format (`YYYY-MM-DD`).
- **Deterministic macros:** Nutrient values are stored **only** in `data/ingredients.json` (per 100 g). Meal totals, daily summaries, and shopping lists are always computed deterministically in Python from ingredient quantities—never hardcoded on meals or plans.
- **Schema versioning:** Each top-level file includes `"schema_version": "1.0"` to support future migrations cleanly.

---

## 1. `data/ingredients.json`

A curated local ingredient table sourced from the Australian Food Composition Database (AFCD).

### Structure

| Field | Type | Required | Description |
| --- | --- | --- | --- |
| `schema_version` | `string` | Yes | Schema version (`"1.0"`). |
| `source` | `string` | Yes | Data provenance note (e.g. AFCD release identifier). |
| `ingredients` | `array<object>` | Yes | List of curated ingredient records. |

#### Ingredient Object

| Field | Type | Required | Description |
| --- | --- | --- | --- |
| `id` | `string` | Yes | Unique, stable `snake_case` identifier. |
| `name` | `string` | Yes | Display name in Australian English. |
| `category` | `string` | Yes | Shopping category: `"produce"`, `"protein"`, `"dairy_and_alternatives"`, `"grains_and_legumes"`, `"pantry"`, `"fats_and_oils"`, `"herbs_and_spices"`, or `"other"`. |
| `default_unit` | `string` | Yes | Canonical measurement unit used in recipes: `"g"` or `"ml"`. |
| `afcd_code` | `string \| null` | No | Optional AFCD public food key for traceability. |
| `density_g_per_ml` | `number \| null` | No | Conversion factor from `ml` to `g` when `default_unit` is `"ml"` (defaults to `1.0` if omitted). |
| `per_100g` | `object` | Yes | Energy and macronutrients per 100 g (`kcal`, `protein_g`, `carbs_g`, `fat_g`, `fibre_g`; all numbers `>= 0`). |
| `unit_conversions` | `object` | No | Optional map of friendly display/shopping unit conversions in grams (e.g. `medium_unit_g`, `tbsp_g`, `cup_g`). |
| `notes` | `string` | No | Optional preparation state or brand-neutral guidance (e.g. `"raw, dry weight"`). |

### Example

```json
{
  "schema_version": "1.0",
  "source": "Australian Food Composition Database (AFCD)",
  "ingredients": [
    {
      "id": "example_ingredient_a",
      "name": "Example Grain (dry)",
      "category": "grains_and_legumes",
      "default_unit": "g",
      "afcd_code": "F000000",
      "per_100g": {
        "kcal": 370,
        "protein_g": 13.0,
        "carbs_g": 60.0,
        "fat_g": 7.0,
        "fibre_g": 10.0
      },
      "unit_conversions": {
        "cup_g": 90
      },
      "notes": "Measured dry."
    },
    {
      "id": "example_ingredient_b",
      "name": "Example Fruit",
      "category": "produce",
      "default_unit": "g",
      "afcd_code": "F000001",
      "per_100g": {
        "kcal": 89,
        "protein_g": 1.1,
        "carbs_g": 22.8,
        "fat_g": 0.3,
        "fibre_g": 2.6
      },
      "unit_conversions": {
        "medium_unit_g": 120
      }
    }
  ]
}
```

---

## 2. `data/meals.json`

The meal library containing reusable meal definitions. Macros are omitted by design and computed from `ingredients` + `data/ingredients.json`.

### Structure

| Field | Type | Required | Description |
| --- | --- | --- | --- |
| `schema_version` | `string` | Yes | Schema version (`"1.0"`). |
| `meals` | `array<object>` | Yes | List of meal definitions. |

#### Meal Object

| Field | Type | Required | Description |
| --- | --- | --- | --- |
| `id` | `string` | Yes | Unique, stable `snake_case` identifier. |
| `name` | `string` | Yes | Meal title in Australian English. |
| `meal_type` | `string` | Yes | One of `"breakfast"`, `"lunch"`, `"dinner"`, `"snack"`. |
| `season` | `string` | Yes | Seasonal suitability: `"all"`, `"spring"`, `"summer"`, `"autumn"`, or `"winter"`. |
| `batch_friendly` | `boolean` | Yes | Whether the meal scales cleanly for batch cooking and leftovers. |
| `default_servings` | `number` | Yes | Number of servings produced by the listed ingredient quantities (`> 0`). |
| `prep_time_min` | `integer` | No | Optional total active preparation time in minutes (`>= 0`). |
| `tags` | `array<string>` | No | Optional lightweight labels (e.g. `"quick"`, `"high_protein"`). |
| `ingredients` | `array<object>` | Yes | Non-empty list of canonical metric ingredients for `default_servings`. |
| `instructions` | `array<string>` | Yes | Concise, ordered preparation steps. |

#### Meal Ingredient Object

| Field | Type | Required | Description |
| --- | --- | --- | --- |
| `ingredient_id` | `string` | Yes | Must match an `id` in `data/ingredients.json`. |
| `quantity` | `number` | Yes | Total quantity for `default_servings` (`> 0`). |
| `unit` | `string` | Yes | Canonical metric unit: `"g"` or `"ml"`. |
| `prep_note` | `string` | No | Optional short preparation note (e.g. `"sliced"`, `"drained"`). |

### Example

```json
{
  "schema_version": "1.0",
  "meals": [
    {
      "id": "example_breakfast_bowl",
      "name": "Example Breakfast Bowl",
      "meal_type": "breakfast",
      "season": "all",
      "batch_friendly": false,
      "default_servings": 1,
      "prep_time_min": 5,
      "tags": ["quick"],
      "ingredients": [
        {
          "ingredient_id": "example_ingredient_a",
          "quantity": 60,
          "unit": "g"
        },
        {
          "ingredient_id": "example_ingredient_b",
          "quantity": 120,
          "unit": "g",
          "prep_note": "sliced"
        }
      ],
      "instructions": [
        "Combine ingredients in a bowl according to preparation method.",
        "Serve immediately."
      ]
    }
  ]
}
```

---

## 3. `data/preferences.json`

Personal daily nutrition targets, acceptable tolerances, dietary exclusions, budget guidance, and default household serving counts.

### Structure

| Field | Type | Required | Description |
| --- | --- | --- | --- |
| `schema_version` | `string` | Yes | Schema version (`"1.0"`). |
| `daily_targets` | `object` | Yes | Daily target values (`kcal`, `protein_g`, `carbs_g`, `fat_g`, `fibre_g`). |
| `tolerances` | `object` | Yes | Acceptable variance bands used when validating a weekly plan (`kcal_pct`, `protein_pct`, `carbs_pct`, `fat_pct` as `±%`, and `fibre_min_pct` as minimum `%` of target). |
| `dietary_exclusions` | `array<string>` | Yes | Excluded ingredients, allergens, or food groups (may be empty `[]`). |
| `budget_note` | `string` | No | Free-text guidance on weekly budget or cost priorities. |
| `household_servings` | `object` | Yes | Default total household servings per meal type (`breakfast`, `lunch`, `dinner`, `snack`). |

### Example

```json
{
  "schema_version": "1.0",
  "daily_targets": {
    "kcal": 2200,
    "protein_g": 150,
    "carbs_g": 230,
    "fat_g": 70,
    "fibre_g": 32
  },
  "tolerances": {
    "kcal_pct": 5,
    "protein_pct": 10,
    "carbs_pct": 15,
    "fat_pct": 15,
    "fibre_min_pct": 90
  },
  "dietary_exclusions": [
    "shellfish"
  ],
  "budget_note": "Aim for everyday Australian supermarket staples and seasonal produce.",
  "household_servings": {
    "breakfast": 1,
    "lunch": 1,
    "dinner": 2,
    "snack": 1
  }
}
```

---

## 4. `data/weekly-plan.json`

A seven-day meal schedule referencing meal IDs from `data/meals.json` along with serving multipliers for personal macro validation and household shopping aggregation.

### Structure

| Field | Type | Required | Description |
| --- | --- | --- | --- |
| `schema_version` | `string` | Yes | Schema version (`"1.0"`). |
| `week_start_date` | `string` | Yes | ISO 8601 date (`YYYY-MM-DD`) of the first day of the 7-day plan. |
| `notes` | `string` | No | Optional weekly planning note (e.g. prep day or training focus). |
| `days` | `array<object>` | Yes | Ordered array of exactly 7 day objects. |

#### Day Object

| Field | Type | Required | Description |
| --- | --- | --- | --- |
| `date` | `string` | Yes | ISO 8601 date (`YYYY-MM-DD`). |
| `day_of_week` | `string` | Yes | Lowercase weekday: `"monday"` through `"sunday"`. |
| `meals` | `array<object>` | Yes | Scheduled meals for the day. |

#### Scheduled Meal Entry

| Field | Type | Required | Description |
| --- | --- | --- | --- |
| `slot` | `string` | Yes | Meal slot: `"breakfast"`, `"lunch"`, `"dinner"`, or `"snack"`. |
| `meal_id` | `string` | Yes | Must match an `id` in `data/meals.json`. |
| `personal_servings` | `number` | No | Servings consumed by the primary user for daily nutrition checks (defaults to `1`, must be `> 0`). |
| `household_multiplier` | `number` | Yes | Total servings to purchase/cook for the household (`>= 0`). Set to `0` when consuming leftovers already counted in an earlier batch-cook entry. |
| `is_leftover` | `boolean` | No | Optional flag (defaults to `false`) indicating leftovers from an earlier batch. |

### Example

```json
{
  "schema_version": "1.0",
  "week_start_date": "2026-12-07",
  "notes": "Example 7-day schedule structure (abbreviated to 1 day for brevity; real files contain all 7 days).",
  "days": [
    {
      "date": "2026-12-07",
      "day_of_week": "monday",
      "meals": [
        {
          "slot": "breakfast",
          "meal_id": "example_breakfast_bowl",
          "personal_servings": 1,
          "household_multiplier": 1,
          "is_leftover": false
        }
      ]
    }
  ]
}
```
