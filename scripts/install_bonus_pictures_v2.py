#!/usr/bin/env python3
"""Install 277 audited WortFlip bonus flashcard images from a packaged ZIP.

Uses fully rendered pictures: no AI API, no random scene selection, no downloads.
Does not touch words, Victoria MP3s, listening recordings, storage IDs, or tests.
"""
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
import re
import sys
import zipfile

ROOT=Path(__file__).resolve().parents[1]
ZIP=ROOT/'assets/bonus-v2-pictures.zip'
HTML=ROOT/'index.html'
SW=ROOT/'sw.js'
EXPECTED={'post':32,'chapter8':113,'chapter9':132}
CACHE_TAG='wortspiel-pwa-v99-bonus-v2-direct-277'

def sha256(data):return hashlib.sha256(data).hexdigest()

def validate_archive():
    if not ZIP.is_file():raise FileNotFoundError(f'Missing image bundle: {ZIP}')
    validated={}
    with zipfile.ZipFile(ZIP) as z:
        names=set(z.namelist())
        if 'manifest.json' not in names:raise ValueError('Picture archive has no manifest.json')
        manifest=json.loads(z.read('manifest.json'))
        rows=manifest.get('cards',[])
        if len(rows)!=sum(EXPECTED.values()):raise ValueError(f'Expected 277 audit rows, got {len(rows)}')
        for deck,total in EXPECTED.items():
            doc=json.loads((ROOT/'data'/f'{deck}-cards.json').read_text(encoding='utf-8'))
            cards=doc['cards']
            if len(cards)!=total:raise ValueError(f'{deck}: expected {total} source cards, got {len(cards)}')
        for row in rows:
            deck=row['deck'];i=row['index'];path=row['path']
            if deck not in EXPECTED or type(i)!=int or not 0<=i<EXPECTED[deck]:
                raise ValueError(f'Invalid image manifest entry: {row}')
            expected=f'images/bonus-{deck}-{i:03d}.webp'
            if path!=expected:raise ValueError(f'Unexpected image path {path} (expected {expected})')
            if path not in names:raise FileNotFoundError(f'Missing picture {path}')
            source=json.loads((ROOT/'data'/f'{deck}-cards.json').read_text(encoding='utf-8'))['cards'][i]
            if row['de']!=source['de']:
                raise ValueError(f'Word misalignment {deck}[{i}]: {row["de"]!r} != {source["de"]!r}')
            payload=z.read(path)
            if sha256(payload)!=row['sha256']:raise ValueError(f'Checksum mismatch: {path}')
            if not (payload[:4]==b'RIFF' and payload[8:12]==b'WEBP'):
                raise ValueError(f'Not a valid WebP header: {path}')
            if len(payload)<1300:raise ValueError(f'Picture too small: {path}')
            if path in validated:raise ValueError(f'Duplicate picture: {path}')
            validated[path]=(deck,i,payload)
    if len(validated)!=277:raise ValueError(f'Expected exactly 277 unique images, got {len(validated)}')
    return validated

def patch_html_images(src):
    marker=re.search(r'\bconst\s+WORD_PICTURES\s*=\s*',src)
    if not marker:raise ValueError('WORD_PICTURES constant missing from current app')
    data,consumed=json.JSONDecoder().raw_decode(src[marker.end():])
    if not isinstance(data,dict):raise ValueError('WORD_PICTURES is not a JSON object')
    for deck,total in EXPECTED.items():
        data[deck]={str(i):f'bonus-{deck}-{i:03d}' for i in range(total)}
    new=src[:marker.end()]+json.dumps(data,ensure_ascii=False,separators=(',',':'))+src[marker.end()+consumed:]
    # The existing WortFlip bonus picture function reads WORD_PICTURES; we
    # preserve the same names to keep its UI and browser tests working.
    if "WORD_PICTURES[library]?.[i]" not in new:
        raise ValueError('Current app lacks bonus picture support; install earlier picture workflow first')
    return new

def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('--check',action='store_true')
    args=parser.parse_args()
    validated=validate_archive()
    if args.check:
        src=HTML.read_text(encoding='utf-8')
        patched=patch_html_images(src)
        # We permit identical src, since this installer is safe on repeated runs.
        for file in validated:
            p=ROOT/file
            if not p.is_file():raise FileNotFoundError(file)
            if sha256(p.read_bytes())!=sha256(validated[file][2]):raise ValueError('Deployed image mismatch: '+file)
        print('PASS: all 277 rendered images, deck words, checksums and picture mappings verified')
        return
    src=HTML.read_text(encoding='utf-8')
    new_html=patch_html_images(src)
    sw=SW.read_text(encoding='utf-8')
    new_sw,n=re.subn(r"const CACHE_NAME = 'wortspiel-pwa-[^']+';",f"const CACHE_NAME = '{CACHE_TAG}';",sw,count=1)
    if n!=1:raise ValueError('PWA cache name not found; no files modified')
    for rel,(_,_,payload) in validated.items():
        path=ROOT/rel;path.parent.mkdir(parents=True,exist_ok=True)
        path.write_bytes(payload)
    if new_html!=src:HTML.write_text(new_html,encoding='utf-8')
    if new_sw!=sw:SW.write_text(new_sw,encoding='utf-8')
    print('Installed:',len(validated),'new word-specific images; existing card IDs, audio and progress preserved')

if __name__=='__main__':main()
