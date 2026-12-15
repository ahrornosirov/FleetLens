# Part 10 · Final demonstration

FleetLens helps a fleet reviewer decide which visible concerns need a closer look and which photos need a retake. The current prototype checks wheel areas and experimental body damage. The reviewer evaluates the glass, mirrors and lights and records the finding.

## Submission files

- Presentation [PDF](../../outputs/FleetLens/FleetLens_Presentation.pdf) and [Overleaf ZIP](../../outputs/FleetLens/FleetLens_Presentation_Overleaf.zip)
- Project report [PDF](../../outputs/FleetLens/FleetLens_Project_Report.pdf) and [Overleaf ZIP](../../outputs/FleetLens/FleetLens_Project_Report_Overleaf.zip)
- [Staged maintenance export](../../outputs/FleetLens/FleetLens_Demo_Report.json)

Upload each Overleaf ZIP as a separate project and compile its root `main.tex`. The standalone export contains the evidence and follow-up fields. Its photo links belong to the temporary demo instance. Run the demo to view the images.

## Rehearse the December 16 presentation

Open the [five-minute script](../../outputs/FleetLens/FleetLens_Presenter_Guide.pdf). On the project Mac double-click [Start FleetLens.command](../Start%20FleetLens.command) or run the following command from the project root.

~~~sh
truck-pti/.venv/bin/python truck-pti/presentation.py
~~~

Use [the classroom demo](http://127.0.0.1:5062/). The launcher copies the local classroom examples into a temporary directory. Keep the project, its two Python environments, instance/classroom-v2 and model files on this Mac. The submission archive contains the presentation materials only. Stop the demo with Control-C and relaunch to reset it.

1. Open **01 · PTI examples**. Compare T2 and T3 on the dual tires. Zoom into B1 on the trailer panel. Show the staged landing gear retake and click **Export report**. The two flagged photos have no confirmed human finding.
2. Open **02 · Public tire close-up**. The first pass found no wheel. Verify there is one tire, click **Confirm single-tire close-up and retry** and show the whole-photo score of about 0.631.
3. Explain that the submitted batches lack verified truck identities and technician labels. The model cannot determine whether the truck needs repair.

The older demo.py uses separate examples on port 5056. Use presentation.py for this deck. To repeat the full local photo audit, run the same command with the --audit option.

## Trace the numbers

| Result | Saved evidence |
| --- | --- |
| 14 checks on 20 submissions. One tire photo and two body photos raised alerts. Six photos needed manual review. | [Submitted-photo replay](../../training/runs/tire-paired-v2/presentation-audit.json) |
| Tire v2 flagged 28/78 automatically and 69/78 with a simulated retry. | [V2 evaluation](TIRE_V2_EVALUATION.md) |
| Wheel matches improved from 7/36 to 31/36 across the same 17 photos. | [Wheel comparison](../../training/runs/pti-wheel-finetune-v1/comparison.json) |
| The app scored crops for 30/36 annotated wheels. | [App wheel coverage](../../training/runs/tire-condition-pilot/fleet_screening_measurement.json) |
| TyreNet-only scored 95.7% on 347 reserved public images. The original pilot remains live. | [Tire classifier comparison](../../training/runs/tire-sources-v1/results.json) |
| The 12-epoch body checkpoint reached 37.7% mAP50 on 116 reserved public images, with 39/63 scratch matches and 8/74 dent matches at confidence 0.25 and IoU 0.50. | [Public AP](../../training/runs/body-damage-12ep-v2/public-test.json) and [fixed-threshold box audit](../../training/runs/body-damage-12ep-v2/fixed-threshold-audit.json) |
| Zero completed paired reviews, verified holdout submissions, or independent technician outcomes at handoff. | [Staged study record](../../training/runs/maintenance-practice.json) and [fleet evaluation protocol](FLEET_EVALUATION.md) |

To reproduce the missed dent using the public dataset already prepared locally, run the one-photo inference command.

```sh
training/.venv/bin/python training/check_body_photo.py \
  "training/data/logistics-damage-v2/body-v1/images/test/993325_dataset 2024-05-28 17-33-48_1417.jpeg"
```

The staged demo verifies the workflow. Complete the research handoff by rehearsing with a teammate and adding a technician-confirmed defect and clear comparison from the verified holdout. Fleet defect recall, false-referral rate and review time savings require those independent findings and completed pairs.
