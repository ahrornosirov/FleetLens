"""Prepare a reproducible scratch and dent benchmark from Damaged Cars v2."""
import argparse
from collections import Counter
import csv
from dataclasses import dataclass
import hashlib
from io import BytesIO
import json
import math
from pathlib import Path
from tempfile import TemporaryDirectory
from zipfile import ZipFile

from PIL import Image

from prepare_dataset import read_boxes

CLASSES = ('body_scratch', 'body_dent')
SOURCE_SHA256 = '77b6cf3dabc267c2568f7ea6bd2178eee3ae1951bc215c0c36d63e38da368c23'
ROOT = Path(__file__).resolve().parent
DEFAULT_ARCHIVE = ROOT / 'data/logistics-damage-v2/damages.zip'
DEFAULT_OUTPUT = ROOT / 'data/logistics-damage-v2/body-v1'
HOLDOUT_BATCH = '993325'
NEAR_DUPLICATE_DISTANCE = 4
MAX_EDGE_OVERRUN = 0.003


@dataclass
class Example:
    image: str
    batch: str
    digest: str
    fingerprint: int
    labels: tuple
    clipped_boxes: int


def normalized_labels(content):
    labels, clipped = [], 0
    for line in content.decode('utf-8').splitlines():
        if not line.strip():
            continue
        class_id, x, y, width, height = line.split()
        class_id = int(class_id)
        x, y, width, height = map(float, (x, y, width, height))
        if class_id not in (0, 1, 2) or not all(map(math.isfinite, (x, y, width, height))):
            raise ValueError('Invalid source annotations.')
        left, right = x - width / 2, x + width / 2
        top, bottom = y - height / 2, y + height / 2
        if width <= 0 or height <= 0 or max(-left, -top, right - 1, bottom - 1) > MAX_EDGE_OVERRUN:
            raise ValueError('Source annotation exceeds allowed image bounds.')
        clipped += int(min(left, top) < 0 or max(right, bottom) > 1)
        left, top, right, bottom = max(0, left), max(0, top), min(1, right), min(1, bottom)
        if left >= right or top >= bottom:
            raise ValueError('No box area remains after clipping.')
        labels.append((class_id, (left + right) / 2, (top + bottom) / 2, right - left, bottom - top))
    return tuple(sorted(set(labels))), clipped


def read_examples(archive):
    names = archive.namelist()
    images = [name for name in names if name.startswith('damages/damages/images/')
              and Path(name).suffix.lower() in ('.jpg', '.jpeg')]
    labels = [name for name in names if name.startswith('damages/damages/labels/') and name.endswith('.txt')]
    image_stems = {Path(name).stem for name in images}
    label_paths = {Path(name).stem: name for name in labels}
    if len(image_stems) != len(images) or len(label_paths) != len(labels) or image_stems != label_paths.keys():
        raise ValueError('Source images and labels do not pair uniquely.')
    records, exclusions = [], {}
    for name in sorted(images):
        stem = Path(name).stem
        boxes, clipped = normalized_labels(archive.read(label_paths[stem]))
        if not boxes or any(label[0] == 2 for label in boxes):
            exclusions[name] = 'empty or includes the generic broken class'
            continue
        with Image.open(BytesIO(archive.read(name))) as source:
            if source.getexif().get(274, 1) != 1:
                exclusions[name] = 'unverified box orientation'
                continue
            pixels = source.convert('RGB')
        digest = hashlib.sha256(str(pixels.size).encode() + pixels.tobytes()).hexdigest()
        thumbnail = pixels.convert('L').resize((9, 8), Image.Resampling.LANCZOS).tobytes()
        fingerprint = 0
        for row in range(8):
            for col in range(8):
                offset = row * 9 + col
                fingerprint = (fingerprint << 1) | (thumbnail[offset] > thumbnail[offset+1])
        records.append(Example(name, stem.split('_', 1)[0], digest, fingerprint, boxes, clipped))
    return records, exclusions


def assign_splits(records, exclusions):
    exact = {}
    for record in records:
        exact.setdefault(record.digest, []).append(record)
    unique = []
    for matches in exact.values():
        if any(item.labels != matches[0].labels for item in matches):
            exclusions.update({item.image: 'conflicting labels for identical image' for item in matches})
            continue
        keep = next((item for item in matches if item.batch == HOLDOUT_BATCH), matches[0])
        unique.append(keep)
        exclusions.update({item.image: 'identical pixels' for item in matches if item is not keep})

    roots = list(range(len(unique)))

    def root(index):
        while roots[index] != index:
            roots[index] = roots[roots[index]]
            index = roots[index]
        return index

    for j, current in enumerate(unique):
        for i in range(j):
            if (current.fingerprint ^ unique[i].fingerprint).bit_count() <= NEAR_DUPLICATE_DISTANCE:
                roots[root(j)] = root(i)

    groups = {}
    for index, item in enumerate(unique):
        groups.setdefault(root(index), []).append(item)
    splits = {name: [] for name in ('train', 'val', 'test')}
    for items in groups.values():
        if any(item.batch == HOLDOUT_BATCH for item in items):
            for item in items:
                if item.batch == HOLDOUT_BATCH:
                    splits['test'].append(item)
                else:
                    exclusions[item.image] = 'similar image in reserved filename batch'
        else:
            group_key = min(item.digest for item in items)
            split = 'val' if int(group_key[:8], 16) % 5 == 0 else 'train'
            splits[split].extend(items)
    return splits


def prepare(archive_path, output):
    output = output.resolve()
    if output.exists():
        raise FileExistsError(f'{output} already exists. Use a new versioned output directory.')
    with archive_path.open('rb') as source:
        if hashlib.file_digest(source, 'sha256').hexdigest() != SOURCE_SHA256:
            raise ValueError('Expected the verified Harvard Dataverse v2 archive.')
    output.parent.mkdir(parents=True, exist_ok=True)
    with ZipFile(archive_path) as archive, TemporaryDirectory(dir=output.parent) as temporary:
        dataset = Path(temporary) / 'dataset'
        records, exclusions = read_examples(archive)
        splits = assign_splits(records, exclusions)
        counts = {}
        rows = []
        for split, examples in splits.items():
            images_dir = dataset / 'images' / split
            labels_dir = dataset / 'labels' / split
            images_dir.mkdir(parents=True)
            labels_dir.mkdir(parents=True)
            instances = Counter()
            for item in sorted(examples, key=lambda example: example.image):
                image = images_dir / Path(item.image).name
                label = labels_dir / (image.stem + '.txt')
                image.write_bytes(archive.read(item.image))
                label.write_text(''.join(
                    f'{cls} ' + ' '.join(f'{x:.9f}' for x in coordinates) + '\n'
                    for cls, *coordinates in item.labels
                ), encoding='utf-8')
                instances.update(CLASSES[cls] for cls in read_boxes(label, len(CLASSES)))
                rows.append(dict(source=item.image, split=split, batch=item.batch, pixel_sha256=item.digest,
                                 clipped_boxes=item.clipped_boxes, exclusion=''))
            if not all(instances.get(cls) for cls in CLASSES):
                raise ValueError(f'{split} needs instances of both classes.')
            counts[split] = dict(images=len(examples), boxes=dict(instances),
                                 clipped_boxes=sum(item.clipped_boxes for item in examples))
        rows.extend(dict(source=name, exclusion=reason) for name, reason in sorted(exclusions.items()))
        with (dataset / 'manifest.csv').open('w', newline='', encoding='utf-8') as stream:
            writer = csv.DictWriter(stream, fieldnames=['source', 'split', 'batch', 'pixel_sha256', 'clipped_boxes', 'exclusion'])
            writer.writeheader()
            writer.writerows(rows)
        (dataset / 'dataset.yaml').write_text('\n'.join([
            f'path: {json.dumps(output.as_posix())}', 'train: images/train',
            'val: images/val', 'test: images/test', f'names: {json.dumps(CLASSES)}', '',
        ]), encoding='utf-8')
        report = dict(source='https://doi.org/10.7910/DVN/MV5EME', archive_sha256=SOURCE_SHA256,
                      source_image_count=len(rows), reserved_filename_batch=HOLDOUT_BATCH,
                      near_duplicate_dhash_distance=NEAR_DUPLICATE_DISTANCE, splits=counts,
                      exclusions=dict(Counter(exclusions.values())))
        (dataset / 'audit.json').write_text(json.dumps(report, indent=2) + '\n', encoding='utf-8')
        dataset.rename(output)
    return report


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--archive', type=Path, default=DEFAULT_ARCHIVE)
    parser.add_argument('--output', type=Path, default=DEFAULT_OUTPUT)
    args = parser.parse_args()
    print(json.dumps(prepare(args.archive, args.output), indent=2))
