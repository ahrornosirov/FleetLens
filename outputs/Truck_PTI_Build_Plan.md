# Automated Review of Truck Pre Trip Inspection Photos

**Build plan and feasibility assessment — 27 October 2026**

The project automates the fleet team's first review of submitted truck photo sets. It checks evidence coverage and image quality, flags supported visible damage, and prepares an exception report. The useful outcome is less time spent searching through routine photographs, with measured control of missed defects.

Confirmed by the team: three members, a MacBook M3 Pro, an NVIDIA RTX 5060 with 8 GB VRAM, access to real trucks/tires, and a workflow in which drivers submit a set of photos. The deadline, operating systems, RAM, storage, broader photo-use permissions and actual defect counts remain unknown. This plan assumes ten weeks and approximately 10–15 hours per member each week (300–450 team hours). It is a proposal; no performance has been measured.

## 1. How realistic is completion?

| Outcome | Subjective probability of completing it under the assumptions above |
|---|---:|
| Photo upload, required-view checks, quality flags and review dashboard | 90–95% |
| Integrated final project covering four component groups and two or three validated visible-defect families | 75–85% |
| Measurable reduction in review time while preserving a high observed recall on held-out trucks | 50–65% before the data pilot |
| Every possible truck defect detected and full PTI approval from photos alone | Not a feasible claim from this input |

**My working estimate for the recommended final-project scope is about 80%.** These are engineering judgments, not statistically calibrated probabilities, model accuracy, or the percentage of PTI work that will be automated. They assume basic Python/ML skills, regular access to annotated examples, a working GPU environment and scope discipline. The estimates should be revised after the week-2 data audit and week-4 baseline. A shorter deadline lowers confidence; the six-week fallback appears below.

The largest uncertainty is real defect data. A thousand nearly identical normal photographs do not replace examples of actual damage. Your GPU is a reasonable starting point for small models, but compatibility, memory and useful image resolution must be verified in the first week. No purchase is needed before that pilot.

## 2. The finished demonstration

1. A driver or reviewer selects a vehicle configuration and uploads its PTI photo set.
2. The system assigns photos to views/components and checks them against that vehicle's required-view checklist.
3. Missing, duplicated, dark, blurred or obstructed views receive a specific recapture/review reason.
4. Component models highlight supported visible anomalies or named damage classes.
5. A dashboard shows the original photos, marked regions, evidence status, model version and reviewer decisions.
6. The system produces a downloadable report and places the submission in a routine or exception queue.

Example report: “Left rear light view missing. Right front tire photo too dark. Possible panel scratch highlighted. Remaining required views present.” Each finding links to evidence. A low anomaly score is not a calibrated probability and does not establish mechanical safety.

During evaluation, every submission remains checked by a reviewer. The system's ability to reduce detailed review is measured in a controlled study. Passing a photo-coverage check is not passing the physical pre-trip inspection.

## 3. Whole-truck coverage with bounded defect claims

| Component group | First-version check | What extra evidence is needed |
|---|---|---|
| Tires and wheels | Required views; visible cuts/cracks and unusual surface regions | Clear close-ups; varied normal tread/lettering; verified damage labels |
| Exterior panels and bumpers | Required views; visible dents and scratches | Fleet-specific examples; cosmetic findings kept separate from safety judgments |
| Lights and reflectors | Required views; visible broken lenses or missing expected units where configuration is known | Labels for supported configurations; a still image alone does not establish function |
| Mirrors and glass | Required views; visible breakage or cracks where sufficiently resolved | Clear views and real examples; tiny cracks may require recapture |

Coverage checking applies to all four groups. Defect recognition launches only for the two or three families that pass the data audit. If an unsupported defect class is visible, an anomaly score may flag it, but this cannot be promised. Missing components are only inferred when the expected configuration and relevant view are known. Missing photographs are a separate, easier task.

Pressure, internal tire faults, lug-nut torque, brake operation, hidden leaks, coupling engagement and exact tread depth cannot be certified by this photo workflow. Fleet policy should retain other inspection evidence. FMCSA's equipment guidance covers a broader set of checks than photographs can establish.[5]

## 4. Research contribution and fair test

**Question:** Does quality-aware routing improve defect-referral recall at a matched manual-review budget compared with the same visual models using score-only routing?

The baseline uses the same component predictions, damage/anomaly scores and required-view rules. The proposed policy adds measured image quality and visibility, routing unusable or ambiguous evidence to recapture or review. Both policies use thresholds chosen only on validation data. Compare them at equal detailed-review budgets, then report the full recall-versus-workload curve. A secondary experiment adds conservative lighting normalization; it must demonstrate that fine cracks are not suppressed.

**Defect-referral recall** is the fraction of submissions containing a supported visible defect that are routed to review or recapture. This is separate from the detector's ability to identify and localize the defect. A **false-clear** is a submission containing such a defect that is routed as routine. Report both referral recall and localized detector recall so that routing everything to a person cannot masquerade as successful detection. Recapture consumes the review budget and has its own driver-time cost.

Reusing detectors and PatchCore is implementation work. The research contribution is the tested routing policy and evaluation on real fleet submissions under changing capture conditions. Improved performance is a hypothesis, not a novelty or publication promise.

Three evaluation units are required:

- **Image/component:** damage precision/recall, PR-AUC, localization overlap where masks/boxes exist, quality classification, and view classification.
- **Submission:** missing-view precision/recall, false-clear photo sets, percentage routed to detailed review, recapture rate and processing time.
- **Reviewer:** active time per set, supported defects missed, corrections and agreement. Use balanced groups of sets/reviewers to avoid showing the same reviewer the same packet twice immediately.

Report every ambiguous or rejected set. Counting only accepted photos would inflate apparent performance. Count driver recapture burden alongside fleet review time. A real-world workload estimate needs a naturally sampled test set; a defect-enriched challenge set is useful but cannot estimate routine prevalence.

Provisional engineering goals are at least 95% recall for missing required views, 90% recall for supported visible defects, and 30% less active reviewer time. These are aspirational pilot targets, not predictions or release criteria. With few positive examples, report wide confidence intervals and raw counts. Do not claim high reliability from a handful of successful examples.

## 5. Data collection and labels

**Week-1 pilot:** Audit 30–50 historical photo sets from at least 10 trucks if available. Record actual views, image sizes, image quality, repeated uploads, truck configurations and visible damage. Confirm the permitted storage and research use of historical submissions; access to photograph trucks does not automatically cover every existing fleet record.

**Working collection target:** 200–300 sets from approximately 20–30 distinct trucks, normally a few thousand photographs. The number is a planning target, not proof of statistical adequacy. A vehicle checklist may require roughly 12–18 views or more depending on its axle/trailer configuration. Use the fleet's actual checklist; do not impose one universal photo count.

Try to obtain 60–100 independent real defect events across the selected families, including permitted images from repairs or removed damaged parts. Count multiple photographs of the same scratch as one event. Final class selection depends on actual counts; ten examples of a rare class permit only exploratory conclusions. Public car-damage data can help initialization but cannot validate truck performance.

Store: anonymized truck ID, physical-part ID when available, inspection ID, capture date, view label, image-quality label, component box, damage label/region, label uncertainty and reviewer. Labels should distinguish normal, visible supported defect, unclear and not assessable. An experienced fleet technician should review defect labels and adjudicate disagreements on a double-labeled subset.

Use a provisional 60/20/20 split by truck, adjusted for the small number of available vehicles and defect balance. All dates, images, crops and augmentations of a truck remain together. Group removed parts by physical identity; remove near duplicates across public/fleet sources. Keep the test set sealed until choices are fixed. Repeat training with three seeds when relevant and bootstrap confidence intervals by truck. If the held-out set is too small, describe a case study rather than claim deployment readiness.

## 6. Technical implementation

Use the RTX machine for model development and the MacBook for the application, data review and reporting. Run one compact model at a time. Start with 256–512 pixel component crops, small batches, frozen pretrained features and mixed precision only after the environment passes a smoke test. Increase or tile resolution when small defects disappear; measure the trade-off. Avoid training a large vision-language model.

| Layer | Proposed starting implementation |
|---|---|
| Intake | Simple web upload, inspection ID, configured vehicle checklist, local/object file storage |
| View/component identification | Small pretrained classifier or detector, fine-tuned on fleet labels; driver-selected view slots are the fallback |
| Quality and evidence | Blur/exposure/visibility features; near-duplicate checks; expected-view matrix |
| Named damage | Compact supervised detector/segmenter using fleet labels; public data supplementary |
| Unusual appearance | PatchCore on a bounded component category such as tires; optional until it beats simpler alternatives |
| Routing | Validation-tuned score and quality rules; explicit review/recapture reason; no invented probability |
| Application | Python inference service, lightweight dashboard, SQLite for prototype metadata, report export and reviewer audit log |

Version-pin code and model weights after the first successful environment test. Record data split IDs, random seeds and preprocessing. A large all-purpose model is not required to demonstrate the workflow.

## 7. Ten-week plan and technical ownership

| Week | Deliverable | Lead | Decision or evidence |
|---|---|---|---|
| 1 | Observe fleet process; inspect sample PTIs; run GPU smoke test | Member 1 + 2 | Confirm actual inputs and resources |
| 2 | Annotated pilot, agreed view checklist and fixed supported classes | Member 1 | Freeze feasible scope; establish grouped splits |
| 3 | Upload-to-report skeleton and component/view baseline | Member 3 + 2 | A complete packet can move through the app |
| 4 | Defect/anomaly baseline on fleet validation data | Member 2 | Measure false alarms, misses, memory and runtime |
| 5 | Quality routing, missing-view and duplicate checks | Member 2 + 3 | Compare to score-only routing on validation data |
| 6 | Integrated multi-component review dashboard | Member 3 | Reviewer can inspect, correct and export findings |
| 7 | Freeze models/thresholds; run held-out evaluation | Member 1 | Record full packet metrics and failure cases |
| 8 | Ablations and balanced reviewer-time study | All | Test research claim and driver recapture burden |
| 9 | Fix software defects; finalize analysis | All | Reproducible run and defensible results |
| 10 | Final report, presentation and rehearsed demo | All | Deliver code, documentation, data statement and limitations |

Member 1 owns data and evaluation; Member 2 owns models and the research comparison; Member 3 owns application and integration. Names and IDs must replace these role labels before submission. Every member contributes technical work and reviews another member's output.

**If only six weeks are available:** keep upload, view coverage, quality checking, two defect families and the routing comparison. Merge weeks 1–2, 3–4 and 7–8. Use guided upload slots and skip automatic missing-part reasoning, video, VLMs and additional anomaly backbones. Keep the held-out evaluation and basic reviewer study.

## 8. Decision gates and fallback

- **End of week 2:** If classes lack real examples, preserve the whole-truck evidence workflow but reduce the named damage families. Recalculate feasibility based on actual data.
- **End of week 4:** If fine defects remain invisible or alerts overwhelm reviewers, require close-ups, limit supported configurations and compare on that stated domain. Report this constraint.
- **End of week 6:** If automatic view recognition is weak, use guided view slots and validate the uploaded photo against the slot. The quality/routing research question remains testable.
- **Before the final study:** Freeze the code, model, thresholds and test IDs. A negative result is still a valid project if the evaluation is rigorous and the application works.

Do not make successful prediction a graduation dependency. The deliverable is a functioning review prototype plus a fair experiment. Full production autonomy would require substantially more validation, operating procedures, monitoring and evidence beyond photos.

## 9. Sources and resource status

1. Roth et al. **Towards Total Recall in Industrial Anomaly Detection.** CVPR 2022. [Paper](https://arxiv.org/abs/2106.08265), [official PatchCore code](https://github.com/amazon-science/patchcore-inspection). Code inspected; execution not yet tested.
2. Wang, Li and Wu. **CarDD: A New Dataset for Vision-Based Car Damage Detection.** IEEE T-ITS, 2023. [Paper](https://doi.org/10.1109/TITS.2023.3258480), [official resource page](https://cardd-ustc.github.io/). Licensing form required; dataset access pending.
3. Yang et al. **PIAD: Pose and Illumination agnostic Anomaly Detection.** CVPR 2025. [Official project](https://kaichen-yang.github.io/piad/). Related work on illumination and pose; not required for the first implementation.
4. Heckler-Kram et al. **The MVTec AD 2 Dataset: Advanced Scenarios for Unsupervised Anomaly Detection.** IJCV, 2026. [Paper](https://doi.org/10.1007/s11263-026-02743-0). Supports the need to test lighting shifts; industrial data does not establish truck performance.
5. FMCSA. **Motor Carrier Safety Planner, section 6.3.4.** [Equipment, Inspection, and Use](https://csa.fmcsa.dot.gov/SafetyPlanner/MyFiles/SubSections.aspx?ch=23&eta=41714&sec=68&sub=166). Physical inspection scope is broader than visible-photo review.

The separate proposal follows the supplied course template. It still requires member names/IDs, group identifier, deadline and lecturer approval before submission. OpenAI Codex assisted with planning and drafting; the team should verify sources, data terms and all implementation claims.
