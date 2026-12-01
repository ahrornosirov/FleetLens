# Training plan for the November PTI photo batch

The first experiment will locate visible road wheels in PTI photos. Fleet reviewers will use the results to see which photos contain wheel evidence. Training a detector for a specific defect comes after a reviewer identifies enough independent examples. Wheels are the first milestone in the proposal’s broader review of tires, panels, lights and mirrors.

## What the team has

The ZIP contains 133 PNGs in one folder, two MP4s and two short PTI text notes. All 133 images decoded at 960 × 1280 or 1280 × 960. Seven repeated pixel-for-pixel, leaving 126 unique stills. The local review folder contains one original-resolution copy of each. The archive supplies no bounding boxes, confirmed defect labels, truck roster or reliable inspection grouping.

A first visual sort of the unique images found 57 primarily showing wheel areas, 60 showing exterior views of tractors or trailers, and 9 showing connections or undercarriage. These are suggested primary views to help the reviewer navigate. Wheels also appear in overview images. Some pictures contain timestamps and locations embedded in the pixels. Use anonymous identifiers and review overlays before sharing photos or using them as model inputs.

## First labeling session

1. Open the images listed in `data/pti_nov23/review.csv`. The filenames in the second column link each image to its source in the ZIP. Ask the fleet reviewer to identify the truck, trailer and original inspection where possible. Keep uncertain identities together or reserve them for annotation practice until reconciled.
2. Agree on a wheel label using 20 varied photos. Suggested starting examples include pti_004 (several wheels), pti_031 (night and glare), pti_057 (obstructed view) and pti_101 (wide trailer view). Independently label the same examples, compare boxes, and write down the consensus on partial and distant wheels.
3. In a local box annotation tool, draw one tight box around each individually identifiable road wheel's visible extent, including tire and rim. Include visible wheels in overview shots. For overlapping dual wheels, box each separately only when the reviewer can distinguish its extent. Mark ambiguous photos for adjudication. Use class ID 0 for `tires_wheels`. Save one YOLO text file per image. Use an empty label file only when a reviewed usable image contains zero target objects.
4. Record photo quality separately from defect findings. For a possible cut, dent, broken lens or other issue, ask the reviewer to identify the component, mark the damage region and assign the physical damage event an ID. A photo too dark or distant to assess stays uncertain for that task. Keep original submissions intact for the later set-level evaluation.
5. Inspect the two videos before using frames. Retain a frame only when it adds a distinct useful view. Keep all frames and related stills from the same vehicle or inspection together.

## First model run

Use the existing training runner and the supplied single-class file `classes.wheel-pilot.json`. Convert confirmed entries to `manifest.template.csv` format. Assign connected groups of trucks, trailers, inspections, physical parts and damage events to one split each. Populate the manifest's truck and part/event fields consistently. The preparer enforces grouping for identifiers supplied to it. Include a shared trailer ID in part_ids for trailer imagery. Visually check near duplicates because the exact-pixel check cannot detect every repeated angle.

Count independent vehicle groups before choosing the split. Aim for approximately 60/20/20 only if each split contains representative independent vehicles and positive wheel instances. If too few groups are identifiable, use the stills to perfect annotation and collect additional groups before reporting generalization performance.

From the project root on Windows, after the CUDA check and environment setup in training/README.md, run the following against the completed manifest.

```powershell
training\.venv\Scripts\python.exe training\prepare_dataset.py --manifest training/data/pti_nov23/wheel_manifest.csv --classes training/classes.wheel-pilot.json --output training/prepared-wheels-v1
training\.venv\Scripts\python.exe training\model.py train --data training/prepared-wheels-v1/dataset.yaml --name wheel-pilot-v1 --batch 4 --imgsz 640
```

Inspect the training overlays before interpreting scores. Use validation trucks to select thresholds, then measure wheel precision, recall, and missed-wheel counts on reserved trucks. Break down errors by close-up versus overview and day versus night. Inspect whether distant wheels remain recognizable at the training resolution. Record the number of vehicles and objects behind each result.

## Next collection round

To reach the earlier 300–500-still pilot target, add 174–374 distinct photos, prioritizing new vehicles, intact inspection sets, dedicated mirror and light views, and usable comparison views under varied lighting. For defect work, first count confirmed damaged parts by type. Get both context and close-ups plus comparable undamaged parts. Select a class only when independent positive examples are available for training, validation and final evaluation. Document how many repeat photographs depict the same physical issue.

When component and defect baselines are available, compare their predicted findings against the fleet reviewer's labels. The proposal's final experiment evaluates how often complete submissions with visible defects are referred for review at the same reviewer workload.
