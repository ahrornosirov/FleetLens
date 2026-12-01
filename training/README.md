# Train the truck vision baselines

FleetLens has 126 unique fleet photos, a fine-tuned wheel detector and four experimental tire-condition classifiers. The app uses the original classifier. See [the model comparison](runs/tire-sources-v1/README.md) for public test results and fleet evaluation commands.

## Start the team's ten-photo review

From the project root on the Mac run `training/.venv/bin/python training/calibrate_fleet.py` and open [the calibration desk](http://127.0.0.1:5058/). Each student opens their own ID on the same Mac and reviews all ten originals independently. Check every visible tire, including those outside the suggested boxes. Leave unknown identities blank. Use *Unassessable* when the photographed surface cannot support a finding.

After all three finish, reload the landing page. Compare disagreements and hand-drawn regions together. Record agreed findings separately in the main labeling desk. Calibration records stay in separate databases under `training/data/pti_nov23/tire_review_v1/calibration_v1/`. These ten development photos are practice for the reviewers and should be excluded from final fleet testing.

## Collection targets

These are provisional engineering targets, not statistical guarantees or vendor requirements. Reassess them after a pilot learning curve and label audit.

| Phase | Target | Purpose |
| --- | --- | --- |
| Pilot | 300–500 real photos, at least 10 trucks | Define required views, agree labels and test data preparation |
| First model experiment | About 1,000–1,500 labeled photos | Establish component and limited defect baselines, if positive examples exist |
| Final project collection goal | About 2,000–3,000 photos, 20–30 or more trucks | Expand variation and reserve disjoint trucks for evaluation |

For the final pool, aim for 200–300 photos showing each supported component group. One photo may show several groups. Include normal and damaged appearances, different trucks, daylight/shade, dirt, camera angles and distances.

For **each of two or three supported defect families**, target 200–300 positive images spanning roughly 50–100 distinct damaged parts/events, if accessible. Several angles of one crack remain one event. This is a substantially stronger collection goal than the proposal's initial 60–100 events across classes. That earlier number remains an exploratory pilot goal; it cannot support the same class-level claims as the larger pool.

Also collect roughly 1,000–1,500 reviewed negative images across the components. These targets overlap: a damaged image also counts toward component coverage. Poor/unusable images should be labeled separately for capture-quality evaluation; do not treat an unseen defect in darkness as a negative defect label. Never fabricate damage on a working truck.

An approximate 60/20/20 split applies **by truck**, not by individual photo. All repeated dates, views, crops, physical parts and repeated damage events stay in the same split. Counts will not be exactly proportional when truck groups differ in size. Reserve test trucks early, and use technician-confirmed labels. Twenty test defects are too few to make a strong claim of very high recall, even if all are found.

## Two baseline tasks

1. Component detection: locate tires/wheels, body panels, lights/reflectors and mirrors/glass. This does not infer the exact left/right required view or functional condition.
2. Visible defect detection: start with the **one or two best-supported types** from the pilot; expand to three only with sufficient evidence. The example defect class file is a candidate schema, not approved ground truth.

Use two datasets/manifests with task-specific boxes. The same images may appear in both tasks, but must retain the same truck split. The app's existing dropdown findings are not bounding-box annotations and cannot be used as detection labels directly. Draw boxes in an annotation tool, then export YOLO detection labels. Include every visible instance of the supported classes; exclude uncertain images from training until adjudicated.

Use `classes.components.json` for component annotations. Copy and edit `classes.defects.example.json` before annotating defects; do not reorder class IDs after labeling. There is no `good` class in a defect detector: a confirmed negative image has an explicitly empty label file. Failure to detect a defect is not a roadworthiness decision.

## Windows setup

Keep this environment separate from the web app. A provisional Python 3.12 environment is a conservative choice; verify compatibility with the current official PyTorch installer. Copy the project to the Windows machine, open PowerShell in the project root, then:

```powershell
py -3.12 -m venv training\.venv
# Select Windows / Pip / Python / a compatible CUDA build at:
# https://pytorch.org/get-started/locally/
# Run its torch + torchvision install command using training\.venv\Scripts\python.exe -m pip
# Do not blindly install a CPU wheel or assume CUDA availability means the GPU kernels work.
training\.venv\Scripts\python.exe training\check_gpu.py
training\.venv\Scripts\python.exe -m pip install -r training\requirements.txt
training\.venv\Scripts\python.exe -m pip freeze > training\environment-lock.txt
```

Run `nvidia-smi` on Windows and record the driver information. The GPU check runs both a CUDA matrix operation and backward computation. Resolve failures before proceeding; this Mac cannot verify the Windows driver/CUDA installation remotely.

Training dependency constraints are initial ranges, not a tested lock file. Save the resolved environment after a successful GPU check and first model smoke test. Ultralytics code/model terms include AGPL-3.0 or commercial licensing options; retain and review upstream terms before distribution or production use. No commercial license is required merely to prepare this dataset.

## Annotation and manifest

The images must be upright **before** you draw boxes. Keep originals securely; the current web app saves JPEG derivatives without EXIF, so use a consistent annotation source. Do not rotate or resize annotated files without transforming labels.

Create `training/data/components/manifest.csv` based on `manifest.template.csv`, with paths relative to that CSV. Example record:

```csv
image,label,truck_id,part_ids,damage_event_ids,split,label_status
images/TRK01_001.jpg,labels/TRK01_001.txt,TRK01,TRK01_left_steer,,train,confirmed
```

Use globally unique part/event identifiers; separate multiple IDs with `|`. Truck IDs are required. Include event/physical-part IDs wherever known, particularly for removed parts or repairs that appear under several truck records.

A label file contains one box per line:

```text
0 0.50 0.50 0.20 0.30
```

Fields are zero-based class ID, normalized center x/y, width and height. This line is only a format illustration, not a label for any real photo. Missing labels are rejected rather than assumed negative.

Validate, then materialize a versioned dataset:

```powershell
training\.venv\Scripts\python.exe training\prepare_dataset.py --manifest training/data/components/manifest.csv --classes training/classes.components.json
training\.venv\Scripts\python.exe training\prepare_dataset.py --manifest training/data/components/manifest.csv --classes training/classes.components.json --output training/prepared-components-v1
```

The validator checks file decoding, box bounds, class IDs, confirmed annotation status, duplicate decoded pixels, and truck/part/event leakage. It requires every supported class to have positive annotations in every split. Reduce unsupported classes rather than silently evaluating an absent class. It cannot detect all near-duplicates, missing annotations or incorrect human labels; audit these manually. The generated `audit.json` preserves split identities and counts. Never edit a prepared dataset in place; prepare a new version.

## Model runs

The proposed baseline is pretrained `yolo11n.pt` fine-tuned on your labels, not a model trained from scratch. Start with batch 4, 640px input, 50 epochs and zero data-loader workers. These are starting settings, not verified memory/runtime promises for the RTX 5060. Small cracks may disappear at 640px; collect close-up views and check resized examples before interpreting failures. If memory is exhausted, reduce batch to 2 or 1 first.

Preview a command without downloading anything or training:

```powershell
training\.venv\Scripts\python.exe training\model.py train --data training/prepared-components-v1/dataset.yaml --name components-plan --plan
```

Once real labeled data and the GPU are ready:

```powershell
training\.venv\Scripts\python.exe training\model.py train --data training/prepared-components-v1/dataset.yaml --name components-seed42
training\.venv\Scripts\python.exe training\model.py val --data training/prepared-components-v1/dataset.yaml --weights training/runs/components-seed42/weights/best.pt --name components-val42
```

Prepare and train the defect dataset separately with its finalized class JSON. Use validation results to set referral thresholds and decide model/quality settings. Run seeds 42, 43, and 44 for the final stochastic comparison, preserving split membership.

After model and thresholds are fixed, evaluate the frozen test set once:

```powershell
training\.venv\Scripts\python.exe training\model.py test --data training/prepared-components-v1/dataset.yaml --weights training/runs/components-seed42/weights/best.pt --name components-test42
```

Test access is an explicit command, not part of training. The baseline runner reports standard detection metrics; the later photo-set referral/workload evaluation must still be implemented. Inspect small-defect failure examples and false alerts as well as mAP. Record raw event/truck counts and uncertainty. Do not infer accuracy or fleet labor savings from training completion.

The first train invocation may download pretrained weights. Checkpoint inference and app integration are subsequent work after a real model is validated. YOLO training support and these settings have not been smoke-tested here because no annotated fleet data or Windows GPU is available.

## Local checks completed without training

```sh
truck-pti/.venv/bin/python -m unittest discover -s training/tests -v
truck-pti/.venv/bin/python training/model.py train --data training/prepared-components-v1/dataset.yaml --name plan-only --plan
```

The dataset tests use generated color images solely to verify mechanics and leakage rejection. They are not training or evaluation evidence.

## Primary implementation references

- https://docs.ultralytics.com/models/yolo11/
- https://docs.ultralytics.com/datasets/detect/
- https://docs.ultralytics.com/modes/train/
- https://pytorch.org/get-started/locally/
- https://github.com/ultralytics/ultralytics/blob/main/LICENSE

## Tire condition photo pilot

The tire condition model screens visible surface appearance on a crop. The current public pilot learns the labels “defective” and “good” from the source dataset. The source supplies broad image-level labels without verified defect locations or truck identities. Fleet deployment needs its own evaluation on confirmed fleet labels. A photo can cover a particular tread or sidewall region, while pressure, hidden damage and tread-depth measurements remain part of physical inspection.

### Review the fleet crops

Open `data/pti_nov23/tire_review_v1/review.csv` alongside its galleries and source photos. Start with crops from `pti_104` to `pti_106` and `pti_112` to `pti_113` for tread areas worth checking. Compare with `pti_040`, `pti_041`, and `pti_118`. These are review suggestions. Repeated views of the same physical tire should share an ID. For each crop, record the truck and trailer IDs, tire ID or wheel position, and visible region. Have the fleet reviewer assign one of these labels.

| Label | Meaning |
| --- | --- |
| `visible_defect` | The reviewer confirms a visible issue in the shown region. Record the defect type and useful evidence. |
| `no_visible_issue_in_view` | The shown region is clear enough to inspect and shows none of the target issues. Record which region was checked. |
| `unassessable` | Glare, blur, darkness, distance, occlusion, or a crop without a tire calls for a new photo or manual review. |
| `pending` | Review has yet to happen. |

Wheel proposals can be on background objects or cover little usable rubber. Check the original photo when a crop seems incomplete. The file `no_close_crop.csv` lists source photos that did not yield a candidate large enough for the review queue.

Select the first defect family using counts of confirmed physical tires. Keep all views of each truck, trailer and physical tire in one partition when fitting and evaluating. Compare a public-only classifier and a fine-tuned classifier on the same reserved PTI photos. Report missed confirmed defects, false alerts and requests for a clearer photo, including cases caused by missing or incorrect wheel detections.

### Reproduce the public trial

This pilot uses frozen YOLO11n image features and a logistic-regression classifier. The source is Pathmanaban et al., *Digital images of defective and good condition tyres*, Mendeley Data v1, CC BY 4.0. The sample manifests retain source names and checksums. The public evaluation uses numeric filename bands and removes exact and close perceptual duplicates by hash. Physical tire IDs are unavailable, so similar photos may remain across partitions. The resulting scores only describe this public sample. [Source dataset](https://doi.org/10.17632/bn7ch8tvyp.1)

Run these from the workspace root with the existing training environment and downloaded sample. Use fresh output folders when regenerating a run.

```sh
training/.venv/bin/python training/prepare_tire_review.py training/data/pti_nov23/tire_review_repeat
training/.venv/bin/python training/tire_condition_baseline.py training/data/pti_nov23/tire_review_repeat training/runs/tire-condition-repeat
```

The output includes classifier coefficients and preprocessing metadata, public metrics and sample predictions, and unvalidated fleet crop scores for research. FleetLens continues to use reviewer findings for each inspection.

The initial public run used 96 checksum-verified images. After excluding one near duplicate, it used 63 for fitting, 16 for validation and 16 for testing. At a score threshold of 0.5, the public test had 8 detected defects, 0 missed defects and 3 false alerts. Validation had 5 detected defects, 3 missed defects and 3 false alerts. These small photo groups vary substantially. Many public examples show the rubber up close, whereas fleet crops often contain a rim, background and only a portion of the tread. The experiment also assigned substantially different scores to nearby PTI views of similar tread. Review those views at original resolution and establish whether they show the same physical tire.

Initial run files are in `runs/tire-condition-pilot/`. The fleet labeling queue is in `data/pti_nov23/tire_review_v1/`. None of the 122 fleet crops entered classifier fitting or public test scoring. Individual scores are uncalibrated and have no confirmed fleet ground truth.

## Blind fleet labeling desk

From the workspace root, start the local review tool with `truck-pti/.venv/bin/python training/fleet_label_desk.py` and open http://127.0.0.1:5057/. A fleet reviewer records observations independently of the model's condition scores.

1. Inspect the full photograph. Use **Mark another tire** and select two opposite corners for each visible tire missing from the candidate regions.
2. Give every region a finding. Use **Unassessable** for a crop with no tire or insufficient detail. Enter the truck, trailer, inspection and physical tire ID or wheel position from known fleet records. Leave unknown IDs blank rather than guessing.
3. Enter reviewer initials and select the overall photo outcome. **Save review** can save a draft. **Save and continue** opens the next unfinished original photo, including photos without generated crops.
4. **Export photos** includes every source image and review outcome. **Export regions** includes findings, pixel coordinates, provenance and tire IDs. Only completed photos with assessable region labels qualify for condition modeling. Resolve missing identities before splitting by truck and physical tire. Keep evaluation trucks out of training and tuning.

The local annotation database is `data/pti_nov23/tire_review_v1/labels.sqlite3`. Back it up with the desk stopped. The original crop CSV is the queue input. The desk exports are the updated working labels.
