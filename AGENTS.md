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
