# Part 7 · Lights, mirrors and glass

FleetLens supports human review of these components today. The archive has usable examples for reviewing photo coverage, but it has no technician-confirmed light, mirror or windshield damage labels. This part records the available evidence and how to handle each view in the maintenance report.

## What the team can assess

| Component | Fleet photo evidence | Review action |
| --- | --- | --- |
| Front light housings | [pti_015](../../training/data/pti_nov23/images/pti_015.png) shows both lamp areas in daylight with partial obstruction from the grille guard. [pti_064](../../training/data/pti_nov23/images/pti_064.png) shows strong glare over the lenses. | Review visible lens and housing damage. Request a close-up of the requested housing if the lens detail is obscured. Record the separate functional check in the fleet process. |
| Rear light housings | [pti_110](../../training/data/pti_nov23/images/pti_110.png) shows both lower lamp groups from the rear. [pti_035](../../training/data/pti_nov23/images/pti_035.png) shows light output at capture with glare around the illuminated lenses. | Review each required group. Ask for a close view of the specific lens when detail is insufficient. |
| Mirrors | [pti_002](../../training/data/pti_nov23/images/pti_002.png) shows the housing and mount with the reflective face outside the angle. | Record whether the housing, mount and reflective face are assessable. Request a close-up from an angle that shows the glass, housing and mount. |
| Windshield | [pti_133](../../training/data/pti_nov23/images/pti_133.png) shows the windshield with prominent tree reflections. | Ask for an angle with fewer reflections and a close view of any suspected crack. Save windshield observations under Mirrors and glass until the checklist has a dedicated windshield view. |

These are examples of view coverage and photo limitations. They have no verified defect or repair decisions. The [eight-photo worksheet](../../training/data/fleet-collection/lights-mirrors-glass-review.csv) leaves all labels and dispositions open for the team to record.

## Dataset evidence

| Source | What it provides | Decision |
| --- | --- | --- |
| [CarDD authors’ release](https://cardd-ustc.github.io/) | Passenger-car boxes and masks for broken lamps and shattered glass. Its generic crack class can also cover vehicle body components. [Annotation examples](https://cardd-ustc.github.io/docs/CarDD.pdf#page=2) | Candidate for a future lamp or glass baseline if the team obtains research consent. Shattered glass does not establish a windshield crack label or a mirror condition label. |
| [SYNDCAR v1](https://data.mendeley.com/datasets/hzpj48krdt/1) | 245 images with synthetic damage. Labels include broken lights and broken glass. Mirror polygons locate each mirror. | Useful as a research comparison if the archive becomes accessible. Train mirror condition only after gaining explicit damage annotations. |
| [Harvard Dataverse body benchmark](https://doi.org/10.7910/DVN/MV5EME) | The 525 generic broken labels can describe cracks, punctures, broken lights or glass, and missing parts. [Author class definitions](https://github.com/marcellogrec/vehicle-damage-detection) | Use individual reviewed boxes to assign component-specific labels before adapting this source. The current FleetLens checkpoint recognizes scratches and dents. |
| [windShield v1](https://universe.roboflow.com/car-damage-vlmqw/windshield-hw20j/dataset/1) | Publisher lists 32 photos, one broad damage label and one test image. [Class list](https://universe.roboflow.com/car-damage-vlmqw/windshield-hw20j) | Candidate for an exploratory sample check. Fleet performance needs more labeled cases with identifiable vehicles. |
| [Vehicle Surface Defects catalogue](https://github.com/lonlonago/Vehicle-Surface-Defects-Auto-Body-Holes-Scratches-and-Damage-Detection-Dataset) | The seller lists separate front windscreen, headlight, tail light and side mirror damage labels. The repository contains previews and directs buyers to a paid export. | Leave out of training until license, provenance and test grouping can be verified. |

## Checks performed in the app

An isolated inspection run confirmed that reviewers can assign front-light and mirror views, save targeted recapture findings and preserve the notes in the export. Windshield notes saved under Mirrors and glass. The draft straight-truck checklist has no dedicated windshield entry.

The whole-image quality check returned no flags on the seven photos used in the workflow test, including the glare example [pti_064](../../training/data/pti_nov23/images/pti_064.png). A photo can have adequate overall brightness and still lose the lens detail. Add an explicit manual option for **Unable to assess this component** and preserve the reason in the maintenance report.

## What advances this work

The next integration can export separate evidence, findings and retake instructions for these components. For a later automated pilot, collect confirmed damaged components and clear comparison views. Include lights with and without glare, reflective glass with and without a visible defect, and mirror photos that show the glass and mounting. Record the exact position, box the visible damage, and group repeat angles by physical part. Measure misses and false alerts on newly collected whole trucks before allowing the app to make an automatic referral for any of these classes.
