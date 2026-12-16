# Part 6 · Body damage evaluation

The experiment compares YOLO11n trained for six and twelve epochs. Both runs start from the same local YOLO11n checkpoint and use the same public photo manifest, random seed, input size of 512 pixels and frozen layers. Extending the run also extends the learning-rate schedule. Each checkpoint is selected on the same validation set.

## Results on the same public images

| Measure | Six epochs | Twelve epochs |
| --- | ---: | ---: |
| Overall mAP50 | 30.4% | 37.7% |
| Overall mAP50–95 | 15.3% | 18.6% |
| Scratch AP50 | 43.4% | 54.0% |
| Dent AP50 | 17.5% | 21.5% |
| Scratch boxes matched at confidence 0.25 | 33/63 | 39/63 |
| Extra scratch predictions at confidence 0.25 | 37 | 43 |
| Dent boxes matched at confidence 0.25 | 6/74 | 8/74 |
| Extra dent predictions at confidence 0.25 | 4 | 7 |

The longer run improved public localization, especially for scratches. It matched 8 of 74 dents at the fixed threshold and missed all 6 labeled dents whose boxes covered less than 1% of the image. It flagged 26 of the 60 unreviewed fleet photos, compared with 22 for the first model. These totals do not identify fleet false alerts.

Keep the longer run as the candidate for manual fleet review. The evidence still supports human review of both damage types. Prioritize technician-confirmed dents, scratches and clear panels on trucks and trailers before choosing an operating threshold.

[Six-epoch box audit](../../training/runs/body-damage-pilot-v1/audit-with-size.json) · [Twelve-epoch box audit](../../training/runs/body-damage-12ep-v2/fixed-threshold-audit.json) · [Twelve-epoch checkpoint](../../training/runs/body-damage-12ep-v2/weights/best.pt)

## How to interpret the evaluation

- The public benchmark has 116 reserved images with 63 labeled scratches and 74 labeled dents. Report AP50 and AP50–95 to measure detection and localization across confidence thresholds. The fixed-threshold audit also counts matched boxes, extra predictions and missed boxes at confidence 0.25 and IoU 0.50. Each reference box can match one prediction of the same class.
- The public benchmark had already been scored for the six-epoch baseline. The follow-up comparison measures change on that same benchmark. Verified truck and trailer photos from fresh inspections are needed for a fleet estimate.
- The fleet audit uses all 60 original images with the exterior-overview capture hint. Some photos show more than a body panel. Use the number of photos flagged to plan review work. A reviewer must inspect the originals to determine whether the model marked real damage.
- The first [score-blind body review batch](../../training/data/fleet-collection/body-review-batch.csv) selects 12 of the 60 images before revealing the predictions. Reviewers should use the [annotation rules](DAMAGE_ANNOTATION.md#first-body-review-batch). Keep review outcomes and repair decisions linked to the photo.

## Reproduce from the project root

```sh
training/.venv/bin/python training/train_body_damage.py --name body-damage-12ep-rebuild --epochs 12 --device mps
training/.venv/bin/python training/audit_body_damage.py training/runs/body-damage-12ep-rebuild/weights/best.pt --output training/runs/body-damage-12ep-rebuild/fixed-threshold-audit.json
```

## Four-scale scratch review

On the project Mac, run one of these commands from the repository root with the existing training environment and local checkpoint.

- Run `truck-pti/.venv/bin/python truck-pti/presentation.py --scratch-v2` for the temporary [demo](http://127.0.0.1:5064/). Open **01 · PTI examples**, then **Body panels** and **B1**. Changes disappear when the server stops.
- Run `truck-pti/.venv/bin/python truck-pti/run.py --scratch-v2` for [saved inspections](http://127.0.0.1:5065/). Choose photos on the driver screen. The worker automatically checks likely panel photos. The fleet reviewer can correct a missed assignment and run the body check manually. The app stores these records under `instance/scratch-v2`.

The same YOLO11n checkpoint processes both orientations at 384, 512, 640 and 768 pixels. Scratch boxes with overlap of at least 0.40 IoU form confidence-weighted groups with one vote per size and orientation. Each group needs at least two sizes. A vertical seam-like group needs both orientations. The ranking score is the average confidence multiplied by 0.5 plus half the fraction of the eight views supporting the region. The scratch threshold is 0.21. This score is not a damage probability. A tiny mark in a row of similar marks receives a reminder to check for rivets. This heuristic never clears or removes an alert.

On 281 validation images we selected the highest F1 score per class subject to no increase in unmatched boxes over the paired baseline. Scratch matches rose from 188 to 212 with unmatched boxes falling from 100 to 92. The following comparison uses one-to-one same-class matching at IoU 0.50 on the 116 public test images.

| Check | Matches | Unmatched predictions | Precision | Recall |
| --- | ---: | ---: | ---: | ---: |
| Paired scratches | 37/63 | 31 | 54.4% | 58.7% |
| Four-scale scratches | 42/63 | 26 | 61.8% | 66.7% |
| Paired dents, retained | 11/74 | 16 | 40.7% | 14.9% |
| Four-scale dents, rejected | 10/74 | 23 | 30.3% | 13.5% |

We kept paired dents after comparing test results. This makes the combined result exploratory. The public photos are mainly passenger cars. Independent truck evaluation remains open. On the seven submitted panel photos, only B2-P06 and B2-P10 triggered alerts. Some boxes overlap and B2-P10 triggered the repeating-pattern warning. Individual boxes do not count distinct defects.

To reproduce, run `training/.venv/bin/python training/evaluate_body_scales.py val` then `training/.venv/bin/python training/evaluate_body_scales.py test`. These commands use the prepared public data and save the selected thresholds, per-image detections and comparison summaries under `training/runs/body-scales-v1/`. Use fresh inference after any change to the checkpoint or data.
