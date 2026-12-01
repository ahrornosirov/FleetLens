"""Prepare a fixed wheel-localization experiment from draft PTI boxes.

Box corners in BOXES are in the coordinate system of a 300x300 full-frame
review preview. Vehicle identity is inferred from image sequences.
"""
import argparse
from collections import Counter
import json
from pathlib import Path
import shutil

from PIL import Image, ImageDraw

# Adjacent views of the same apparent vehicle stay together.
SEQUENCES = {
    'white_tractor': ('train', [1, 3, 4, 5, 6, 7, 8, 9, 11, 12, 13]),
    'red_tractor_roadside': ('train', [18, 21, 22, 26, 33, 38]),
    'indoor_duals': ('train', [39, 40, 41, 42, 43, 44]),
    'yard_trailer': ('train', [45, 47, 49, 50, 55, 56]),
    'night_white_tractor': ('val', [62, 63, 64, 65]),
    'tilted_trailer_wheels': ('val', [73, 74]),
    'night_flashlight_trailer': ('holdout', [79, 83, 84, 91, 95, 99]),
    'daylight_gravel_trailer': ('holdout', [103, 104, 105, 106, 107, 108, 109, 111, 112, 113, 114]),
}

BOXES = {
    6: [(51, 68, 278, 230)],
    7: [(0, 49, 244, 300), (139, 0, 216, 63), (173, 0, 300, 95)],
    9: [(28, 30, 107, 143), (85, 43, 153, 117), (45, 104, 215, 300), (170, 111, 280, 181)],
    12: [(164, 207, 222, 288)],
    13: [(51, 57, 135, 158), (101, 69, 168, 146), (64, 123, 207, 287), (154, 130, 265, 272)],
    39: [(26, 78, 115, 228), (76, 52, 158, 271), (115, 8, 271, 286)],
    40: [(23, 26, 154, 247), (148, 28, 276, 240)],
    41: [(7, 34, 156, 265), (150, 36, 291, 278)],
    42: [(47, 37, 184, 199), (104, 28, 300, 266)],
    43: [(0, 10, 155, 245), (86, 0, 244, 219)],
    44: [(17, 49, 142, 238), (62, 22, 300, 279)],
    45: [(0, 87, 183, 300), (76, 92, 234, 280)],
    47: [(0, 89, 191, 300), (77, 86, 227, 285)],
    49: [(118, 63, 300, 263), (78, 77, 181, 237), (0, 210, 146, 300)],
    50: [(119, 106, 230, 240), (84, 107, 169, 223), (230, 89, 260, 179)],
    55: [(165, 53, 283, 240), (90, 69, 220, 218)],
    56: [(63, 76, 155, 245), (94, 67, 242, 231)],
    62: [(80, 185, 124, 226), (179, 172, 197, 195), (193, 172, 205, 192)],
    63: [(79, 165, 127, 213), (133, 157, 158, 183), (154, 155, 178, 178)],
    64: [],
    65: [(187, 168, 214, 208), (113, 144, 129, 180), (96, 145, 116, 174), (51, 144, 65, 173), (40, 144, 54, 170)],
    73: [(97, 24, 228, 130), (106, 109, 300, 277)],
    79: [(80, 87, 208, 231), (192, 78, 258, 176)],
    83: [(92, 79, 218, 247), (27, 70, 108, 185)],
    84: [(39, 35, 222, 277), (214, 38, 272, 162)],
    91: [(103, 75, 235, 245), (39, 53, 132, 155)],
    95: [(98, 100, 190, 218), (176, 92, 218, 171)],
    99: [(88, 85, 218, 270), (47, 76, 95, 185)],
    103: [(87, 33, 272, 262), (21, 51, 147, 241), (253, 16, 300, 142)],
    104: [(86, 22, 300, 286), (3, 37, 148, 246)],
    105: [(49, 48, 269, 279), (189, 57, 300, 245), (0, 23, 58, 153)],
    106: [(0, 8, 230, 272), (161, 25, 300, 243)],
    107: [(0, 35, 300, 242)],
    108: [(0, 43, 300, 245)],
    111: [(0, 43, 147, 219), (146, 82, 292, 245)],
    112: [(47, 41, 292, 285), (0, 40, 150, 249), (270, 24, 300, 144)],
    113: [(83, 38, 297, 268), (9, 49, 153, 236)],
    114: [(75, 63, 283, 275), (180, 59, 300, 242), (23, 35, 97, 165)],
}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('destination', type=Path)
    args = parser.parse_args()
    dest = args.destination.resolve()
    fleet = Path(__file__).resolve().parent / 'data/pti_nov23'
    dest.mkdir(parents=True, exist_ok=False)
    prior = {
        int(row['id'].split('_')[-1]): row['boxes']
        for row in json.loads((fleet / 'wheel_review_01/annotations.json').read_text())
    }
    records = []
    seen = set()
    for group, (split, ids) in SEQUENCES.items():
        for photo in ids:
            if photo in seen:
                raise ValueError(f'Reused image {photo}')
            seen.add(photo)
            boxes = [[min(300, value) / 300 for value in box] for box in BOXES[photo]] if photo in BOXES else prior[photo]
            for x1, y1, x2, y2 in boxes:
                if not (0 <= x1 < x2 <= 1 and 0 <= y1 < y2 <= 1):
                    raise ValueError(f'Invalid box in image {photo}')
            name = f'pti_{photo:03}'
            records.append(dict(id=name, group=group, split=split, boxes=boxes, status='draft'))
            if split == 'holdout':
                continue
            images = dest / 'images' / split
            labels = dest / 'labels' / split
            images.mkdir(parents=True, exist_ok=True)
            labels.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(fleet / 'images' / (name + '.png'), images / (name + '.png'))
            lines = [f'0 {(x1+x2)/2:.8f} {(y1+y2)/2:.8f} {x2-x1:.8f} {y2-y1:.8f}\n'
                     for x1, y1, x2, y2 in boxes]
            (labels / (name + '.txt')).write_text(''.join(lines))
    (dest / 'annotations.json').write_text(json.dumps(records, indent=2))
    (dest / 'dataset.yaml').write_text(
        f'path: {json.dumps(dest.as_posix())}\ntrain: images/train\nval: images/val\nnames: [wheel]\n'
    )
    sheet = Image.new('RGB', (1000, 200 * ((len(records)+5)//6)), 'white')
    for index, row in enumerate(records):
        with Image.open(fleet / 'images' / (row['id'] + '.png')) as source:
            thumb = source.convert('RGB')
        thumb.thumbnail((160, 175))
        draw = ImageDraw.Draw(thumb)
        for x1, y1, x2, y2 in row['boxes']:
            draw.rectangle((x1*thumb.width, y1*thumb.height, x2*thumb.width, y2*thumb.height), outline='lime', width=2)
        x, y = index%6*166, index//6*200
        sheet.paste(thumb, (x,y))
        ImageDraw.Draw(sheet).text((x+2, y+177), f"{row['id']}   {row['split']}", fill='black')
    sheet.save(dest / 'annotation_preview.jpg', quality=90)
    print(Counter(row['split'] for row in records))
    print({split:sum(len(row['boxes']) for row in records if row['split']==split)
           for split in ('train','val','holdout')})


if __name__ == '__main__':
    main()
