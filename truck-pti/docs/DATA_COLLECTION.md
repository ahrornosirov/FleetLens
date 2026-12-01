# PTI pilot collection and annotation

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
