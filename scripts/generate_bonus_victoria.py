#!/usr/bin/env python3
"""Generate Victoria MP3 clips for the optional Post and Chapter 8 flashcard decks.

Runs on free GitHub Actions with the existing Kokoro Victoria service listening
on localhost. Generates two natural-speed German MP3s for every added card:
word and real-life example sentence. No paid API or credentials are required.
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path

from generate_missing_victoria import synthesize

ROOT = Path(__file__).resolve().parents[1]
DECKS = {"post": ROOT / "data/post-cards.json", "chapter8": ROOT / "data/chapter8-cards.json"}


def expected(deck: str, root: Path = ROOT):
    doc = json.loads((root / f"data/{'post' if deck == 'post' else 'chapter8'}-cards.json").read_text(encoding="utf-8"))
    cards = doc['cards']
    if len(cards) != (32 if deck == 'post' else 113):
        raise ValueError(f"Expected complete {deck} vocabulary; found {len(cards)} cards")
    for i, card in enumerate(cards):
        for field in ('de', 'example'):
            phrase = card[field].strip()
            if not phrase: raise ValueError(f"Empty German {deck} {i} {field}")
            yield (f"{'word' if field == 'de' else 'example'}-{i:03d}.mp3", phrase)


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument('--deck', choices=DECKS, required=True)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    args.output.mkdir(parents=True, exist_ok=True)
    items = list(expected(args.deck))
    for n, (filename, phrase) in enumerate(items, 1):
        destination = args.output / filename
        if destination.exists() and destination.stat().st_size >= 500:
            continue
        content = synthesize(phrase)
        partial = destination.with_suffix('.mp3.part')
        partial.write_bytes(content)
        partial.replace(destination)
        if n % 15 == 0 or n == len(items):
            print(f"Victoria {args.deck}: {n}/{len(items)} clips recorded at 100%", flush=True)
    for filename, _ in items:
        f = args.output / filename
        if not f.is_file() or f.stat().st_size < 500 or f.open('rb').read(3)[:2] not in (b'ID', b'\xff\xfb', b'\xff\xf3', b'\xff\xf2'):
            raise ValueError(f"Missing or corrupt Victoria recording: {f}")
    print(f"Complete: {len(items)} normal-speed Victoria clips for {args.deck}")


if __name__ == '__main__':
    main()
