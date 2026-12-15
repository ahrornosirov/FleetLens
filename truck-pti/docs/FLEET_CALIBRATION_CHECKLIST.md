# Fleet Calibration, Labeling & Collection Checklist

Action sheet for unblocking FleetLens fleet ground truth before model selection or threshold tuning.

> **Important:** Human student reviews, fleet IDs, and confirmed defect labels must come from real team/technician inspection — never synthetic placeholders.

---

## Step 1 — Independent 10-photo team calibration (all 3 members)

1. Ensure the calibration desk is running (`training/.venv/bin/python training/calibrate_fleet.py`) and open <http://127.0.0.1:5058/>.
2. Each student opens **only their own ID** and reviews all 10 practice photos independently, without seeing model scores or teammates' labels:
   - `230085` → <http://127.0.0.1:5058/reviewer/230085/>
   - `221297` → <http://127.0.0.1:5058/reviewer/221297/>
   - `230033` → <http://127.0.0.1:5058/reviewer/230033/>
3. Practice batch (excluded from final test metrics): `pti_003`, `pti_004`, `pti_008`, `pti_021`, `pti_022`, `pti_026`, `pti_040`, `pti_049`, `pti_055`, `pti_063`.
4. For every photo:
   - Inspect the full original image first.
   - Use **Mark another tire** for any visible tire missed by the suggested boxes.
   - Assign one label per region:
     - `visible_defect` — you can point to a concrete visible concern on the rubber/rim in this view (describe it in notes).
     - `no_visible_issue_in_view` — the pictured tire surface is clear enough to judge and shows no visible concern.
     - `unassessable` — too dark, glaring, blurred, distant, occluded, or not a tire.
   - Leave unknown truck/trailer/inspection/tire IDs **blank** rather than guessing.
5. Once all three finish (`10/10` each), reload <http://127.0.0.1:5058/> to view automatic disagreement flags. Meet together (and with the fleet contact if possible) to agree on a short written labeling rule for every disagreement.

---

## Step 2 — Fleet contact confirmation checklist

Confirm these four items with your fleet contact before expanding the app checklist or tuning cutoffs:

- [ ] **Vehicle configuration & required views:** Confirm the exact required views for one target truck configuration (today's app uses a draft two-axle straight-truck checklist with a dedicated windshield view in `truck-pti/pti/checklist.py`).
- [ ] **Retake criteria:** Ask what makes a driver photo unusable (darkness, glare, blur, distance, missing sidewall/tread) and what short retake instruction is actually actionable for drivers.
- [ ] **Vehicle & tire identities:** For the Nov 23 batch (and new sets), confirm real anonymized `truck_id`, `trailer_id`, `inspection_id`, and `physical_tire_id` / wheel position so repeated views of the same truck or tire never leak across train/val/test splits.
- [ ] **Confirmed damaged-tire examples:** If routine PTI sets have too few real defects, ask for permission to photograph technician-confirmed damaged or removed tires at the repair shop.
  - Record each distinct physical defect with a unique `defect_event_id` (multiple angles of one cut = one event).
  - **Keep shop/defect-enriched photos in a separate cohort** from routine PTI sets so routine workload and false-alert rates are never distorted.

---

## Step 3 — Main blind fleet labeling (`126` Nov 23 photos + new sets)

1. Open the main blind labeling desk at <http://127.0.0.1:5057/> (`truck-pti/.venv/bin/python training/fleet_label_desk.py`).
   - *(The previous smoke-test row on `pti_001.png` has been backed up and cleared so the database starts at `0/126`.)*
2. Reserve whole unseen trucks for final holdout **before** any model selection or threshold tuning.
3. Fill in confirmed `truck_id`, `trailer_id`, `inspection_id`, `physical_tire_id`, and `defect_event_id` consistently across views of the same hardware.
4. Back up `training/data/pti_nov23/tire_review_v1/labels.sqlite3` regularly while the desk is stopped (or export `photos.csv` and `regions.csv` from the top toolbar).

---

## Step 4 — Measure models A/B/C/D once real labels exist

Run from the project root after completing a real labeled batch:

```sh
training/.venv/bin/python training/evaluate_reviewed_fleet.py
training/.venv/bin/python training/evaluate_fleet_pipeline.py --verify-api
```

Check `training/runs/tire-sources-v1/fleet_status.json` and `fleet_pipeline.json` to compare `A_pilot`, `B_expanded`, `C_combined`, and `D_tyrenet_only` on real fleet regions and end-to-end detections (including missed wheels and crop rejections).
