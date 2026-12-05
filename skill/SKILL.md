---
name: nutrition-compass
description: Plan a practical, budget-conscious 7-day Australian meal schedule, run deterministic nutrition and shopping-list calculations via scripts/build_dashboard_data.py, validate daily and weekly macro tolerances, and publish updates for the local Nutrition Compass dashboard. Trigger when the user asks to plan a week's meals, generate or regenerate a weekly menu, adjust snacks/meals to meet nutrition targets, or refresh the Nutrition Compass shopping list and batch-prep plan.
---

# Nutrition Compass

Nutrition Compass is a local-first weekly meal planning skill built around curated Australian Food Composition Database (AFCD) ingredients, deterministic Python nutrition calculations, and a zero-dependency static dashboard.

## Core Principles

- **Australian localisation**: Ground all planning, prose, and summaries in Australian English (`fibre`, `favourites`, `prioritise`, `localisation`), metric units (`g`, `ml`, `kcal`), Victorian seasonal produce, everyday Coles and Woolworths staples, and AUD budget awareness (see `weekly_budget_aud` and `budget_note` in `data/preferences.json`).
- **Simplicity**: Favour straightforward weekday cooking with accessible supermarket ingredients and low preparation friction.
- **Repeatability**: Repeat 1–2 quick breakfasts across the week and rely on batch-prepped weekday lunches so cooking stays realistic during busy weeks.
- **Weekly balance over single-meal perfection**: Aim for steady nutritional balance across the full 7-day week rather than obsessing over every individual meal.
- **Recommend, don't dictate**: Present clear, well-reasoned meal plans and invite the user to swap dishes or adjust servings rather than issuing rigid rules.

## Deterministic Planning Workflow

Follow these steps in order whenever the user asks to plan or regenerate a week:

### 1. Read local data and schemas

Read all four files before making any planning decisions:

- `data/preferences.json` — daily targets, tolerances, `dietary_exclusions`, `mandatory_exclusions`, `dislikes`, `weekly_budget_aud`, `budget_note`, `household_servings`, and `meal_preferences`.
- `data/meals.json` — the complete library of available `meal_id` values, `meal_type`, `season`, `batch_friendly`, `default_servings`, `tags`, ingredients, and instructions.
- `data/ingredients.json` — curated AFCD ingredient records and categories.
- `docs/schemas.md` — authoritative JSON schema and field rules for `data/weekly-plan.json`.

If `data/weekly-plan.json` already exists for an in-progress week, stop and confirm before overwriting it (see **Strict Guardrails**).

### 2. Confirm weekly parameters

Before writing `data/weekly-plan.json`, ask or confirm with the user:

1. **Week start date**: Default to the upcoming Monday in ISO 8601 format (`YYYY-MM-DD`).
2. **Household servings & exclusions**: Confirm whether any household serving counts (e.g., guests, nights out, travel) or dietary exclusions/dislikes have changed for this week compared to `data/preferences.json`.

### 3. Assemble the 7-day meal plan

Build a Monday–Sunday schedule using **only** existing `meal_id` values from `data/meals.json`:

- **Respect exclusions & seasonality**: Exclude any meal containing ingredients listed in `dietary_exclusions`, `mandatory_exclusions`, or `dislikes`, and favour meals whose `season` matches `"all"` or the current Victorian season.
- **Repeatable breakfasts**: Choose 1–2 quick, high-protein breakfasts repeated across the week, using `household_servings.breakfast` from `data/preferences.json`.
- **Batch-friendly weekday lunches**: Select `batch_friendly: true` lunches repeated across weekdays (typically 1–2 recipes covering Monday–Friday) so batch cooking is practical.
  - To avoid double-counting groceries in the shopping list and batch-prep totals, set `household_multiplier` to the total batch portions on the initial cook day (`is_leftover: false`) and set `household_multiplier: 0` with `is_leftover: true` on subsequent leftover days, while keeping `personal_servings` set to the portion eaten that day (usually `1`).
- **Family-friendly dinners**: Choose family-friendly dinners that scale cleanly using the `household_servings.dinner` multiplier from `data/preferences.json` (currently `3`), blending affordable international dishes with familiar Australian favourites.
- **Snacks as modular macro buffers**: Use snacks (and, where appropriate, multiple snack entries or sensible `personal_servings`) to bridge daily energy, protein, carbohydrate, fat, and fibre gaps without distorting main meals.
- **Budget guidance**: Honour `weekly_budget_aud` and `budget_note` in `data/preferences.json` (currently indicative $200 AUD/week, "cheaper is better"). Prioritise legumes, poultry, eggs, grains, and seasonal Victorian produce, and avoid stacking expensive cuts such as steak and seafood/fish on back-to-back days.

### 4. Write `data/weekly-plan.json`

Write `data/weekly-plan.json` strictly conforming to `docs/schemas.md`:

- Top-level fields: `"schema_version": "1.0"`, `"week_start_date"` (`YYYY-MM-DD`), optional `"notes"`, and `"days"` (an ordered array of exactly 7 objects from `"monday"` through `"sunday"` with matching ISO `"date"` values).
- Every scheduled meal entry must include `"slot"` (`"breakfast"`, `"lunch"`, `"dinner"`, or `"snack"`), `"meal_id"` (existing ID in `data/meals.json`), `"personal_servings"` (`> 0`), `"household_multiplier"` (`>= 0`), and `"is_leftover"` (boolean).
- Do **not** include hardcoded macros or shopping totals in `data/weekly-plan.json`.

### 5. Run the deterministic build script

Execute the Python build script from the repository root:

```bash
python3 scripts/build_dashboard_data.py
```

This validates all JSON inputs and deterministically writes `dashboard/dashboard-data.json`, including per-meal macros, daily totals, 7-day averages, target tolerance checks, the consolidated household shopping list, and the batch-prep summary. If the script exits with a validation error, fix the schema or reference issue in `data/weekly-plan.json` and re-run.

### 6. Inspect tolerances and iterate (up to 3 iterations)

Read `dashboard/dashboard-data.json` and inspect:

- `daily_menus[*].target_comparison` (`status`, `warnings`, and `metrics`)
- `weekly_summary.target_comparison` (`status`, `warnings`, and `metrics`)

Verify that every day and the 7-day weekly average pass all configured tolerances in `data/preferences.json` — in particular:

- Daily energy within `±100 kcal` of target (`daily_kcal_delta`, i.e., 1,900–2,100 kcal for a 2,000 kcal target).
- Daily protein at or above `140 g` (`daily_protein_min_g`) and within the configured upper protein band.
- Weekly average within `±5%` (`weekly_average_pct`) and carbohydrate, fat, and minimum fibre tolerances satisfied.

If any day or weekly average triggers a `"warning"`:

1. Adjust snack or meal selections in `data/weekly-plan.json` (preferring snack swaps or modular additions first to preserve main-meal simplicity and batch efficiency).
2. Re-run `python3 scripts/build_dashboard_data.py`.
3. Re-inspect `dashboard/dashboard-data.json`.

Repeat until all checks pass, up to a maximum of **3 iterations**. If a minor warning still persists after 3 iterations, report the exact warning from `dashboard/dashboard-data.json` transparently to the user and propose optional swaps rather than weakening tolerances.

### 7. Present a concise weekly summary

Once `dashboard/dashboard-data.json` is finalised, present a clear, concise summary in Australian English containing:

1. **7-day menu**: Monday to Sunday listing breakfast, lunch, dinner, and snacks (noting leftover/batch days).
2. **Daily and weekly macro summary**: Exact daily totals and 7-day daily averages copied verbatim from `dashboard/dashboard-data.json`, along with tolerance status.
3. **Batch prep notes**: Key `batch_friendly` meals from `batch_prep_summary` (dish name, total portions to cook, and which days they cover).
4. **Dashboard confirmation**: Confirm that `dashboard/dashboard-data.json` is updated and ready to view locally (e.g., via `python3 -m http.server 8080 --bind 127.0.0.1` at `http://127.0.0.1:8080/dashboard/`).
5. **Offer adjustments**: Invite the user to request any meal swaps or serving changes.

## Strict Guardrails

- **NEVER hardcode or estimate nutritional values**: Always rely on `scripts/build_dashboard_data.py` and read exact figures from `dashboard/dashboard-data.json`. Never calculate or approximate macros by hand in `data/weekly-plan.json` or user summaries.
- **NEVER automatically change the athlete's 2,000 kcal target**: Do not alter `daily_targets` or `tolerances` in `data/preferences.json` unless the user explicitly instructs you to update them.
- **NEVER modify a published week's plan mid-week**: If `data/weekly-plan.json` already covers an active week, do not overwrite or edit it unless the user explicitly asks to regenerate or change that week.
- **NEVER implement deferred or out-of-scope features**: Do not add calorie logging, food diaries, pantry inventory tracking, supermarket API integrations, external databases, or frontend package dependencies.
- **Stay within repository boundaries**: Only read and modify files inside the Nutrition Compass repository, using metric units and Australian English throughout.
