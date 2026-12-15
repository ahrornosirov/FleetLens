# FleetLens 2.0 inspection requirements

Part 1 draft for fleet review. Lead 230085. Proposed pilot vehicle is a tractor with tandem drive axles and one tandem-axle dry-van trailer. The archive includes tractor and trailer views. The fleet contact still needs to confirm this configuration and its required photo views. The app currently offers a provisional straight-truck checklist.

## What the reviewer needs to decide

For each configured view, FleetLens should show which component is pictured, whether the photo can be assessed and where a visible concern appears. The reviewer should be able to send a specific retake instruction or refer the evidence to maintenance. A technician records the actual maintenance decision after examining the component. The project measures how well referrals agree with those decisions.

## Proposed capture checklist

Left and right refer to the driver's position facing forward. Number axles from front to rear within the tractor or trailer. Drivers identify the unit and required view when submitting a photo. A reviewer can correct an assignment. A photo can satisfy multiple views if each required area is clearly visible and its position can be verified.

| Required view | What to show | Retake instruction when the view is missing or unclear |
| --- | --- | --- |
| Left and right steer tires | A close view per side with the visible sidewall and tread in focus | Send a close-up of the [left/right] steer tire showing the sidewall and tread. |
| Drive axle 1 and 2, left and right | A close view per axle and side of the outer tire. Record an inner tire separately when its surface can be shown and identified. | Send a close-up of the [left/right] tire on drive axle [1/2]. Keep the sidewall and tread in the frame. |
| Trailer axle 1 and 2, left and right | A close view per axle and side of the outer tire. Record an inner tire separately when its surface can be shown and identified. | Send a close-up of the [left/right] tire on trailer axle [1/2], in focus. |
| Tractor front | Visible bumper and both light housings. Add individual close-ups if needed. | Take a closer front photo showing [specific housing or bumper area] without glare. |
| Tractor left and right exterior | Each side of the cab and the visible panels. Add a close-up for any detail that needs assessment. | Show the full [left/right] cab panel and send a close-up of [area] if needed. |
| Trailer left and right exterior | Each side of the trailer body in enough detail to assess the panel surface. Add overlapping views if one image is too distant. | Retake the [left/right] trailer side from closer and keep [area] in frame. |
| Trailer rear | Rear doors, bumper and light housings. | Send a straight-on rear view showing [specific area]. |
| Windshield and both mirrors | Windshield surface and each mirror's glass and housing. Use separate views where needed. | Photograph the [windshield/left mirror/right mirror] closer from an angle without reflections obscuring it. |

A fleet reviewer should confirm how to document inner duals, coupling, undercarriage and functional checks in the fleet's existing process. Pressure, internal tire condition, measured tread depth and electrical function need appropriate inspection evidence.

## Defect classes to review with the fleet

| Component | First annotation candidates | Decision required from the fleet |
| --- | --- | --- |
| Tire | Visible sidewall cut or crack. A bulge is a candidate if confirmed examples exist. | Give examples that should trigger a maintenance referral and examples that a technician considers superficial. Record wear measurements separately if taken. |
| Body and bumper | Dent or deformation, and a clearly visible scratch | Define when cosmetic damage is logged and when damage needs maintenance review. |
| Light housing | Broken or missing housing or lens | A still photo can document the housing. Ask how the fleet records the functional check. |
| Glass and mirrors | Visible windshield crack and broken, damaged or missing mirror | Confirm required viewing angles and when uncertainty warrants an additional photo. |

Tire and body are the first candidates for automation. Class names and eligibility depend on labeled examples. The checklist also supports human review of lights, mirrors and glass.

## Review actions

| What the evidence shows | Action |
| --- | --- |
| An assessable view shows a possible visible concern | Record the component, exact position and photo. Mark the visible area if identifiable. Refer to maintenance and retain any outstanding retakes. |
| A required view is absent, dark, blurred, obscured or ambiguous | Request that view again. Include the position and the capture change needed. |
| The visible area is assessable and the reviewer sees no issue | Record **No visible issue in this view**. |
| A check requires a physical measurement or another inspection method | Record that the result is pending until the appropriate evidence is available. |

Record the image observation and maintenance outcome as separate fields. The image record includes the inspection ID, vehicle unit, view, filename, visibility status, defect label and box if identifiable. The maintenance record includes the inspection ID, part or wheel position, defect event ID, reviewer and date, disposition (**pending**, **repair required**, **monitor**, or **no repair required**), and the basis for that disposition. The technician can revise the disposition as evidence improves.

## Worked review using existing photos

The archive contains real individual photos. The source manifest has blank truck and inspection IDs for all 126 rows. The rows below demonstrate review decisions on individual photos. Vehicle identity, submission membership and maintenance outcomes remain unverified.

| Existing photo | Visible evidence | Proposed action |
| --- | --- | --- |
| [pti_003.png](../../training/data/pti_nov23/images/pti_003.png) | Side overview shows the tractor body and wheels. The tires are too distant for a detailed sidewall or tread assessment. | Use as a body overview once the side and vehicle are confirmed. Request close-ups for any missing tire positions. |
| [pti_063.png](../../training/data/pti_nov23/images/pti_063.png) | Night overview shows the vehicle from a distance, with little usable tire detail. | Request a closer, evenly lit photo of the relevant tire position. |
| [pti_104.png](../../training/data/pti_nov23/images/pti_104.png) | A close view shows a trailer dual-tire assembly. The inspection record does not establish the axle, side or maintenance outcome. | Ask the reviewer to verify the wheel position and examine the visible tread detail. Leave the repair decision pending. |

**Illustrative report entry.** If a reviewer confirms that the required left-front tire close-up is missing from a complete submission, record **Retake requested** and use “Send a close-up of the left-front tire showing the sidewall and tread in focus.” If a different photo clearly shows a possible sidewall cut, also open a maintenance referral for the photographed tire. Each action retains its own evidence.

## Fleet walkthrough and sign-off

Bring one anonymized, complete driver submission with known tractor and trailer identifiers, plus one example of a technician's disposition if available. Run through the table as the fleet would on a normal review. Record the following decisions.

- [ ] Confirm the pilot configuration and mark each row as required, optional or handled separately.
- [ ] Agree on two actionable retake instructions and which views can cover several components.
- [ ] Confirm initial defect classes and provide a referral example with its technician disposition, or note which examples the team must collect.
- [ ] Record one actual submission's required, received and missing views and the resulting actions. Attach its anonymized inspection ID and the review date.

| Sign-off field | Value to confirm |
| --- | --- |
| Fleet reviewer and date | Pending |
| Truck configuration and checklist changes | Pending |
| Real submission ID and review notes | Pending |
| Agreed defect categories and outcome fields | Pending |

Part 1 closes when the fleet contact confirms the checklist and the team records the walkthrough. The approved list supplies the view and defect fields for collection, annotation and evaluation.
