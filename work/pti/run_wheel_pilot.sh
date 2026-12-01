#!/bin/sh
set -eu
root="$PWD"
archive=training/data/public-wheels/vehicle-wheel-detection.zip
dataset=training/data/public-wheels/road-pilot-160
while [ ! -s "$archive" ]; do sleep 5; done
/opt/anaconda3/bin/python training/public_wheel_pilot.py "$archive" "$dataset" --limit 160
while [ ! -x training/.venv/bin/yolo ]; do sleep 5; done
export YOLO_CONFIG_DIR="$root/training/runs/.yolo-config"
export MPLCONFIGDIR="$root/training/runs/.mpl"
export YOLO_OFFLINE=true
export OMP_NUM_THREADS=4
training/.venv/bin/python -c 'import torch,torchvision,ultralytics; print(torch.__version__,torchvision.__version__,ultralytics.__version__,flush=True)'
training/.venv/bin/python training/train_public_yolo.py "$dataset/dataset.yaml" --name public-wheel-yolo-pilot --device cpu --epochs 8 --size 448 > work/pti/yolo-wheel-train.log 2>&1
