"""Bridge FleetLens to the optional local training environment."""
import json
import os
from pathlib import Path
import subprocess

TRAINING = Path(__file__).resolve().parents[2] / 'training'
SCRIPT = TRAINING / 'check_tire_photo.py'


def model_python():
    override = os.environ.get('PTI_MODEL_PYTHON')
    if override:
        return Path(override).expanduser().resolve()
    executable = 'Scripts/python.exe' if os.name == 'nt' else 'bin/python'
    return TRAINING / '.venv' / executable


def available():
    paths = (
        model_python(),
        SCRIPT,
        TRAINING / 'data/public-wheels/yolo11n.pt',
        TRAINING / 'runs/pti-wheel-finetune-v1/weights/best.pt',
        TRAINING / 'runs/tire-condition-pilot/classifier.npz',
    )
    return all(path.is_file() for path in paths)


def analyze(photo):
    completed = subprocess.run(
        [str(model_python()), str(SCRIPT), str(photo)],
        cwd=TRAINING, capture_output=True, text=True, timeout=60, check=True,
    )
    # The inference library can log its local setup before the final JSON line.
    result = json.loads(completed.stdout.strip().splitlines()[-1])
    if result.get('status') not in {'completed', 'insufficient'} or not isinstance(result.get('tires'), list):
        raise ValueError('Unexpected tire check output.')
    return result
