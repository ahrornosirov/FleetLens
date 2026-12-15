"""Train and evaluate the public scratch and dent benchmark."""
import argparse
import hashlib
import json
import os
from pathlib import Path

ROOT = Path(__file__).resolve().parent
DATASET = ROOT / 'data/logistics-damage-v2/body-v1'
START = ROOT / 'data/public-wheels/yolo11n.pt'


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--name', default='body-damage-pilot-v1')
    parser.add_argument('--epochs', type=int, default=6)
    parser.add_argument('--size', type=int, default=512)
    parser.add_argument('--batch', type=int, default=12)
    parser.add_argument('--device', default='cpu')
    parser.add_argument('--eval-only', action='store_true')
    args = parser.parse_args()
    if Path(args.name).name != args.name or args.name in ('', '.', '..'):
        parser.error('Use a simple run name.')
    if min(args.epochs, args.batch, args.size) < 1:
        parser.error('Epochs, image size and batch size must be positive.')

    run = ROOT / 'runs' / args.name
    checkpoint = run / 'weights/best.pt'
    if args.eval_only and not checkpoint.is_file():
        parser.error(f'No checkpoint found at {checkpoint}')
    if not args.eval_only and run.exists():
        parser.error('Use a new run name to preserve existing results.')
    os.environ.setdefault('YOLO_CONFIG_DIR', str(ROOT / 'runs/.yolo-config'))
    os.environ.setdefault('MPLCONFIGDIR', str(ROOT / 'runs/.mpl'))
    os.environ.setdefault('YOLO_OFFLINE', 'true')
    os.environ.setdefault('PYTORCH_ENABLE_MPS_FALLBACK', '1')
    import torch
    from ultralytics import YOLO, settings

    torch.set_num_threads(6)
    settings.update({key:False for key in ('sync','wandb','comet','mlflow','clearml','hub','platform')
                     if isinstance(settings.get(key), bool)})
    data = str(DATASET / 'dataset.yaml')
    if not args.eval_only:
        if not START.is_file():
            parser.error(f'Missing local initial checkpoint at {START}')
        YOLO(str(START)).train(data=data, epochs=args.epochs, imgsz=args.size, batch=args.batch,
                               device=args.device, workers=0, seed=42, amp=False, cache=False,
                               project=str(run.parent), name=run.name, optimizer='AdamW', lr0=.001,
                               warmup_epochs=1, freeze=5, mosaic=0, mixup=0, scale=.25,
                               translate=.06, plots=False, verbose=False)
    model = YOLO(str(checkpoint))
    test = model.val(data=data, split='test', imgsz=args.size, batch=args.batch, device=args.device,
                     workers=0, plots=True, project=str(run), name='public-test', verbose=False)
    classes = {}
    for index, class_id in enumerate(test.box.ap_class_index):
        precision, recall, ap50, ap = map(float, test.box.class_result(index))
        classes[test.names[int(class_id)]] = dict(precision=precision, recall=recall, ap50=ap50, ap50_95=ap)
    audit = json.loads((DATASET/'audit.json').read_text())
    result = dict(scope='Reserved public filename batch', counts=audit['splits']['test'],
                  device=args.device, image_size=args.size,
                  checkpoint_sha256=hashlib.sha256(checkpoint.read_bytes()).hexdigest(),
                  dataset_manifest_sha256=hashlib.sha256((DATASET/'manifest.csv').read_bytes()).hexdigest(),
                  map50=float(test.box.map50), map50_95=float(test.box.map), classes=classes)
    (run/'public-test.json').write_text(json.dumps(result, indent=2) + '\n', encoding='utf-8')
    print(json.dumps(result, indent=2), flush=True)


if __name__ == '__main__':
    main()
