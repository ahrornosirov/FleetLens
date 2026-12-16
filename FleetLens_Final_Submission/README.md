# FleetLens: final submission

**Dream Team**: Axror Nosirov (230085), Jahongir Islomov (230033), Abbos Obidxojayev (221297)

FleetLens screens truck pre-trip inspection (PTI) photos. A driver enters a truck ID and uploads the walkaround photos; local models sort each photo by truck part, look for tire and panel damage, describe every photo and ask for retakes when a photo is too dark or hazy. The fleet team reviews the results. The models never clear a truck on their own.

| File | What it is |
|---|---|
| [FleetLens_Poster.pdf](FleetLens_Poster.pdf) | One-page A4 poster |
| [FleetLens_Report.pdf](FleetLens_Report.pdf) | Project report (7 pages) |
| [FleetLens_Presentation.pptx](FleetLens_Presentation.pptx) | Slide deck (12 slides, speaker notes included) |
| [FleetLens_Report_Overleaf.zip](FleetLens_Report_Overleaf.zip) | Report source for Overleaf (`main.tex` + figures) |
| [source/](source) | Editable sources: poster HTML and figure script, report HTML and LaTeX, deck build script |
| [earlier_versions/](earlier_versions) | Earlier report, presentation and presenter guide from November |

## Rebuilding

- **Poster:** `training/.venv/bin/python source/poster/make_figures.py`, then print `source/poster/poster.html` to PDF (A4, no margins, background graphics on).
- **Report PDF:** print `source/report/report_print.html` to PDF. For LaTeX, upload `FleetLens_Report_Overleaf.zip` to Overleaf.
- **Deck:** `cd source/presentation && npm install && node build.js`. Set `APPLY_THEME_JS` to the pptx skill's `apply_theme.js` to write the theme colors.

## Notes on the numbers

The poster's before/after results come from 126 field PTI photos. Their labels were drafted from the photos by Claude and have **not yet been confirmed by a technician**, so treat the numbers as provisional. The app itself is in [`truck-pti/`](../truck-pti); training and evaluation scripts are in [`training/`](../training).
