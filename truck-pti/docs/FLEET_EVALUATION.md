# Part 9 · Evaluation on unseen trucks

## Current evidence

| Check | Result |
| --- | --- |
| Staged app rehearsal | Three real archive photos loaded through the app. Tire and body model cues, a windshield retake and the exported report survived reopening. |
| Paired reviewer rehearsal | The same staged photos went to student 230033 for manual review and 221297 for assisted review. Verified that model cues appeared only for the assisted reviewer. Zero human reviews completed when the snapshot was prepared. |
| Tire evaluation on completed reviews | The active tire review database had zero completed photos. No tire condition metrics could be calculated. |
| Reserved fleet evaluation | No verified holdout submissions or independent technician outcomes had been recorded. Fleet misses, false alerts and time saved remain unmeasured. |

The [rehearsal record](../../training/runs/maintenance-practice.json) documents the staged setup. The [reviewer desk](http://127.0.0.1:5059/) is for practicing the workflow. The photos were assembled from the development archive.

## Evaluate the actual workflow

1. **Reserve trucks before tuning.** Use complete, anonymized inspection sets. Keep a truck, any connected trailer, and repeated parts or damage events in the same partition. Record which trucks and trailers were used during development so the team can rule them out. The software checks known archive images and rejects empty or mismatched submissions. Vehicle identities and crops or re-encoded duplicates still need a curator's check.
2. **Freeze the comparison.** Record the model files, thresholds, required views, and when the reviewer should refer or ask for a retake. The rehearsal uses the original tire pilot at 0.50 and the 12-epoch body pilot at 0.25. A fleet threshold can be chosen on development evidence before opening the final holdout. Mirrors, lights and glass use human review. Use the same written checklist for both reviewers.
3. **Collect independent technician findings.** Record the physical finding and disposition in the fleet manifest. Link the photo and defect event when the concern is visible. For the paired scorecard, a technician who has not seen model scores reviews the submitted evidence and sets `defect_present` to `yes`, `no` or `unknown`. A physical issue that the submitted photos cannot show remains an evidence gap for the photo evaluation. Record the independent note or work order reference with confirmed outcomes.
4. **Run paired manual and assisted reviews.** Each inspection goes to two different students. The assisted side sees capture hints plus existing tire and body results. Both reviewers decide on the evidence and record time only while active. The study records referrals and retakes separately. An extra score-only versus quality-aware queue experiment can use the frozen tire scores at the same action budget. That queue comparison measures referrals at intake.
5. **Report raw counts and denominators.** Count confirmed positive inspections with and without a defect referral, referrals on confirmed-negative inspections, and retakes. Also resolve which physical defect events were caught or missed when there are several per inspection. Time comparisons use completed pairs. Report the number of independent trucks and keep unknown ground truth visible. Compare fleet and public benchmarks in separate results tables.

## Files and commands

**Fleet coordinator (230085).** Start with complete routine photo sets from at least five different reserved trucks if available, and include cases with verified issues and cases with no visible issue requiring attention. This first batch is a pilot. Record truck and trailer IDs and the reference for the split decision in the [inspection CSV](holdout/inspections.csv). Use the fleet's records to check that development and holdout vehicles do not overlap. The legacy archive lacks vehicle IDs. Document how the fleet coordinator established independence, such as using trucks acquired after the archive was collected. Use the existing app to upload each set and assign a component to each photo.

**Technician.** Fill the [outcomes CSV](holdout/technician-outcomes.csv) from the inspection and work record, before seeing model cues. Use `yes` for a technician-confirmed concern requiring maintenance action that appears in the submitted photos, `no` when the evidence and independent check establish that no such concern appears, or `unknown` if the available evidence cannot support that decision. Record the anonymized work order or technician reference for each known outcome. Log physical issues outside the photos as evidence gaps.

For each visible event requiring maintenance, fill the [photo evidence CSV](holdout/technician-evidence.csv). Use the exported app inspection ID and photo ID from a designated evidence preparer who withholds model results. Use `asset_id` for the truck or trailer containing the affected part. Reuse the same `event_id` when another submitted photo shows the same physical issue. Enter normalized corner coordinates between 0 and 1 on the displayed app photo. For `tire_damage`, box the whole visible affected tire, since the model draws wheel regions. Use the visible damage box for `body_scratch` or `body_dent`. Use `other_body`, `lights_reflectors` or `mirrors_glass` for other visible issues. The published results show per-class counts and include manual-only classes in the overall denominator.

**Model evaluator (221297).** From the workspace root, prepare the snapshot once the reserved photo sets and component assignments are in the app. Keep the filled CSVs and outfiles in the private training data and runs directories. `--screen` runs both current app models against the same JPEGs reviewers see and saves their results in the study without modifying the original app database.

```sh
training/.venv/bin/python training/reviewer_study.py prepare \
  --holdout-manifest training/data/fleet-collection/heldout.csv \
  --study training/runs/reviewer-study-final.sqlite3 --screen

training/.venv/bin/python training/evaluate_holdout.py \
  --study training/runs/reviewer-study-final.sqlite3 \
  --manifest training/data/fleet-collection/heldout.csv \
  --truth training/data/fleet-collection/technician-outcomes.csv \
  --evidence training/data/fleet-collection/technician-evidence.csv \
  > training/runs/fleet-holdout-results.json
```

A valid hit requires a matching label and at least 0.50 intersection over union with the correct region. One cue can match one event per photo. The scorecard counts distinct physical events, inspections with correctly located alerts, and false alerts on confirmed-negative inspections. It also reports unmatched cues, manual-only photos and insufficient tire images. Unknown outcomes and missing denominators remain visible. Report how many trucks the counts cover, especially if several inspections come from the same truck.

**Reviewer study (230033).** Use the same snapshot for manual and assisted timing. Keep the technician files away from both arms.

```sh
training/.venv/bin/python training/reviewer_study.py serve --study training/runs/reviewer-study-final.sqlite3 --port 5060
training/.venv/bin/python training/reviewer_study.py summary \
  --study training/runs/reviewer-study-final.sqlite3 \
  --truth training/data/fleet-collection/technician-outcomes.csv
```

The summary with technician outcomes counts confirmed positive inspections sent only for retake separately. An inspection can receive a valid retake even if a visible concern has not yet been referred. Scores for unknown outcomes or absent denominators are left undefined.
