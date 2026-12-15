# FleetLens

FleetLens helps fleet reviewers examine truck pre-trip inspection photos. Reviewers can check which views a driver submitted, flag possible tire and body damage, request a retake and export an evidence report. A reviewer records the final finding. The app cannot certify roadworthiness.

## Final project

[Presentation](outputs/FleetLens/FleetLens_Presentation.pdf) · [Research report](outputs/FleetLens/FleetLens_Project_Report.pdf) · [Five-minute presenter guide](outputs/FleetLens/FleetLens_Presenter_Guide.pdf) · [Example export](outputs/FleetLens/FleetLens_Demo_Report.json)

The [slides](outputs/FleetLens/FleetLens_Presentation_Overleaf.zip) and [report](outputs/FleetLens/FleetLens_Project_Report_Overleaf.zip) are separate Overleaf projects. Each archive includes its figures and a root `main.tex`.

## Run the review app

From the repository root on macOS or Linux, use Python 3.11 or later.

```sh
cd truck-pti
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements-lock.txt
.venv/bin/python run.py
```

Open [the local review dashboard](http://127.0.0.1:5055/). A fresh clone supports manual review. Model checks and the [classroom demo](truck-pti/docs/FINAL_DEMO.md) require additional local assets. The repository excludes the original fleet photo sets, inspection databases, private review workbooks, training datasets and model weights.

## Evaluation

On a public test of 153 tire photos, the automatic v2 workflow flagged 28 of 78 defective photos. Simulating a reviewer-confirmed retry on all 64 photos without a wheel box raised that count to 69 of 78. False alerts increased from 7 to 8 among 75 good-labeled photos. The 20 submitted fleet images lack independent maintenance outcomes, so fleet repair accuracy remains unknown.

- [Application and Windows setup](truck-pti/README.md)
- [Training pipeline](training/README.md)
- [Tire evaluation](truck-pti/docs/TIRE_V2_EVALUATION.md) and [body damage evaluation](truck-pti/docs/BODY_DAMAGE_EVALUATION.md)
- [Unseen-truck evaluation protocol](truck-pti/docs/FLEET_EVALUATION.md)
