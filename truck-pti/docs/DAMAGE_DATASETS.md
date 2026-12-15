# Part 2 · Damage dataset audit

The first targets are tire sidewall cuts or cracks and body scratches or dents. A damage detector needs a box or mask around the visible defect. The existing tire classifiers use whole-image condition labels. They are useful baselines when comparing whether a localizer improves the review.

## Shortlist

| Source | Verified contents | FleetLens decision |
| --- | --- | --- |
| [Damaged Cars Dataset, Harvard Dataverse v2](https://doi.org/10.7910/DVN/MV5EME) | CC0. The authors describe 2,290 RGB images from logistics and transportation operations, with 3,467 scratch, 867 dent and 525 broken annotations. These are object counts reported by the authors. | First body damage baseline. Start with scratches and dents. The broad broken class includes several kinds of damage, so it cannot directly provide a broken-light or damaged-mirror label. [Author repository and class definitions](https://github.com/marcellogrec/vehicle-damage-detection) |
| [tire damage v1, yoloing](https://universe.roboflow.com/yoloing/tire-damage/dataset/1) | Publisher lists CC BY 4.0 and 2,160 box-labeled images with no export augmentation. Candidate labels include crack and sidewall cut. The documentation does not give class counts or physical tire IDs. | Candidate for tire localization. Check the label boundaries, photo origins and commercial-tire representation before training. The download endpoint returned HTTP 403 during this audit. |
| [Tyre-SEG v22](https://universe.roboflow.com/tyre-ntnzk/tyre-seg-6jqy6/dataset/22) | Publisher lists CC BY 4.0 and 6,019 exported images with instance masks and training augmentations. The project lists cut, crack and sidewall bulge among its classes. | Secondary localization candidate. Count unique originals and verify which masks outline the defect after access. [Project class list](https://universe.roboflow.com/tyre-ntnzk/tyre-seg-6jqy6) |
| [Commercial tire condition photos](https://doi.org/10.17632/bn7ch8tvyp.1) and [TyreNet v1](https://doi.org/10.17632/32b5vfj6tc.1) | CC BY 4.0. These are existing FleetLens sources with binary image-level labels. | Keep the four classifiers as baselines. A technician can identify candidate defects for new boxes. Existing labels give no defect coordinates. [Local comparison](../../training/runs/tire-sources-v1/README.md) |
| [CarDD](https://cardd-ustc.github.io/) | 4,000 passenger-car damage images, including scratches, dents, shattered glass and broken lights. The authors provide masks and boxes and require prior consent. | Secondary body, glass and lamp source if the team obtains access. The flat-tire category does not supply cut or crack labels. [License form](https://cardd-ustc.github.io/docs/CarDD_license.pdf) |
| [Trucks Damage Dataset](https://huggingface.co/datasets/salim4n/trucks-damage-dataset) | Uploader reports 795 images with COCO boxes and masks. The card gives no license and reports only six broken-lamp annotations. | Seek rights and provenance confirmation before considering it for training. |
| [SYNDCAR v1](https://data.mendeley.com/datasets/hzpj48krdt/1) | CC BY 4.0. 245 images with synthetic damage, including scratches, cracks, broken lights and broken glass. Damage labels are in YOLO box format. The published ZIP is 3.2 GB. | Optional comparison for light and glass damage. The official archive endpoint returned HTTP 403 during this audit. |

## What the published body labels contain

The [downloaded ZIP](../../training/data/logistics-damage-v2/damages.zip) matches the publisher’s checksum and passes the ZIP integrity test. It contains 2,290 images paired one-to-one with 2,290 YOLO label files. All label files contain boxes. The archive has no designated train, validation or test folders. The observed box counts match the authors' totals. See the [annotation counts](../../training/data/logistics-damage-v2/annotation-audit.json) and [twelve labeled samples](../../training/data/logistics-damage-v2/sample-overlays.jpg).

The sample primarily shows passenger-car close-ups, including bumper scuffs, dents near panel seams and damage that occupies a small part of the image. This makes the release suitable for an initial body damage experiment. The audit found no fleet vehicle IDs or clear negative label files. Use independent routine truck submissions to measure false alerts and whether locations are correct under fleet capture conditions.

## What Part 3 needs from the fleet

- **Tires:** Technician-confirmed sidewall cuts or cracks with the exact damage boxed. Collect different physical tires and clear comparison images with ribs, lettering, grime or shadows. Tire pressure and tread measurements belong in the technician record when available.
- **Body:** Close and overview views of dents and scratches on truck cabs and trailer panels, including clear panels with seams, reflections and dirt. Count physical damage events rather than angles.
- **Lights, mirrors and glass:** Record visible component damage and clear examples. Enable a class after verifying usable training examples and cases on independent trucks.
- **Final evaluation:** The 126 existing images can support development, but the archive manifest has no truck or inspection IDs. Use complete routine submissions from identified, unseen trucks for fleet evaluation. Keep deliberately collected shop examples in their own cohort for defect testing. Record what a technician found and whether the photo showed it.
