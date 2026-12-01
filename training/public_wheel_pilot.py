"""Prepare a bounded, CRC-checked sample from the DataCluster Labs Kaggle ZIP.

Run from the workspace with python training/public_wheel_pilot.py ARCHIVE DEST.
Reads consecutive complete JPEG/XML pairs, including completed members of a
partially downloaded ZIP. Never extracts a file using an archive-provided path.
"""
import argparse
from collections import Counter
import hashlib
import io
import json
from pathlib import Path, PurePosixPath
import struct
import zipfile
import random
from xml.etree import ElementTree as ET
import zlib

from PIL import Image, ImageOps


def members(path):
    if zipfile.is_zipfile(path):
        with zipfile.ZipFile(path) as archive:
            names = set(archive.namelist())
            jpgs = sorted(n for n in names if n.lower().endswith('.jpg') and str(PurePosixPath(n).with_suffix('.xml')) in names)
            random.Random(42).shuffle(jpgs)
            for jpg in jpgs:
                xml = str(PurePosixPath(jpg).with_suffix('.xml'))
                for member in (jpg, xml):
                    if archive.getinfo(member).file_size > 64_000_000:
                        raise ValueError('Oversize member')
                    yield Path(member), archive.read(member)
        return

    with path.open('rb') as stream:
        while True:
            header = stream.read(30)
            if len(header) < 30 or header[:4] != b'PK\x03\x04':
                return
            _, _, flags, method, _, _, crc, compressed, size, namelen, extralen = struct.unpack('<4s5H3I2H', header)
            name = stream.read(namelen).decode()
            extra = stream.read(extralen)
            if size == 0xffffffff and compressed == 0xffffffff:
                if extra[:4] != b'\x01\x00\x10\x00' or len(extra) < 20:
                    return
                size, compressed = struct.unpack_from('<QQ', extra, 4)
            if flags & 9 or method != 8 or max(size, compressed) > 64_000_000:
                raise ValueError(f'Unsupported archive member: {name}')
            payload = stream.read(compressed)
            if len(payload) < compressed:
                return
            decoded = zlib.decompress(payload, -15)
            if len(decoded) != size or zlib.crc32(decoded) != crc:
                raise ValueError(f'Corrupt member: {name}')
            yield Path(name), decoded


def annotation(xml, image):
    doc = ET.fromstring(xml)
    dims = tuple(int(doc.findtext('size/' + key)) for key in ('width','height'))
    upright = ImageOps.exif_transpose(image)
    if upright.size == dims:
        image = upright
    elif image.size != dims:
        raise ValueError(f'Incompatible annotation dimensions {dims} and {image.size}')
    w, h = dims
    boxes = []
    for obj in doc.findall('object'):
        if obj.findtext('name', '').strip().lower() != 'wheel':
            continue
        x,y,r,b = [float(obj.findtext('bndbox/'+key)) for key in ('xmin','ymin','xmax','ymax')]
        x,r = max(0,x), min(w,r)
        y,b = max(0,y), min(h,b)
        if r > x and b > y:
            boxes.append([x/w,y/h,r/w,b/h])
    return image.convert('RGB'), boxes


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('archive', type=Path)
    parser.add_argument('dest', type=Path)
    parser.add_argument('--limit', type=int, default=100)
    args = parser.parse_args()
    records = []
    jpeg = None
    skipped = Counter()
    root = args.dest.resolve()
    if root.exists():
        raise SystemExit('Choose a fresh destination.')
    for name, data in members(args.archive):
        if name.suffix.lower() == '.jpg':
            jpeg = (name.stem,data)
        elif name.suffix.lower() == '.xml' and jpeg and name.stem == jpeg[0]:
            with Image.open(io.BytesIO(jpeg[1])) as raw:
                try:
                    image, boxes = annotation(data,raw)
                except ValueError:
                    skipped['dimensions'] += 1
                    continue
            if not boxes:
                skipped['no wheel boxes'] += 1
                continue
            stem = hashlib.sha256(jpeg[1]).hexdigest()
            if any(r['stem']==stem for r in records):
                skipped['duplicate'] += 1
                continue
            group = name.stem.split('_')[5]
            image.thumbnail((960,960))
            path=root/'pool'/(stem+'.jpg')
            path.parent.mkdir(parents=True,exist_ok=True)
            image.save(path,quality=93,exif=b'')
            records.append(dict(stem=stem,source=name.name,group=group,boxes=boxes))
            if len(records) >= args.limit:
                break
    groups=sorted({r['group'] for r in records},key=lambda g: hashlib.sha256(g.encode()).digest())
    if len(groups)<2:
        raise ValueError('Need multiple source groups for independent public validation.')
    # Split by the contributor token embedded in filenames, not by adjacent frames.
    val=set(groups[:max(1,round(0.2*len(groups)))])
    for row in records:
        split='val' if row['group'] in val else 'train'
        row['split']=split
        for sub in ('images','labels'):
            (root/sub/split).mkdir(parents=True,exist_ok=True)
        (root/'pool'/(row['stem']+'.jpg')).replace(root/'images'/split/(row['stem']+'.jpg'))
        lines=[f'0 {(x+r)/2:.7f} {(y+b)/2:.7f} {r-x:.7f} {b-y:.7f}' for x,y,r,b in row['boxes']]
        (root/'labels'/split/(row['stem']+'.txt')).write_text('\n'.join(lines)+'\n')
    (root/'dataset.yaml').write_text(f'path: {json.dumps(root.as_posix())}\ntrain: images/train\nval: images/val\nnames: [wheel]\n')
    provenance={'source':'https://www.kaggle.com/datasets/dataclusterlabs/vehicle-wheel-detection','creator':'DataCluster Labs','selection':'Unique wheel-positive JPEG/XML pairs, seed-42 shuffled order for a complete ZIP or sequential order for a partial ZIP. Resized to maximum 960 pixels.','skipped':dict(skipped),'records':records}
    (root/'source.json').write_text(json.dumps(provenance,indent=2))
    print([(s,sum(r['split']==s for r in records),sum(len(r['boxes']) for r in records if r['split']==s)) for s in ('train','val')],len(groups),'source groups',dict(skipped))


if __name__=='__main__':
    main()
