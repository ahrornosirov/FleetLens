"""Bridge the optional local body research checkpoint to FleetLens."""
from math import isfinite

from .tire_check import TRAINING, model_python, run_analysis

SCRIPT = TRAINING / 'check_body_photo.py'
WEIGHTS = TRAINING / 'runs/body-damage-12ep-v2/weights/best.pt'
LABELS = {'body_scratch': 'Scratch', 'body_dent': 'Dent'}
# Alert cutoff chosen on the 126 labeled November field photos: every lower-scoring box was a
# false alert, and both confirmed panel defects scored above it. Small sample; revisit with more labels.
ALERT_THRESHOLD = .40


def available():
    return all(path.is_file() for path in (model_python(), SCRIPT, WEIGHTS))


def analyze(photo, *, paired=False, scratch_v2=False):
    result = run_analysis(SCRIPT, photo, paired=paired, scratch_v2=scratch_v2)
    if scratch_v2 and result.get('inference_method') != 'scratch_multiscale_v1':
        raise ValueError('Unexpected scratch screening method.')
    if result.get('status') != 'completed' or not isinstance(result.get('detections'), list):
        raise ValueError('Unexpected body check output.')
    for detection in result['detections']:
        box = detection.get('box')
        score = detection.get('confidence')
        if (detection.get('kind') not in LABELS or not isinstance(box, list) or len(box) != 4
                or not all(isinstance(v, (float, int)) and isfinite(v) and 0 <= v <= 1 for v in box)
                or box[0] >= box[2] or box[1] >= box[3]
                or not isinstance(score, (float, int)) or not isfinite(score) or not 0 <= score <= 1):
            raise ValueError('Invalid body detection.')
    kept = [d for d in result['detections'] if d['confidence'] >= ALERT_THRESHOLD]
    result.update(alert_threshold=ALERT_THRESHOLD, below_alert_threshold=len(result['detections']) - len(kept),
                  detections=kept)
    return result
