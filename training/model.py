"""Train or evaluate a compact detector. Defaults target the Windows 8 GB GPU."""
import argparse
import json
from pathlib import Path
import sys


def make_plan(args):
    if args.action != 'train' and (not args.weights or not Path(args.weights).is_file()):
        raise ValueError('Evaluation/prediction requires your existing trained weights via --weights.')
    weights = args.weights or 'yolo11n.pt'
    if args.action == 'predict':
        if not args.source:
            raise ValueError('Prediction requires --source (photo or folder).')
        options = dict(source=args.source, imgsz=args.imgsz, device=args.device, conf=args.conf,
                       save=True, save_txt=True, project=args.project, name=args.name, exist_ok=False)
        return weights, 'predict', options
    if not args.data:
        raise ValueError('Training/evaluation requires --data pointing to a prepared dataset.yaml.')
    options = dict(data=str(Path(args.data).resolve()), imgsz=args.imgsz, batch=args.batch,
                   device=args.device, workers=0, project=args.project, name=args.name, exist_ok=False)
    if args.action == 'train':
        options.update(epochs=args.epochs, patience=15, seed=args.seed, deterministic=True,
                       cache=False, amp=True, plots=True, close_mosaic=10)
        return weights, 'train', options
    options.update(split=args.action, plots=True, conf=0.001)
    return weights, 'val', options


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('action', choices=['train', 'val', 'test', 'predict'])
    p.add_argument('--data')
    p.add_argument('--weights')
    p.add_argument('--source')
    p.add_argument('--device', default='0', help='0 for NVIDIA; cpu or mps only for explicit local experiments.')
    p.add_argument('--batch', type=int, default=4)
    p.add_argument('--imgsz', type=int, default=640)
    p.add_argument('--epochs', type=int, default=50)
    p.add_argument('--seed', type=int, default=42)
    p.add_argument('--conf', type=float, default=0.25, help='Prediction display threshold; calibrate on validation data.')
    p.add_argument('--project', default='training/runs')
    p.add_argument('--name', required=True, help='Unique experiment name; keep each run for comparison.')
    p.add_argument('--plan', action='store_true', help='Show arguments without importing ML dependencies or training.')
    args = p.parse_args()
    try:
        weights, method, options = make_plan(args)
        if args.batch < 1 or args.imgsz < 32 or args.epochs < 1 or not 0 <= args.conf <= 1:
            raise ValueError('Invalid batch, image size, epoch count or confidence.')
        print(json.dumps({'weights': weights, 'method': method, 'arguments': options}, indent=2))
        if args.plan:
            print('PLAN ONLY. No dataset loaded, weights downloaded, or training performed.')
            return
        if Path(args.project, args.name).exists():
            raise ValueError('Experiment directory exists. Choose a new --name.')
        if args.action != 'predict':
            data = Path(args.data)
            if not data.is_file() or not (data.parent / 'audit.json').is_file():
                raise ValueError('Prepare the labeled data first with prepare_dataset.py; dataset.yaml and audit.json are required.')
        import torch
        if args.device.isdigit():
            if not torch.cuda.is_available():
                raise ValueError('CUDA unavailable. Run check_gpu.py on the Windows GPU computer first.')
            x = torch.randn(32, 32, device='cuda:' + args.device, requires_grad=True)
            (x @ x.T).sum().backward()
            torch.cuda.synchronize()
        from ultralytics import YOLO
        model = YOLO(weights)
        result = getattr(model, method)(**options)
        if method == 'val':
            print(json.dumps(result.results_dict, indent=2))
        print('Record this environment: python -m pip freeze > environment-lock.txt')
    except (ValueError, ImportError, OSError) as exc:
        sys.exit(str(exc))


if __name__ == '__main__':  # Required for safe Windows process startup.
    main()
