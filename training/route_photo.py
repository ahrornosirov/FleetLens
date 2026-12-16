"""Local CLIP routing for truck inspection photos. Scores describe the view only."""
import argparse
import hashlib
import json
from pathlib import Path
import re
import urllib.request

import numpy as np
import onnxruntime as ort
from PIL import Image, ImageOps

BASE = Path(__file__).resolve().parent / 'data/clip-router'
REVISION = '6b7c523703ae26e39be4b03774966f8571c7f523'
FILES = {
    'tokenizer.json': 'f7f3b7af117d467b58374797691a6438d3e6b9e9cef800dfd5dced7f697a90cd',
    'onnx/text_model_quantized.onnx': '73baab855d406190da9faa498cfedf65f15cf309f4cc7385b7b032e6d08e5c3a',
    'onnx/vision_model_quantized.onnx': '583fd1110a514667812fee7d684952aaf82a99b959760c8d7dca7e0ab9839299',
}
PROMPTS = {
    'tires_wheels': ['truck tires and wheel rims', 'a mudflap behind a truck tire', 'a pair of rubber tires on an axle', 'the rubber tread of a tire', 'a close up of dual truck wheels'],
    'body_panels': ['the side of a semi trailer', 'a white metal trailer wall with rivets', 'a truck exterior', 'a side view of a truck cab', 'the white side of a box trailer with red reflective tape and wheels', 'a truck trailer side panel with reflective stripes', 'the front corner of a white trailer', 'the side door and front fender of a semi truck'],
    'lights_reflectors': ['illuminated red tail lights below two closed rear doors', 'a close up of vehicle lights', 'a headlight assembly', 'a close up of a row of red rear lamps on the truck bumper'],
    'landing_gear': ['the support legs and crank underneath a semi trailer', 'truck trailer landing gear on the ground', 'black landing legs under the trailer standing on asphalt'],
    'air_connections': ['red and blue air brake hoses on a semi truck', 'a close up of a gladhand air hose connector', 'a round rubber seal on a blue metal hose coupling'],
    'electrical': ['a close up of a round trailer electrical plug socket with pins', 'a seven pin electrical connector'],
    'mirrors_glass': ['a close up of a truck side mirror', 'a close up of a cracked windshield'],
    'other': ['an unrelated object', 'a person', 'a document or screenshot', 'a landscape', 'a completely dark or blank image', 'a truck interior dashboard', 'a truck engine', 'the underside of a truck chassis',
              # Whole-tractor views: keep them away from the panel and tire damage checks.
              'the front of a semi truck cab with headlights and grille', 'a full side view of a red or white tractor cab with sleeper', 'a whole semi truck tractor parked in a lot'],
}
KEY = hashlib.sha256(json.dumps(PROMPTS).encode()).hexdigest()[:12]
EMBEDDINGS = BASE / f'prompts-{KEY}.npy'


def session(name):
    options = ort.SessionOptions()
    options.intra_op_num_threads = 3
    return ort.InferenceSession(str(BASE/f'{name}_model_quantized.onnx'), options, providers=['CPUExecutionProvider'])


def unit(data):
    return data / np.maximum(np.linalg.norm(data,axis=-1,keepdims=True),1e-8)


def prepare():
    BASE.mkdir(parents=True,exist_ok=True)
    for remote, digest in FILES.items():
        path = BASE / Path(remote).name
        if not path.exists():
            url = f'https://huggingface.co/Xenova/clip-vit-base-patch32/resolve/{REVISION}/{remote}'
            part = path.with_suffix('.partial')
            urllib.request.urlretrieve(url,part)
            if hashlib.sha256(part.read_bytes()).hexdigest() != digest:
                raise ValueError('Unexpected download digest for '+remote)
            part.replace(path)
        if hashlib.sha256(path.read_bytes()).hexdigest() != digest:
            raise ValueError('Unexpected file digest for '+remote)
    model = json.loads((BASE/'tokenizer.json').read_text())['model']
    ranks = {tuple(pair.split()): i for i,pair in enumerate(model['merges'])}

    # The fixed prompts consist only of lowercase ASCII words.
    def encode(text):
        assert re.fullmatch('[a-z ]+', text)
        ids = [49406]
        for word in text.split():
            symbols = list(word)
            symbols[-1] += '</w>'
            while len(symbols)>1:
                pair = min(zip(symbols,symbols[1:]), key=lambda p:ranks.get(p,10**9))
                if pair not in ranks:
                    break
                merged = []
                for symbol in symbols:
                    if merged and (merged[-1],symbol) == pair:
                        merged[-1] += symbol
                    else:
                        merged.append(symbol)
                symbols = merged
            ids.extend(model['vocab'][s] for s in symbols)
        return ids + [49407]
    text_model = session('text')
    vectors = []
    for prompts in PROMPTS.values():
        for prompt in prompts:
            ids = np.array([encode('a photo of '+prompt)], dtype=np.int64)
            vectors.append(text_model.run(['text_embeds'],{'input_ids':ids})[0][0])
    np.save(EMBEDDINGS,unit(np.array(vectors)),allow_pickle=False)


def scores(model, prompts, path):
    with Image.open(path) as source:
        image = ImageOps.exif_transpose(source).convert('RGB')
    # Retain edge details on truck photos as well as the conventional center crop.
    mean = np.float32([.48145466,.4578275,.40821073])
    std = np.float32([.26862954,.26130258,.27577711])
    views = [ImageOps.fit(image,(224,224),Image.Resampling.BICUBIC),
             ImageOps.pad(image,(224,224),Image.Resampling.BICUBIC,color=(123,117,104))]
    pixels = (np.array(views,dtype=np.float32)/255-mean)/std
    vectors = model.run(['image_embeds'],{'pixel_values':pixels.transpose(0,3,1,2)})[0]
    values = (unit(vectors) @ prompts.T).mean(0)
    result = {}
    start = 0
    for key, descriptions in PROMPTS.items():
        result[key] = float(np.mean(sorted(values[start:start+len(descriptions)])[-2:])) if key != 'other' else float(max(values[start:start+len(descriptions)]))
        start += len(descriptions)
    return result


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--prepare',action='store_true')
    parser.add_argument('photos',nargs='*',type=Path)
    args = parser.parse_args()
    if args.prepare:
        prepare()
    if args.photos:
        net = session('vision')
        prompts = np.load(EMBEDDINGS,allow_pickle=False)
        for path in args.photos:
            print(json.dumps(scores(net,prompts,path),allow_nan=False),flush=True)
