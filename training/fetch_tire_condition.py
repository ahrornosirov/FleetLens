"""Fetch a bounded, reproducible sample of the published tire condition data."""
import argparse
from concurrent.futures import ThreadPoolExecutor
import hashlib
import json
from pathlib import Path
import re
import subprocess

DATA = Path(__file__).resolve().parent / 'data/tire-condition-public'


def download(task):
    label, row, split, block = task
    details = row['content_details']
    uri = details['download_url']
    if uri != f"https://data.mendeley.com/public-files/datasets/bn7ch8tvyp/files/{row['id']}/file_downloaded":
        raise ValueError('Unexpected download URL')
    expected = details['sha256_hash']
    path = DATA / 'images' / label / (row['id'] + '.jpg')
    path.parent.mkdir(parents=True, exist_ok=True)
    if not path.exists() or hashlib.sha256(path.read_bytes()).hexdigest() != expected:
        pending = path.with_suffix('.part')
        subprocess.run(['curl', '-fsSL', '--retry', '1', '--max-time', '120',
                        '--max-filesize', str(details['size']), uri, '-o', str(pending)], check=True)
        if hashlib.sha256(pending.read_bytes()).hexdigest() != expected:
            raise ValueError(f"Checksum mismatch for {row['filename']}")
        pending.replace(path)
    return dict(path=str(path.relative_to(DATA)), label=label, split=split,
                block=block, source=row['filename'], sha256=expected)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--per-block', type=int, default=6)
    args = parser.parse_args()
    tasks = []
    for label in ('good', 'defective'):
        rows = json.loads((DATA / (label + '.json')).read_text())
        # Use whole numeric filename bands as splits. Source tire IDs are unavailable.
        for block, (lo, hi, split) in enumerate(((1,100,'train'),(151,250,'val'),(301,400,'train'),
                                                (451,550,'test'),(601,700,'train'),(751,820,'train'))):
            selected = []
            for row in rows:
                nums = re.findall(r'\d+', row['filename'])
                if nums and lo <= int(nums[0]) <= hi and row['status'] == 'COMPLETED':
                    selected.append(row)
            selected.sort(key=lambda row: hashlib.sha256(row['id'].encode()).digest())
            tasks.extend((label, row, split, block) for row in selected[:args.per_block])
    with ThreadPoolExecutor(max_workers=12) as pool:
        records = []
        for n, record in enumerate(pool.map(download, tasks), 1):
            records.append(record)
            if n % 12 == 0:
                print(f'Verified {n} of {len(tasks)} images', flush=True)
    (DATA / 'sample.json').write_text(json.dumps(records, indent=2))


if __name__ == '__main__':
    main()
