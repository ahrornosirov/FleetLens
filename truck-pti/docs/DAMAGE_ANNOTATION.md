# Part 4 · Label visible damage

The [public body damage benchmark](../../training/data/logistics-damage-v2/body-v1/dataset.yaml) uses two visible classes from the verified Harvard Dataverse archive. The [dataset audit](../../training/data/logistics-damage-v2/body-v1/audit.json) and [photo manifest](../../training/data/logistics-damage-v2/body-v1/manifest.csv) record the split and exclusions. This benchmark supports model development. Fleet performance requires labels on independent trucks.

## Rules for the team

| Proposed class | What to box | Cases for reviewer discussion |
| --- | --- | --- |
| `tire_sidewall_cut_or_crack` | The visible cut or crack on the sidewall | Mold seams, raised lettering, reflections or grime that could be mistaken for a defect |
| `body_scratch` | The visible scratch or surface scuff on a cab, trailer panel or bumper | Dirt marks and reflections that obscure the surface |
| `body_dent` | The visibly deformed portion of the panel or bumper | Designed creases, panel seams and distortion from camera angle |

1. Review the whole original first. Draw a tight box around each distinct visible defect. Keep the part and wheel position in the [fleet photo manifest](../../training/data/fleet-collection/fleet-photo-manifest.csv).
2. For an assessable view with no supported defect, record the review and export an explicitly empty YOLO label file. For an unassessable view, record the reason and leave it out of the defect training manifest. Keep the original for retake and coverage evaluation.
3. Reuse the same event ID for repeated views of one defect. Ask a technician to verify suspected defects and a sample of clear views. Record the maintenance disposition separately.
4. Use the [ten-photo calibration exercise](FLEET_CALIBRATION_CHECKLIST.md) to agree on what each class looks like. In the tire labeling desk, mark a region as **Visible defect** and choose **Box a cut or crack**. Select two corners around the visible damage and enter its event ID when known. Save the review and use **Export damage boxes** to retrieve the completed annotations in original-image pixel coordinates. Technician confirmation and split assignment remain separate. Use a tool with YOLO detection export for body damage.
5. Freeze the fleet split by truck, trailer, part and defect event before training. The fleet export can be checked with [prepare_dataset.py](../../training/prepare_dataset.py) after the IDs and labels are available. Use consistent class indices for each model. The public body dataset has `0 body_scratch` and `1 body_dent`. A separate tire model would start its own index at `0 tire_sidewall_cut_or_crack`.

## First body review batch

The [12-photo body review batch](../../training/data/fleet-collection/body-review-batch.csv) is a reproducible sample of the 60 exterior overview candidates. The sample uses a hash of each photo ID. Review the original images before opening model predictions.

- Set assessability to `clear`, `partial` or `unassessable` for the visible panel. Record the view and the vehicle or trailer ID when known.
- Set the finding to `visible_damage`, `no_visible_issue_in_view` or `uncertain`. Add a row for each additional defect on the same photo. Use original-image pixel coordinates for the tight box.
- Record technician disposition independently, after the visual review. Keep this batch in development. Verified independent truck submissions are needed to estimate fleet performance.

## How the public benchmark was prepared

We kept photos with scratch or dent labels. Photos with the broad broken class were excluded, including mixed cases, to keep the first experiment focused on the two chosen classes. We excluded files with EXIF rotation pending a check of the publisher's coordinate convention. A few published edges extend slightly beyond the frame. The import clips them to image bounds and records the count.

We reserved filename batch `993325` for the public test. From the remaining batch, we assigned groups to training or validation deterministically. Identical decoded images were checked for conflicting labels, and similar photos identified by a perceptual hash were kept together or dropped when they overlapped the reserved batch. The public filenames do not provide verified vehicle IDs. The archive contains no reviewed clear negatives. Use routine fleet photos to measure false alerts per inspection.

To rebuild into a fresh output directory, run from the project root.

```sh
training/.venv/bin/python training/prepare_body_damage.py --output training/data/logistics-damage-v2/body-rebuild
```
