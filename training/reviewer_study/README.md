# Manual and assisted fleet photo review

Each real inspection set goes to two different students. One reviews the photos manually. The other sees the same photos with FleetLens capture hints, cached wheel regions, tire alerts and experimental body boxes. This comparison measures the reviewer's decisions on the complete photo set. Their previous FleetLens notes, assignments and findings are hidden in both arms.

## Practice on the project Mac

Open the [study desk](http://127.0.0.1:5059/) and choose your student ID. Only reviewers with assignments appear. The clock starts when the photos have loaded and you click **Start review**. Use **Pause review** for interruptions. Switching away from the window pauses the clock and hides the inspection until you resume. Click a photo to enlarge it in the page. Choose the action for the inspection and give its photo number, finding or missing view. Results are saved per inspection.

The maintenance rehearsal uses one staged inspection with three archive photos. Student 230033 reviews manually and 221297 reviews with the model cues. The older five-photo pilot snapshot is still available for practice. Each block of three new inspections gives every team member one manual and one assisted review.

From the project root, use these commands. Run the preparation command only to create a new snapshot. It reads the app database and uploads, copies the relevant image evidence and cues into the study, and preserves existing reviews.

```sh
training/.venv/bin/python training/reviewer_study.py prepare
training/.venv/bin/python training/reviewer_study.py serve --study training/runs/maintenance-practice.sqlite3
training/.venv/bin/python training/reviewer_study.py summary --study training/runs/maintenance-practice.sqlite3
training/.venv/bin/python training/reviewer_study.py export --study training/runs/maintenance-practice.sqlite3
```

The export command writes CSV to standard output. It includes the cohort, source inspection ID, truck, reviewer, mode, measured active seconds, decision, and notes. Empty decisions are pending. The summary uses only completed pairs to calculate median active seconds, median paired time difference, and numbers of sets referred or sent for retake. Time saved can be negative. The recorded quantity is focused, unpaused time. A reviewer who leaves the foreground page unattended must pause it.

## Final study with reserved trucks

1. Before any model selection or threshold tuning, identify whole trucks to reserve. Verify vehicle identity and original inspection membership against fleet records. Schedule different reviewers who have not seen those sets in earlier reviews. Keep practice IDs, repeated tires, and the November development collection out of final evaluation. Use several independent trucks and enough submissions for all three students to take both roles.
2. Collect the reserved complete submissions in the fleet app. Freeze the configuration and model, then run its tire and body checks on eligible photos before preparing the study. Save the component assignments so the snapshot can select the appropriate model cues. Give both reviewers the same written vehicle checklist before they start the timer. The assisted view shows stored model results and capture hints. Record cue availability during preparation. Ground truth must be obtained independently of the timed reviews.
3. Prepare a CSV with one row per final inspection. Required columns are `inspection_id,truck_id,split`. Use the app's inspection ID, the verified truck ID and the value `holdout`. The preparation step checks IDs against the source, rejects pilot filenames and known exact image hashes, and checks repeated image hashes across cases. Renamed, cropped or re-encoded views and repeated vehicle identities require the curator's checks.
4. Prepare a separate file for the final study. Reviewer assignments are reproducible and randomized by inspection. Each case goes once to each arm and once per assigned reviewer. Use the final filename with every subsequent command.

```sh
training/.venv/bin/python training/reviewer_study.py prepare --holdout-manifest heldout.csv --study training/runs/reviewer-study-final.sqlite3
training/.venv/bin/python training/reviewer_study.py serve --study training/runs/reviewer-study-final.sqlite3 --port 5060
training/.venv/bin/python training/reviewer_study.py summary --study training/runs/reviewer-study-final.sqlite3
training/.venv/bin/python training/reviewer_study.py export --study training/runs/reviewer-study-final.sqlite3
```

Interpretation requires the number of completed pairs and distinct trucks. Add `--truth technician-outcomes.csv` to the summary to join independent findings by inspection ID and count misses, false referrals and retakes. Use `inspection_id,defect_present,reference`, with outcomes `yes`, `no` or `unknown` and a technician reference for known outcomes. The existing software measures a set-level referral. A fleet reviewer should reconcile the returned evidence against the physical events to make event-level claims.
