"""Fine-tune the public wheel checkpoint and compare on the reserved PTI sequences."""
import argparse
import hashlib
import json
import os
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont
from train_public_yolo import match

BASE = Path(__file__).resolve().parent
FLEET = BASE / 'data/pti_nov23'
START = BASE / 'runs/public-wheel-yolo-pilot/weights/best.pt'
SIZE = 448


def image_path(record):
    return FLEET / 'images' / (record['id'] + '.png')


def evaluate(model, holdout, device):
    results = []
    for record in holdout:
        prediction = model.predict(str(image_path(record)), device=device, imgsz=SIZE,
                                   conf=.25, iou=.5, verbose=False)[0]
        predictions = sorted(zip(prediction.boxes.conf.cpu().tolist(),
                                 prediction.boxes.xyxyn.cpu().numpy()), key=lambda pair: -pair[0])
        matched, unmatched, missed = match(predictions, record['boxes'])
        results.append(dict(id=record['id'], group=record['group'], matched=matched,
                            unmatched=unmatched, missed=missed,
                            predictions=[dict(score=score, xyxyn=box.tolist()) for score,box in predictions]))
    return results


def metrics(rows):
    totals = {key: sum(row[key] for row in rows) for key in ('matched','unmatched','missed')}
    matched, unmatched, missed = totals.values()
    return dict(images=len(rows), **totals, precision=matched/max(1,matched+unmatched),
                recall=matched/max(1,matched+missed))


def comparison_sheet(records, before, after, path):
    tile_width, tile_height = 315, 220
    sheet = Image.new('RGB', (tile_width*3, 70+tile_height*len(records)), '#f6f8f8')
    draw = ImageDraw.Draw(sheet)
    title = ImageFont.load_default(size=18)
    body = ImageFont.load_default(size=13)
    for column, heading in enumerate(('Draft wheel labels','Public checkpoint','Fine-tuned on PTI')):
        draw.text((column*tile_width+12,12), heading, fill='#182e36', font=title)
    draw.text((12,42),'Same 17 reserved photos · confidence 0.25 · box overlap threshold 0.50 IoU',
              fill='#455c64',font=body)
    for index, (record, original, adapted) in enumerate(zip(records,before,after)):
        with Image.open(image_path(record)) as source:
            photo = source.convert('RGB')
        photo.thumbnail((tile_width-24,tile_height-38))
        for column, result in enumerate((None, original, adapted)):
            annotated = photo.copy()
            boxes = record['boxes'] if result is None else [p['xyxyn'] for p in result['predictions']]
            overlay = ImageDraw.Draw(annotated)
            for x1,y1,x2,y2 in boxes:
                overlay.rectangle((x1*photo.width,y1*photo.height,x2*photo.width,y2*photo.height),
                                  outline='#20e8e8' if result is None else '#ffc542',width=2)
            x, y = column*tile_width+12, 70+index*tile_height
            sheet.paste(annotated,(x,y))
            text = f"{record['id']} · {len(boxes)} draft boxes" if result is None else (
                f"{result['matched']} matched · {result['missed']} missed · {result['unmatched']} unmatched")
            draw.text((x,y+annotated.height+5),text,fill='#182e36',font=body)
    sheet.save(path,quality=89)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('dataset', type=Path)
    parser.add_argument('--name', default='pti-wheel-finetune-v1')
    parser.add_argument('--device', default='cpu')
    parser.add_argument('--evaluate-only', action='store_true', help='Score an existing run without training.')
    args = parser.parse_args()
    if Path(args.name).name != args.name or args.name in ('', '.', '..'):
        parser.error('Use a simple experiment name.')
    run = BASE/'runs'/args.name
    if run.exists() and not args.evaluate_only:
        parser.error('Choose a new experiment name.')
    data = args.dataset.resolve()
    records = json.loads((data/'annotations.json').read_text())
    holdout = [record for record in records if record['split']=='holdout']
    if not holdout:
        raise ValueError('The comparison requires reserved images.')
    hashes = {}
    group_splits = {}
    for record in records:
        with Image.open(image_path(record)) as im:
            digest = hashlib.sha256(im.convert('RGB').tobytes()).hexdigest()
        split = record['split']
        if hashes.setdefault(digest, split) != split or group_splits.setdefault(record['group'], split) != split:
            raise ValueError(f"Image or sequence overlaps splits: {record['id']}")
    os.environ.setdefault('YOLO_CONFIG_DIR', str(BASE/'runs/.yolo-config'))
    os.environ.setdefault('MPLCONFIGDIR', str(BASE/'runs/.mpl'))
    os.environ.setdefault('YOLO_OFFLINE', 'true')
    import torch
    from ultralytics import YOLO, settings
    torch.set_num_threads(4)
    settings.update({key:False for key in ('sync','wandb','comet','mlflow','clearml','hub','platform')
                     if isinstance(settings.get(key),bool)})
    checkpoint = run / 'weights/best.pt'
    if args.evaluate_only:
        if not checkpoint.is_file():
            parser.error(f'Checkpoint does not exist: {checkpoint}')
    else:
        model = YOLO(str(START))
        model.train(data=str(data/'dataset.yaml'), epochs=20, imgsz=SIZE, batch=4,
                    device=args.device, workers=0, seed=42, amp=False, cache=False, plots=False,
                    project=str(run.parent), name=run.name, optimizer='AdamW', lr0=.001, nbs=16,
                    warmup_epochs=1, freeze=5, mosaic=0, mixup=0, scale=.25, translate=.06,
                    verbose=False)
    original = evaluate(YOLO(str(START)), holdout, args.device)
    fine_tuned = evaluate(YOLO(str(checkpoint)), holdout, args.device)
    summary = {}
    for key, cases in (('public',original),('fine_tuned',fine_tuned)):
        summary[key] = {'overall':metrics(cases)}
        for group in sorted({row['group'] for row in cases}):
            summary[key][group] = metrics([row for row in cases if row['group']==group])
    result = dict(image_size=SIZE, confidence=.25, matching_iou=.5, nms_iou=.5,
                  reference='draft wheel boxes; sequence assignments inferred visually',
                  models=summary, scores=dict(public=original,fine_tuned=fine_tuned))
    (run/'comparison.json').write_text(json.dumps(result,indent=2))
    comparison_sheet(holdout,original,fine_tuned,run/'comparison.jpg')
    print(json.dumps(summary,indent=2),flush=True)


if __name__ == '__main__':
    main()
