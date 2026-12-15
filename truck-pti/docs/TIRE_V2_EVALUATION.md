# FleetLens tire v2 experiment

Open the [local tire v2 workspace](http://127.0.0.1:5061/). It has its own inspection database. The default pilot and the earlier paired experiment remain available separately. Intake batches are unverified examples and have no confirmed technician findings.

## How to use the retry

1. Assign a photo to **Tires and wheels** and save the assignment. Run the experimental tire check.
2. If FleetLens finds zero wheel boxes, inspect the original. Use **Confirm single-tire close-up and retry** only if one tire fills the photo. For a wide view, a pair of tires, or an unclear subject, request a better view instead.
3. A retry applies the same minimum size and brightness checks to the full image and records that the reviewer identified the subject. The score applies to the photo as a whole. It cannot pinpoint a defect. A low score still needs review.

The retry is unavailable when the detector has already found any wheel, including a wheel rejected for image quality. It reopens a completed inspection for review and preserves the absence of wheel detections in the exported result. Technician findings remain separate.

## What changed

The wheel detector, YOLO11n feature extractor and 0.50 condition threshold stayed fixed. The new logistic classifier uses 363 commercial tire images and 1,323 TyreNet images. We averaged embeddings of each 384-pixel padded input and its mirror before fitting and at prediction time. The previous pilot used 63 training photos. [Commercial source](https://data.mendeley.com/datasets/bn7ch8tvyp/1) and [TyreNet source](https://doi.org/10.17632/32b5vfj6tc.1).

We repeated the previous exact, perceptual and mirror duplicate checks and verified the previous split. Four training-only folds grouped by numeric filename bands compared 16 settings. Selection gave the sources equal weight and weighted the miss rate twice as heavily as the false alert rate. This is an experimental choice. The selected model used C = 0.001, balanced classes within each source and retained each source's share of training photos. Source filename bands cannot establish truck identity.

## Classifier on whole source images

Every row compares the original pilot and v2 on identical source files. Each cell gives the number of alerts. The first two columns count alerts on photos labeled defective. The last two count alerts on photos labeled good.

| Panel | Pilot detections | V2 detections | Pilot false alerts | V2 false alerts |
|---|---:|---:|---:|---:|
| Commercial | 42/47 | 40/47 | 0/43 | 2/43 |
| TyreNet | 155/178 | 172/178 | 34/169 | 10/169 |
| Earlier commercial audit | 19/23 | 20/23 | 8/24 | 2/24 |
| Original pilot test | 8/8 | 8/8 | 3/8 | 1/8 |

V2 fixed 56 pilot errors and introduced 10 on these 500 files. The largest improvement was on TyreNet. On the 90-photo commercial panel, v2 recovered one pilot miss but introduced three misses and two false alerts. Its seven missed commercial defects scored between 0.34 and 0.44. We retained the original cutoff to avoid fitting these results. All four panels had previously been used for evaluation. A request for 120 additional files was blocked by the publisher's HTTP 403 challenge. No additional files entered the metrics.

## End-to-end commercial replay

This is a second pass over the same 153 commercial photos above. Each photo went through the Flask uploader in the app environment, followed by wheel detection, crop checks and condition scoring. The app and training environments use different JPEG libraries. These results supersede preliminary training-environment JPEG replays, which gave slightly different scores and two different decisions.

| Workflow | Alerts on 78 defective | Alerts on 75 good | No wheel or rejected crop, both classes |
|---|---:|---:|---:|
| Default pilot | 20 | 7 | 91 |
| Paired detector and pilot classifier | 25 | 8 | 70 |
| Paired detector and v2 classifier | 28 | 7 | 70 |
| Paired detector and pilot classifier with simulated retry | 67 | 12 | 7 |
| Paired detector and v2 classifier with simulated retry | **69** | **8** | **7** |

The last two rows assume a reviewer confirms every one of the 64 photos with no detected wheel as a single-tire close-up. We simulated this action, so real completion and accuracy may differ. The public labels describe the whole photo. An alert anywhere counts, even if it covers the wrong region. Photos without a usable crop stay in the denominator and never count as alerts.

- The paired detector found zero wheels on 42 of the 78 photos labeled defective. V2's simulated retry recovered 41 alerts and added one false alarm among the 22 good photos retried.
- With identical regions and retries, changing only the classifier recovered six defects and lost four, a net gain of two. It removed seven false alarms and added three.
- Of the nine defective photos without a v2 alert after retries, eight scored below threshold and one failed a quality check. Six of the 75 good photos also failed quality checks. These are unresolved photos.
- The largest benefit came from handling missing wheel boxes. The retry cannot resolve a missed defect on one tire of a dual pair. Evaluate individual tire selection and tire-level technician findings next.

## Submitted photos and other model errors

We replayed both 10-photo batches in the separate workspace. Seven tire photos and seven body photos received model checks. The other six remained manual. Only Batch 1 Photo 10 received a v2 tire alert. Both alerts are overlapping left-hand boxes. The broader right-hand box scored 0.342 and still needs review. Photos 1 and 6 no longer raised tire alerts. A change in model output alone cannot establish which decision is correct. No new vehicle labels or technician outcomes were inferred.

We also traced every unmatched or missed wheel, scratch and dent box in the [orientation comparison](PAIRED_VIEW_EVALUATION.md). Of seven extra paired wheel boxes, four competed for an already matched draft wheel. Both missed draft wheels had less than 0.10 overlap with the closest prediction. Of 63 missed dents, 52 had little or no overlap, 10 had partial overlap and one coincided with a scratch prediction. Of 26 missed scratches, 16 covered under 1% of the image. Improving box alignment alone is unlikely to solve the dent misses.

## Reproduce and inspect

Use the local training environment with the source comparison data and checkpoints in place. The scripts reject existing output files to preserve the original run. For a full repeat use a separate working copy with an empty tire-paired-v2 run directory.

```sh
training/.venv/bin/python training/train_tire_paired.py extract
training/.venv/bin/python training/train_tire_paired.py train
training/.venv/bin/python training/audit_tire_pipeline.py
training/.venv/bin/python training/audit_detection_errors.py
truck-pti/.venv/bin/python truck-pti/run.py --tire-v2
```

- [Model selection by fold group](../../training/runs/tire-paired-v2/selection.json) and [per-panel results](../../training/runs/tire-paired-v2/results.json)
- [All 500 classification scores and errors](../../training/runs/tire-paired-v2/predictions.csv)
- [App replay with per-image decisions](../../training/runs/tire-paired-v2/app-replay.json) and [submitted photo results](../../training/runs/tire-paired-v2/submissions.json)
- [Detector error coordinates and overlap](../../training/runs/tire-paired-v2/detection-errors.json)

Keep v2 experimental until the [fleet evaluation](FLEET_EVALUATION.md) can compare both workflows on independently verified truck IDs, tire positions and maintenance outcomes. Include dual-tire views, close-ups, unusable images and cases with no visible defect. Track how often reviewers confirm close-ups and how often the same tire triggers multiple alerts.
