# Nutrition Compass

Nutrition Compass is a standalone, local-first V1 nutrition planning skill and dashboard. It combines curated Australian food composition data, deterministic Python nutrition and shopping-list calculations, and a zero-dependency static web dashboard.

## Repository Structure

```text
nutrition-compass/
├── AGENTS.md          # Project guardrails, engineering standards, and workflow rules
├── README.md          # Repository overview and local server instructions
├── docs/
│   └── schemas.md     # JSON data schemas and examples for V1 data files
├── data/              # Curated ingredients, meal library, preferences, and weekly plan JSON files
├── scripts/           # Deterministic Python calculation, validation, and build scripts
├── tests/             # Automated tests for data integrity and calculations
├── dashboard/         # Zero-dependency vanilla HTML, CSS, and JS dashboard
└── skill/             # Standalone agent skill instructions and templates
```

## V1 Principles

- **Deterministic calculations:** All meal and daily nutrition totals are calculated in Python from canonical ingredient quantities—never hardcoded from AI estimates.
- **Metric units:** All data files use metric units (`g`, `ml`, `kcal`) based on Australian Food Composition Database (AFCD) values.
- **Zero-dependency frontend:** The dashboard uses vanilla HTML, CSS, and JavaScript with no build step or external packages.
- **Local-first:** Everything lives as plain JSON, Markdown, Python, and static web files inside this repository.

## Running the Local Server

From the repository root, start Python's built-in static file server to view the dashboard once built:

### Local machine only

```bash
python3 -m http.server 8080 --bind 127.0.0.1
```

Open `http://127.0.0.1:8080/dashboard/` in your browser.

### Over Tailscale (e.g. from your phone)

To expose the dashboard only over your Tailscale network (and not your local Wi-Fi), bind to your Mac's Tailscale IP address:

```bash
python3 -m http.server 8080 --bind <your-mac-tailscale-ip>
```

Alternatively, to bind on all interfaces:

```bash
python3 -m http.server 8080 --bind 0.0.0.0
```

Then open `http://<your-mac-tailscale-ip>:8080/dashboard/` in Safari on your phone.

> **Note:** In V1, ticked shopping-list checkboxes are stored in the browser's `localStorage`, so checkbox state remains on the device where you tick it.

## Documentation

- See [docs/schemas.md](docs/schemas.md) for the JSON schemas governing all files in `data/`.
