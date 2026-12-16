# FleetLens truck PTI review

The first working milestone for the three-member computer vision final project. A local browser application for uploading truck PTI photo sets, checking component-group coverage, recording reviewer findings, and exporting evidence reports.

## Run on macOS or Linux

Requires Python 3.11 or newer. The tested development environment is Python 3.14 on Apple Silicon. Use a separate Python environment for future GPU training; CUDA compatibility has not been tested.

```sh
cd truck-pti
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements-lock.txt
.venv/bin/python run.py
```

Open http://127.0.0.1:5055. On Windows, use `py -m venv .venv`, `.venv\Scripts\python -m pip install -r requirements-lock.txt`, and `.venv\Scripts\python run.py`.

## Automatic driver submission

On the project Mac, start `.venv/bin/python run.py --scratch-v2` from this directory. Open [Driver upload](http://127.0.0.1:5065/) and enter the truck ID. Select all the photos, check the previews, and choose **Submit inspection**. The driver receipt and fleet desk update as analysis runs. Keep the receipt link to see later fleet findings or submit more photos to the same record. For a known vehicle, the fleet team can create a record first and open its driver upload link.

The [fleet desk](http://127.0.0.1:5065/review) shows model evidence and lets a reviewer correct the component, choose an exact checklist view and record a finding. Automatic suggestions never complete a checklist, confirm repairs or approve a vehicle. The two screens share a local server and provide no authentication or role isolation. Keep this prototype on localhost.

The web app queues every accepted upload in SQLite. A background worker checks image quality, uses CLIP to suggest one primary component, then runs the available tire or body model on corresponding views. Similarity thresholds are experimental and can misroute unfamiliar images. A mixed photo may show secondary components that do not get checked. Other views and uncertain assignments go to review. A reviewer edit supersedes queued analysis. Restarting the same workspace resumes unfinished uploads. The optional `--resume-unassigned` startup flag includes earlier unchanged photos without saved assignments, findings, views or notes.

For setup on another machine, install the training requirements and run `training/.venv/bin/python training/route_photo.py --prepare` from the repository root. This downloads pinned [CLIP ONNX files](https://huggingface.co/Xenova/clip-vit-base-patch32/tree/6b7c523703ae26e39be4b03774966f8571c7f523), verifies hashes and encodes the local prompts. Repeat after prompt changes. Screening runs locally. The tire and body checkpoints described below are separate prerequisites. Unavailable models leave the photos for manual review.

## Experimental tire workspace

With the local v2 classifier installed, run `.venv/bin/python run.py --tire-v2` from this directory. The [v2 workspace](http://127.0.0.1:5061/) keeps its data under `instance/tire-v2`. See [tire v2 evaluation and retry instructions](docs/TIRE_V2_EVALUATION.md) for the public tests and limits.

## What works

- Create truck inspection records with a truck ID and date; browse and search records.
- Upload actual JPEG, PNG, and WebP files, with per-file, batch, and pixel limits.
- Persist photos and reports in SQLite and local files; exact canonical pixel duplicates within a submission are skipped.
- Normalize EXIF orientation and save JPEG derivatives without EXIF/GPS. Originals are not retained; keep research originals separately under your approved data procedure.
- Produce experimental low-light, brightness, resolution, and low-detail warnings.
- Manually label component groups and record findings/notes for each photo.
- Show unrepresented component groups. This is **group coverage**, not a vehicle-specific required-view checklist.
- Save the reviewer summary, complete review after all photos are assigned/labeled, and export a JSON report. Adding photos or changing photo findings reopens review.
- Preserve unsaved drafts when switching records within the current browser page; warn before leaving with drafts.

## Maintenance report

Open an inspection to see reviewer concerns, experimental photo cues and open follow-ups. Links from the report return to the source photo or checklist item. **Export report** saves the JSON with photo references, model boxes, findings, notes and recorded retake instructions. The updated draft straight-truck checklist gives the windshield its own view. Older checklist records can select **Add windshield view** to keep their existing assignments and add that requirement.

Assign and save a photo as **Body panels** to run the experimental scratch-and-dent check. Its boxes are cues for a reviewer. Save **Unable to assess this component** when the evidence is obscured or incomplete. The report keeps those follow-ups visible even when another photo has a model suggestion.

From the project root, run `truck-pti/.venv/bin/python truck-pti/demo.py` for the isolated [maintenance demo](http://127.0.0.1:5056/). It uses a staged set of three archived photos. Use `--check` to run the upload, inference, retake and export checks without starting the web server.

The [final demonstration walkthrough](docs/FINAL_DEMO.md) links to the submission files, shows how to save a staged JSON export, and traces the reported measurements to the underlying results.

## Current limits

FleetLens can locate wheel areas and run the local experimental tire condition classifier when the model files and training environment are present. The optional body check uses the public scratch-and-dent checkpoint. Lights, mirrors and glass use manual review. Neither model has a verified fleet condition test. The image quality rules provide capture hints. Review findings remain separate from model results, and a completed review records review completion.

## Run an experimental tire check

Open an inspection and upload a tire photo. Click **Run experimental tire check** on that photo. FleetLens shows numbered wheel areas and scores from the public tire condition pilot when the crop is large and bright enough. A high score marks *Possible visible damage* for review. A score below the alert threshold still needs manual review. The report exports the pilot check and the human finding as separate fields.

The app uses the existing sibling `training/.venv` environment by default. Set `PTI_MODEL_PYTHON` to the full path to another Python executable if needed. The checkpoint and classifier files are listed in `pti/tire_check.py`. The app runs the models on the local CPU. The classifier has public-data pilot results and needs evaluation against confirmed findings on the fleet’s photos. Pressure, hidden damage and tread depth require physical checks.

The app is a single-user localhost development tool with no account system. It binds to 127.0.0.1. It is not configured for fleet deployment. Data is stored in ignored `instance/`; set `PTI_DATA_DIR` to use another directory. Back up the entire data directory together, including the database and uploads. Session secrets, uploaded photos, and data must stay out of Git.

Run `truck-pti/.venv/bin/python truck-pti/run.py --paired-views` from the project root to open [the experimental workspace](http://127.0.0.1:5058/) with its own inspections. See the [paired-view evaluation](docs/PAIRED_VIEW_EVALUATION.md) for results on mirrored photos, wheel localization and body damage.

## Structure

- `pti/__init__.py`: app factory, SQLite persistence, upload/quality pipeline, API.
- `pti/templates/index.html`: application shell.
- `pti/static/`: responsive interface and browser workflow.
- `tests/test_workflow.py`: isolated API, persistence, upload, review, and export tests.
- `docs/DATA_COLLECTION.md`: pilot collection and annotation instructions.
- `docs/ROADMAP.md`: development milestones and individual responsibilities.

## Verify

```sh
.venv/bin/python -m unittest discover -s tests -v
node --check pti/static/app.js
```

Tests use generated color images in temporary directories, not training data. Browser QA also uses synthetic test images; no detection accuracy is claimed.

## Implementation references

Upload limits follow [Flask's file upload documentation](https://flask.palletsprojects.com/en/stable/patterns/fileuploads/). Image decoding and size protection use [Pillow](https://pillow.readthedocs.io/en/stable/reference/Image.html); orientation correction uses [ImageOps.exif_transpose](https://pillow.readthedocs.io/en/stable/reference/ImageOps.html#PIL.ImageOps.exif_transpose).

### Optional photo observations with Qwen

With Qwen2.5-VL 3B installed in Ollama, start Ollama on loopback and pass its port to FleetLens. This adds per-photo descriptions and visibility notes in both dashboards and the report export.

```sh
OLLAMA_HOST=127.0.0.1:11435 OLLAMA_NO_CLOUD=1 ollama serve
```

From the repository root, start FleetLens in another terminal.

```sh
truck-pti/.venv/bin/python truck-pti/run.py --scratch-v2 --vision-port 11435
```

New uploads enter the observation queue automatically. For existing inspections, use **Add visual observations** on the fleet desk. The tire and scratch checks remain separate because their localized alerts serve different purposes. Verify language model observations against the original photo.
