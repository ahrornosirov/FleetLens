# FleetLens 2.0 | Ten-part project plan

Updated 14 December 2026. The leads are proposed. Each checkbox marks a deliverable the team can verify.

## Project goal

Use driver photos to show a fleet reviewer where a truck may need maintenance. For each supported component, identify the visible concern, highlight its location and recommend an action. Ask for a specific replacement photo when the evidence is inadequate. Compare referrals with independent technician findings and measure the time reviewers spend per inspection.

A repair decision comes from the technician. A photo can show surface damage while leaving pressure, internal condition, exact tread depth or electrical function unknown. The app should describe the evidence available for each view.

## What the team has demonstrated

| Area | Working today | Evidence and limits |
| --- | --- | --- |
| Inspection workflow | Local app accepts driver photos, skips duplicates, offers quality hints, shows four reviewer-assigned component groups and exports findings. | The optional draft straight-truck checklist has eleven reviewer-assigned views and saves specific retake requests. The fleet needs to confirm this checklist. |
| Wheel detection | A fleet-tuned YOLO11n locates wheels in truck photos. | Across 17 reserved photos from two sequences, wheel matches increased from 7 to 31 of 36 draft boxes. The full app produced matched scores for 30 of 36. [Wheel experiment](../../training/runs/pti-wheel-finetune-v1/README.md) |
| Visible tire condition | Four classifiers use the same frozen image features and different training photos. The live app uses the original pilot, model A. | TyreNet-only model D scored 95.7% on 347 reserved TyreNet images. On 90 fresh commercial images, it caught 46/47 labeled defects and falsely flagged 7/43 good images. [Four-model comparison](../../training/runs/tire-sources-v1/README.md) |
| Fleet evidence | 126 unique photos, a shared labeling desk and three independent practice workspaces for the same ten photos. | The active desk has zero completed condition reviews. The test entry in a backup is excluded. All three practice queues have 0/10 completed as of this update. [Reviewed-region results](../../training/runs/tire-sources-v1/fleet_status.json) |
| Academic deliverables | Presentation, report and editable Overleaf sources. | Revise the final results after the fleet evaluation. [Current deliverables](../../FleetLens_Final_Submission) |

## Ten parts to complete

- [ ] **1. Define the inspection and repair question** — 230085, with the fleet contact

  [Draft inspection requirements](INSPECTION_REQUIREMENTS.md) are ready for fleet review. The draft uses a tractor and dry-van trailer and includes a walkthrough with real archive photo examples. Confirm the configuration, required views and referral criteria with the fleet contact, then record the walkthrough of one complete submission.

- [ ] **2. Audit public damage datasets** — 221297

  The [damage dataset audit](DAMAGE_DATASETS.md) identifies a CC0 source for the body damage baseline, two tire localization candidates and the exact fleet photos Part 3 needs. The body archive is downloaded and verified, including the labels and sample overlays. Tire export access and annotation inspection are still pending.

- [ ] **3. Collect fleet evidence and reserve test trucks** — 230085

  The [Part 3 intake guide](DATA_COLLECTION.md#part-3-intake) links the populated 126-photo development manifest and gives first-batch targets for routine PTI and shop examples. Real truck and inspection IDs, technician-confirmed damage and fresh submissions from reserved vehicles are pending.

- [ ] **4. Label the actual damage** — All three, coordinated by 230085

  The [annotation guide](DAMAGE_ANNOTATION.md) and public body damage benchmark are ready. The benchmark has 1,466 checked image and label pairs across training, validation and a reserved public filename batch. Complete the ten-photo calibration exercise and have a technician verify the fleet defect boxes and a sample of clear views. Count distinct events before choosing the fleet classes for training.

- [ ] **5. Build the tire damage detector** — 221297

  The [tire labeling desk](http://127.0.0.1:5057/) now records and exports tight cut and crack boxes inside a tire region. The active fleet dataset still needs technician-confirmed examples. Compare the four existing classifiers on the same labeled development regions. Train a compact detector on localized defects where examples permit. Run it on original submissions through the wheel detector. Trace missed defects to wheel detection, image quality or damage scoring. Finish with a reproducible checkpoint, per-class results and real examples of hits and misses.

- [ ] **6. Detect body dents and scratches** — 221297 with 230085

  The longer YOLO11n run improved public mAP50 from 0.304 to 0.377. At confidence 0.25 it matched 39 of 63 scratches and 8 of 74 dents. The fleet archive audit counts alerts on 60 unreviewed photos. Review the 12-photo sample and add technician-confirmed positive and clear truck panels to measure false alerts per inspection. [Body damage evaluation](BODY_DAMAGE_EVALUATION.md)

- [ ] **7. Evaluate lights, mirrors and glass** — 230085 with 221297

  The [component evidence audit](LIGHTS_MIRRORS_GLASS.md) and an eight-photo review batch are ready. Keep lights, mirrors and glass under human review for the pilot. The fleet still needs technician-confirmed training and test examples for these classes. The current app exports manual retakes. The maintenance report needs a dedicated windshield view and component-level assessability.

- [x] **8. Integrate the maintenance report** — 230033

  The app shows tire and experimental scratch-and-dent cues, manual findings, and retake requests with links to the evidence. The updated draft has a dedicated windshield view. Verified on a staged three-photo inspection through upload, model inference, retake, database reopen and JSON export. [Maintenance report instructions](../README.md#maintenance-report)

- [ ] **9. Test the complete system on unseen trucks** — All three, coordinated by 221297

  The [evaluation protocol and intake templates](FLEET_EVALUATION.md) are ready. The automated scorecard checks whether a model alert overlaps the technician's actual evidence, counts repeated views of one issue once, and reports false alerts on verified negative inspections. The paired study separately measures reviewer referrals and time. Zero reserved fleet submissions and zero independent technician findings are available for scoring.

- [ ] **10. Deliver the final demonstration and research results** — 230033 with the team

  The [demonstration walkthrough](FINAL_DEMO.md), slides, report, Overleaf sources, and staged export are ready for rehearsal. They include a labeled public tire example, a false alert, a missed public dent and a live windshield retake. Finish with a teammate rehearsal and add a technician-confirmed visible problem and clear comparison from a reserved fleet inspection when Part 9 evidence arrives.

## How to work in parallel

Start parts 1 and 2 together. During collection, all three members can complete the ten practice reviews. Once the label definitions are stable, 230033 can build the report using clearly marked demonstration cases. Concentrate model work on tires and body damage first. If a component lacks verifiable examples, document that gap and keep its inspection manual. Reserve the final test until the enabled classes, models and thresholds are fixed.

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
| 221297 | Tire and body damage models, error analysis and frozen evaluation |
| 230033 | Damage overlays, maintenance reports, reviewer study and final demonstration |

All three students complete the practice batch. The first shared milestone is ten independently reviewed photos per person, one agreed labeling guide and a checklist approved by the fleet contact.
