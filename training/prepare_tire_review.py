"""Build a reviewer queue from draft boxes and local wheel-model predictions."""
import argparse
import csv
import json
import math
import os
from pathlib import Path

from PIL import Image, ImageDraw, ImageOps

BASE = Path(__file__).resolve().parent
FLEET = BASE / 'data/pti_nov23'


def build(output):
    output.mkdir(parents=True, exist_ok=False)
    (output / 'crops').mkdir()
    os.environ.setdefault('YOLO_CONFIG_DIR', str(BASE/'runs/.yolo-config'))
    os.environ.setdefault('MPLCONFIGDIR', str(BASE/'runs/.mpl'))
    os.environ.setdefault('YOLO_OFFLINE', 'true')
    from ultralytics import YOLO

    draft = json.loads((FLEET/'wheel_round2/annotations.json').read_text())
    draft_by_photo = {row['id']: row['boxes'] for row in draft}
    model = YOLO(str(BASE/'runs/pti-wheel-finetune-v1/weights/best.pt'))
    rows, thumbs, omitted = [], [], []
    for path in sorted((FLEET/'images').glob('*.png')):
        if path.stem in draft_by_photo:
            boxes = draft_by_photo[path.stem]
            origin = 'draft_wheel_box'
        else:
            result = model.predict(str(path), imgsz=448, conf=.25, iou=.5,
                                   device='cpu', verbose=False)[0]
            boxes = result.boxes.xyxyn.tolist()
            origin = 'wheel_model_candidate'
        with Image.open(path) as source:
            photo = ImageOps.exif_transpose(source).convert('RGB')
        width, height = photo.size
        n_before = len(rows)
        for index, (left, top, right, bottom) in enumerate(boxes, 1):
            box_width = (right-left)*width
            box_height = (bottom-top)*height
            if min(box_width, box_height)<160 or (right-left)*(bottom-top)<.06:
                continue
            # Keep the tire edges with 8% context. Crops are screening candidates.
            x = max(0, math.floor(left*width - .08*box_width))
            y = max(0, math.floor(top*height - .08*box_height))
            x2 = min(width, math.ceil(right*width + .08*box_width))
            y2 = min(height, math.ceil(bottom*height + .08*box_height))
            crop = photo.crop((x,y,x2,y2))
            name = f'{path.stem}_wheel{index:02}'
            crop_path = Path('crops')/(name+'.jpg')
            crop.save(output/crop_path, quality=94)
            rows.append(dict(crop=crop_path.as_posix(), source_photo=path.name,
                             box_source=origin, crop_x1=x, crop_y1=y, crop_x2=x2, crop_y2=y2,
                             truck_id='', trailer_id='', physical_tire_id='', visible_region='',
                             label='pending', defect_type='', reviewer_notes=''))
            crop.thumbnail((155,135))
            thumbs.append((name,crop))
        if n_before == len(rows):
            omitted.append(dict(photo=path.name,reason='No candidate above minimum crop size'))
    for name, data in (('review.csv',rows),('no_close_crop.csv',omitted)):
        with (output/name).open('w', newline='', encoding='utf-8') as handle:
            writer = csv.DictWriter(handle, fieldnames=list(data[0]))
            writer.writeheader()
            writer.writerows(data)
    for start in range(0,len(thumbs),30):
        gallery = Image.new('RGB',(1000,800),'#f0f4f4')
        draw = ImageDraw.Draw(gallery)
        for i,(name,crop) in enumerate(thumbs[start:start+30]):
            x,y=i%6*166,i//6*160
            gallery.paste(crop,(x+3,y+3))
            draw.text((x+3,y+141),name,fill='#17343a')
        gallery.save(output/f'gallery_{start//30+1}.jpg',quality=86)
    print(f'{len(rows)} candidate crops from {len(set(row["source_photo"] for row in rows))} photos. '
          f'{len(omitted)} photos need full-image review.')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('output', type=Path)
    build(parser.parse_args().output.resolve())
