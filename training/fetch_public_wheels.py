"""Resume the pinned DataCluster Labs archive in verified byte ranges."""
import concurrent.futures
from pathlib import Path
import subprocess
import tempfile
import time
import zipfile

URL = 'https://www.kaggle.com/api/v1/datasets/download/dataclusterlabs/vehicle-wheel-detection'
SIZE = 2244342620
CHUNK = 16 * 1024**2
ROOT = Path(__file__).resolve().parent/'data/public-wheels'


def fetch(index):
    start=index*CHUNK
    stop=min(SIZE,start+CHUNK)-1
    target=ROOT/'chunks'/str(index)
    if target.exists() and target.stat().st_size==stop-start+1:
        return
    partial=target.with_suffix('.part')
    for attempt in range(3):
        with tempfile.NamedTemporaryFile() as headers:
            result=subprocess.run(['curl','-sfL','--range',f'{start}-{stop}','--max-time','240','--max-filesize',str(stop-start+1),'-D',headers.name,'-o',str(partial),URL])
            headers.seek(0)
            valid=f'content-range: bytes {start}-{stop}/{SIZE}'.encode() in headers.read().lower()
        if not result.returncode and valid and partial.stat().st_size==stop-start+1:
            partial.replace(target)
            return
        time.sleep(1+attempt)
    raise RuntimeError(f'Incomplete byte range {start}-{stop}')


def main():
    archive = ROOT/'vehicle-wheel-detection.zip'
    if archive.is_file() and archive.stat().st_size == SIZE:
        with zipfile.ZipFile(archive) as existing:
            if existing.testzip() is None:
                print('Already verified:', archive)
                return
    (ROOT/'chunks').mkdir(parents=True,exist_ok=True)
    total=(SIZE+CHUNK-1)//CHUNK
    with concurrent.futures.ThreadPoolExecutor(max_workers=12) as pool:
        for n,_ in enumerate(pool.map(fetch,range(total)),1):
            if n%10==0: print(f'{n}/{total} chunks verified',flush=True)
    path=ROOT/'vehicle-wheel-detection.zip'
    tmp=path.with_suffix('.assembling')
    with tmp.open('wb') as out:
        for i in range(total):
            with (ROOT/'chunks'/str(i)).open('rb') as stream:
                while buf:=stream.read(1024**2): out.write(buf)
    with zipfile.ZipFile(tmp) as z:
        if z.testzip() is not None:raise ValueError('Archive CRC failed')
        print('Archive entries:',len(z.infolist()))
    tmp.replace(path)
    for i in range(total):(ROOT/'chunks'/str(i)).unlink()
    print(f'Verified {path} ({path.stat().st_size} bytes)',flush=True)


if __name__=='__main__':main()
