# Paired-view screening experiment

The candidate runs each photo in its original and horizontally mirrored orientations. It maps the detections back to the submitted photo. The tire check merges overlapping boxes and suppresses a broad box when two smaller, distinct wheel boxes cover most of it. It averages the original and mirrored embeddings used by the existing tire classifier. The body check requires a matching box in both views for long, narrow vertical scratch cues that may follow a panel seam.

## Results at existing alert thresholds

| Measure | Single view | Paired views |
| --- | ---: | ---: |
| Same alert decision after mirroring, submitted photos with model checks | 12/14 | 14/14 |
| Wheels matched on 17 reserved photos with draft boxes | 31/36 | 34/36 |
| Unmatched wheel boxes on those photos | 4 | 7 |
| Scratches matched on 116 labeled public photos | 33/63 | 37/63 |
| Unmatched scratch boxes | 22 | 31 |
| Dents matched on the same 116 photos | 10/74 | 11/74 |
| Unmatched dent boxes | 9 | 16 |
| Tire defects flagged on the 90-photo commercial condition panel | 42/47 | 41/47 |
| Good commercial photos flagged on that panel | 0/43 | 0/43 |
| Tire defects flagged on the earlier 47-photo panel | 19/23 | 19/23 |
| Good photos flagged on the earlier panel | 8/24 | 8/24 |

Box matching uses 0.50 intersection over union. The body comparison uses the application’s one-photo resize, a confidence threshold of 0.25, and a limit of 20 boxes. The tire condition comparison holds the classifier and its 0.50 threshold fixed and uses the source-labeled photos as provided, without wheel detection. The submitted-photo experiment measured consistency on lossless mirrors of the stored JPEGs and verified that paired-view coordinates mapped to the same regions.

- **B1-P10.** The single-view result changed from two tire alerts to zero after mirroring. Paired views returned one alert in both orientations. The large tire on the right still scored below the alert threshold.
- **B2-P07.** The candidate suppressed the unsupported scratch cue along a vertical panel seam. The cue near a rivet in B2-P10 persisted.

The shared workbench offers paired views as a separate experiment because it found more boxes and produced more unmatched cues, and the tire classifier missed one additional labeled commercial example. Fleet repair accuracy is still unknown. It requires independent technician findings and verified vehicle identities.

## Reproduce locally

Run the four comparisons from the project root with an unused output filename for each run.

```sh
training/.venv/bin/python training/evaluate_photo_orientation.py submissions --output training/runs/orientation-submissions-repeat.json
training/.venv/bin/python training/evaluate_photo_orientation.py wheels --output training/runs/orientation-wheels-repeat.json
training/.venv/bin/python training/evaluate_photo_orientation.py body --output training/runs/orientation-body-repeat.json
training/.venv/bin/python training/evaluate_photo_orientation.py tire-conditions --output training/runs/orientation-tire-conditions-repeat.json
truck-pti/.venv/bin/python truck-pti/demo.py --paired-views --check
```

Run `truck-pti/.venv/bin/python truck-pti/run.py --paired-views` and open [the experimental workspace](http://127.0.0.1:5058/). It stores its inspections under `instance/paired-views`.
