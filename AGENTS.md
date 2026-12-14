# Project Rules — Nutrition Compass

## Hard Boundaries

- NEVER read, create, modify, or delete any file outside this repository root.
- NEVER run shell commands that reference `../`, `~/`, or absolute paths outside this directory.
- Do not install global packages or external databases.

## Engineering Standards

- Use Australian English in all prose, UI labels, and documentation.
- Use metric units (g, ml, kcal) everywhere in data files.
- Keep calculations deterministic (Python). Never hardcode AI-estimated macros where calculation from ingredients is required.
- Keep the frontend zero-dependency (vanilla HTML, CSS, JS).

## Workflow

- Make small, focused changes.
- State which files you plan to create or edit before modifying them.
- Do not implement future roadmap features (no calorie logging, pantry tracking, or supermarket APIs).

## Natural Request Routing

- Any request to create, plan, or regenerate a weekly menu automatically follows `skill/SKILL.md` end-to-end (including writing `data/weekly-plan.json`, running `python3 scripts/build_dashboard_data.py`, fixing any tolerance warnings, and summarising the week).
- If the user says "next week" without a date, default to the upcoming Monday (or `week_start_date + 7 days` if `data/weekly-plan.json` already covers the upcoming Monday), and state the chosen date in the summary.
- Any request to add or edit meals or preferences automatically follows `docs/schemas.md` and runs `python3 -m unittest discover -s tests -v`.
- Any request to remove one or more meals from the library automatically runs `python3 scripts/remove_meals.py <meal_ids>` to deterministically remove the recipes from `data/meals.json` and prune unused ingredients from `data/ingredients.json`. If the tool reports any affected slots in `data/weekly-plan.json`, replace them with macro-balanced alternatives from `data/meals.json` following `skill/SKILL.md` rules (preserving `batch_friendly` rules for weekday lunches and household multipliers). Then run `python3 scripts/build_dashboard_data.py` (if `data/weekly-plan.json` exists) and `python3 -m unittest discover -s tests -v`, verify zero tolerance warnings, and summarise what was removed, pruned, and replaced.
