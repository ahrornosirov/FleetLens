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


def available(*, tire_v2=False):
    paths = (
        model_python(),
        SCRIPT,
        TRAINING / 'data/public-wheels/yolo11n.pt',
        TRAINING / 'runs/pti-wheel-finetune-v1/weights/best.pt',
        TRAINING / 'runs' / ('tire-paired-v2' if tire_v2 else 'tire-condition-pilot') / 'classifier.npz',
    )
    return all(path.is_file() for path in paths)


def run_analysis(script, photo, *, paired=False, tire_v2=False, closeup=False, scratch_v2=False):
    command = [str(model_python()), str(script), str(photo)]
    if scratch_v2:
        command.append('--scratch-v2')
    if paired:
        command.append('--paired-views')
    if tire_v2:
        command.append('--tire-v2')
    if closeup:
        command.append('--tire-closeup')
    completed = subprocess.run(
        command,
        cwd=TRAINING, capture_output=True, text=True, timeout=60, check=True,
    )
    # The inference library can log its local setup before the final JSON line.
    return json.loads(completed.stdout.strip().splitlines()[-1])


def analyze(photo, *, paired=False, tire_v2=False, closeup=False):
    result = run_analysis(SCRIPT, photo, paired=paired, tire_v2=tire_v2, closeup=closeup)
    if tire_v2 and (result.get('model') != 'tire-paired-v2' or result.get('inference_method') != 'paired_views_v2'):
        raise ValueError('Unexpected tire model version.')
    if closeup and result.get('region_source') != 'reviewer_confirmed_closeup':
        raise ValueError('Unexpected close-up check.')
    if result.get('status') not in {'completed', 'insufficient'} or not isinstance(result.get('tires'), list):
        raise ValueError('Unexpected tire check output.')
    return result
