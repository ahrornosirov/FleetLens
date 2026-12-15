# PTI pilot collection and annotation

## Part 3 intake

The [fleet photo manifest](../../training/data/fleet-collection/fleet-photo-manifest.csv) contains the 126 archived photos. The images are distinct by decoded pixel hash. Archive hints suggest 57 wheel-area photos, 60 exterior overviews and 9 connection or undercarriage views. There are 53 photos without a proposed close tire crop, and these still need a review of the original. None of the 126 rows has a verified truck and inspection ID, and the active label desk has zero completed condition reviews. The legacy photos start in the development pool. The `wheel_pilot_split` column records their use in the earlier wheel experiment. The final fleet test has zero assigned photos.

### First collection batch

1. **230085:** Bring over one complete, anonymized driver submission with the inspection date, truck and trailer IDs, and the agreed views. Keep the full submission, including poor or missing views in the inspection record. Also ask for the original filename-to-inspection mapping for the November archive if the fleet can recover it.
2. **230085 with the tire shop:** Collect a first batch of 10 distinct technician-confirmed tire cuts or cracks. For each case, save one close damage photo and one view showing the wheel or part context. Collect 10 clear comparison views from different tires. Count two angles of the same cut as one defect event.
3. **230085 with the fleet reviewer:** Collect a first batch of 10 distinct dents or scratches on tractor cabs or trailer panels. Take one close photo and one wider view per defect. Collect 10 clear comparison views showing typical seams, grime or reflections.
4. **All three students:** Review the ten existing practice photos independently using the [calibration checklist](FLEET_CALIBRATION_CHECKLIST.md). Resolve label disagreements before dividing the remaining archive photos.

These first-batch counts are collection targets. Use the resulting counts per class and physical event to scope training and plan a larger independent test.

### How to add evidence to the manifest

- Add one row per original photo. Paths are relative to the manifest folder. Use stable, anonymized `truck_id`, `trailer_id` and `inspection_id` values from the fleet's records. Keep a consistent `part_id` where the physical part can be identified. A shop photo of a removed tire can have a part ID and a technician reference with its truck ID blank if the shop does not know it.
- Use `routine_pti` for normal incoming submissions and `shop_enriched` for deliberately collected defect and comparison photos. Preserve the connection between repeated images using the same `defect_event_id`. The automated `view_suggestion` and `draft_close_crops` fields are review hints. Fill `exact_view`, `visibility` and `visible_defect` from actual review.
- Record the technician's decision separately as `repair_required`, `monitor`, `no_repair_required` or `pending`. Use an anonymized work order reference or signed review note. A single photo row can link to multiple later region annotations when a component has several findings.
- Leave identity, view and defect fields blank when unknown. Keep unresolved rows in the development pool until the evidence supports an assignment. Preserve originals locally. Record missed required views at inspection level rather than inserting a fake photo row.

### Reserve the final test before training

Collect fresh submissions from identified trucks and trailers that the team can verify were absent from development. Keep linked trucks, trailers, parts and defect events in the same split. If two tractors pulled the same trailer, review the grouping before assigning either one. Treat a relabeled filename, duplicate or crop as another copy of the same evidence. Use routine submissions to estimate false alerts and reviewer time. Use independently held-out shop photos to measure defect detection with extra positives, and report the cohort in the results. Choose thresholds on development data and keep the final test reserved until the model is fixed.

## Collection planning

Start with 30–50 existing photo sets from at least 10 trucks if available. Have a fleet reviewer explain the required views and how they identify an incomplete submission. The first batch determines the supported truck configurations and defect families.

## Collection record

For each set, record an anonymous truck ID, inspection date, configuration (tractor/trailer and relevant layout), submission ID, and permission/access status. Preserve originals in controlled storage separate from application derivatives. Do not place real fleet data in the repository. Avoid unrelated faces and personal information in project exports.

For each photo, record:

- Original file reference and submission ID.
- Component group and exact physical view (for example left steer tire sidewall, right mirror, rear lamp assembly).
- Whether the required component is identifiable, fully visible, and adequately lit/in focus.
- Visible defect type, region, and technician/reviewer confirmation; allow uncertain labels.
- Repeated damage-event ID so many photos of one damaged part count as one event.
- Recapture reason and any unrelated objects or occlusion.

A normal label means the supported visible issue was not observed in that image; it does not establish mechanical condition. Never manufacture damage on an operating vehicle for data collection.

## First labeling session

All three members label the same 10–15 photo sets independently. Compare disagreements with the fleet reviewer, revise definitions, then divide the remaining sets. Preserve unresolved cases as uncertain rather than forcing a normal/defect label.

Current app labels cover one component group and one finding per photo. Detailed regions and multiple component instances will need a later annotation workflow. Use the sample manifest as the starting index; it is not a completed dataset.

## Split and data gate

Split by truck, provisionally 60% training / 20% validation / 20% test. Keep all dates and duplicate/cropped images of a truck together. If removed parts are photographed separately, group by physical part and damage event. With few trucks, test evidence will be weak; record exact counts rather than treating the percentages as evidence of scale.

At the end of Week 2, count distinct damaged parts/events in each candidate class and split. Select only 2–3 classes with meaningful training and held-out examples. Targeting 60–100 distinct real damage events across supported classes is a collection goal, not a sufficiency guarantee. If damage is scarce, reduce the number of defect types and focus the main evaluation on coverage and image quality.

Keep test trucks and their labels untouched during model/threshold selection. Confirm the real required-view checklist before implementing view completeness; today's four-group display is only a preliminary coverage aid.
