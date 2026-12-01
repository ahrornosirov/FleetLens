# FleetLens final project roadmap

Updated 2 December 2026. The phases below are ordered by dependency. Team assignments are proposed.

## Project goal

Help a fleet reviewer handle a driver's pre-trip photo set faster while still finding visible concerns. For one agreed truck configuration, the reviewer should be able to see which required views arrived, inspect tire alerts against the original photo, request a specific retake, and save a finding linked to the evidence. The reviewer owns the final decision. Tire pressure, internal damage, measured tread depth and light operation require other checks.

## What the team has demonstrated

| Area | Working today | Evidence and limits |
| --- | --- | --- |
| Inspection workflow | Local app accepts driver photos, skips duplicates, offers quality hints, shows four reviewer-assigned component groups and exports findings. | One photo covers a broad group. The app cannot yet confirm which required side or wheel position is shown. |
| Wheel detection | A fleet-tuned YOLO11n locates wheels in truck photos. | Across 17 reserved photos from two sequences, wheel matches increased from 7 to 31 of 36 draft boxes. The full app produced matched scores for 30 of 36. [Wheel experiment](../../training/runs/pti-wheel-finetune-v1/README.md) |
| Visible tire condition | Four classifiers use the same frozen image features and different training photos. The live app uses the original pilot, model A. | TyreNet-only model D scored 95.7% on 347 reserved TyreNet images. On 90 fresh commercial images, it caught 46/47 labeled defects and falsely flagged 7/43 good images. [Four-model comparison](../../training/runs/tire-sources-v1/README.md) |
| Fleet evidence | 126 unique photos, a shared labeling desk and three independent practice workspaces for the same ten photos. | One fleet photo has a completed condition review. Of four classifiers, only B flagged its reviewer-marked region. All three practice queues have 0/10 completed as of this update. [Reviewed-region results](../../training/runs/tire-sources-v1/fleet_status.json) |
| Academic deliverables | Presentation, report and editable Overleaf sources. | Revise the final results after the fleet evaluation. [Current deliverables](../../outputs/FleetLens) |

## Work to finish

1. **Agree on the evidence.** Ask the fleet contact which views they actually require for one truck configuration and what makes a retake useful. All three students review the same ten practice photos independently, without model scores. Discuss disagreements on the original images with the fleet contact and record short labeling rules for visible defect, no visible issue in view, and unassessable.
2. **Build a trustworthy fleet test.** Record inspection, truck and physical tire identities where known. Reserve whole unseen trucks before tuning and keep related views together. Exclude calibration photos and previously tuned trucks from final testing. Review originals including photos with no proposed tire crop. Count distinct defect events. If routine photos yield very few examples, collect technician-confirmed damaged tires separately at the shop. Report that collection separately from routine workload estimates.
3. **Compare and fix.** Run all four classifiers on the same labeled development regions. On original submissions, trace each missed defect through wheel detection, crop quality and scoring. Fix the most frequent measured failure first. Use development trucks to choose the alert threshold and model at a workload the fleet reviewer accepts. Freeze the settings before the final test.
4. **Complete the reviewer workflow.** Implement the agreed required views. Surface photos with possible tire damage and identify missing or unusable views with a specific retake request. Link each suggested action to its photo or missing checklist item and keep the reviewer's decision in the export. Body panels, lights and reflectors, and mirrors and glass remain reviewer-assessed for this project. Automated recognition of another component is a stretch goal after the tire evaluation.
5. **Demonstrate and measure.** Use held-out trucks and complete submissions. Compare manual review with assisted review using comparable sets and balanced reviewer assignments. Avoid showing a reviewer the same set twice. Separately compare score-only prioritization with prioritization that includes quality and missing views at the same detailed-review budget. Count retake requests in both policies. Demonstrate one visible concern, one unclear or missing view, and the exported review.

## Final scorecard

| Question | What to report |
| --- | --- |
| Does the system surface real concerns? | Distinct reviewer-confirmed visible defects caught and missed end to end. Count a missed wheel as a miss. Separately record defect-positive inspections sent for review or retake. |
| How much extra work does it create? | False alerts on assessable tires and retake requests per routine inspection. Keep unassessable regions separate. |
| Does it save time? | Median active reviewer minutes per set for manual and assisted review. Record inference latency separately. |
| How much evidence supports the answer? | Counts of unseen trucks, inspections, distinct defects and assessable tires with no visible issue. With too few independent cases, report the counts and describe the result as a pilot. |

## Proposed responsibilities

| Team member | Deliverable |
| --- | --- |
| 230085 | Fleet checklist, photo labels, truck-level split and count of distinct defect events |
| 221297 | Compare four classifiers, diagnose missed defects and run the frozen evaluation |
| 230033 | Required-view checklist in the app, retake workflow, review timing and final demonstration |

All three students complete the practice batch. The first shared milestone is ten independently reviewed photos per person, one agreed labeling guide and a checklist approved by the fleet contact.
