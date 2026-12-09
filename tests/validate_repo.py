#!/usr/bin/env python3
"""Repository-specific static and asset checks for WortFlip.

Run from the repository root: python3 tests/validate_repo.py
No third-party Python packages are needed.
"""
from __future__ import annotations

from collections import Counter
from html.parser import HTMLParser
import json
from pathlib import Path
import re
import subprocess
import sys
import tempfile
from urllib.parse import urlsplit, unquote

ROOT = Path(__file__).resolve().parents[1]
GROUPS = {
    "lookalikes": ("LOOKALIKE_CARDS", 500, "lookalikes", "lookalike_examples", "l", "y"),
    "everyday": ("EVERYDAY_CARDS", 400, "everyday", "examples", "e", "x"),
    "nouns": ("NOUN_CARDS", 200, "nouns", "noun_examples", "n", "z"),
    "speaking": ("SPEAKING_CARDS", 100, "speaking", "speaking_examples", "s", "t"),
    "verbs": ("VERB_CARDS", 100, "verbs", "verb_examples", "v", "w"),
}
LEVELS = {"A1", "A2", "A1–A2", "B1", "B2", "C1"}
SPEEDS = {"100", "80", "60", "40"}
errors: list[str] = []
checked_audio: set[Path] = set()
checked_images: set[Path] = set()


def error(message: str) -> None:
    errors.append(message)
    print(f"ERROR: {message}", file=sys.stderr)


def expect(condition: bool, message: str) -> None:
    if not condition:
        error(message)


def read_json(path: Path):
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeError, json.JSONDecodeError) as exc:
        error(f"Invalid or missing JSON: {path.relative_to(ROOT)}: {exc}")
        return None


def js_json_constant(source: str, name: str):
    match = re.search(r"\bconst\s+" + re.escape(name) + r"\s*=\s*", source)
    if not match:
        error(f"Missing JavaScript data constant {name}")
        return None
    try:
        value, _ = json.JSONDecoder().raw_decode(source[match.end():])
        return value
    except json.JSONDecodeError as exc:
        error(f"Invalid JSON-formatted {name}: {exc}")
        return None


def local_file(location: str, base: Path = ROOT) -> Path | None:
    """Convert a site-relative URL into a checkout path; reject traversal."""
    url = urlsplit(location)
    if url.scheme or url.netloc or not url.path:
        return None
    target = (base / unquote(url.path)).resolve()
    if not target.is_relative_to(ROOT.resolve()):
        error(f"Asset escapes repository: {location}")
        return None
    return target


def check_file(path: Path | None, what: str, minimum: int = 1) -> None:
    if path is None:
        error(f"Invalid local {what} reference")
    elif not path.is_file():
        error(f"Missing {what}: {path.relative_to(ROOT)}")
    elif path.stat().st_size < minimum:
        error(f"Empty/truncated {what}: {path.relative_to(ROOT)}")


def check_mp3(path: Path) -> None:
    if path in checked_audio:
        return
    checked_audio.add(path)
    check_file(path, "MP3 audio", 500)
    if path.is_file():
        head = path.open("rb").read(12)
        if not (head.startswith(b"ID3") or (len(head) >= 2 and head[0] == 255 and head[1] & 0xE0 == 0xE0)):
            error(f"Invalid MP3 signature (or Git LFS pointer): {path.relative_to(ROOT)}")


def check_webp(path: Path) -> None:
    if path in checked_images:
        return
    checked_images.add(path)
    check_file(path, "WebP image", 12)
    if path.is_file():
        head = path.open("rb").read(12)
        if not (head[:4] == b"RIFF" and head[8:12] == b"WEBP"):
            error(f"Invalid WebP signature: {path.relative_to(ROOT)}")


class SiteParser(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=False)
        self.scripts: list[tuple[str, str]] = []
        self.assets: list[str] = []
        self._active_script = False
        self._script_type = ""
        self._pieces: list[str] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        data = dict(attrs)
        if tag == "script":
            self._script_type = data.get("type", "") or ""
            self._active_script = not data.get("src")
            self._pieces = []
        for attr in ("src", "href"):
            value = data.get(attr)
            if value and value.startswith(("./", "../")):
                self.assets.append(value)

    def handle_data(self, data: str) -> None:
        if self._active_script:
            self._pieces.append(data)

    def handle_endtag(self, tag: str) -> None:
        if tag == "script":
            if self._active_script:
                self.scripts.append((self._script_type, "".join(self._pieces)))
            self._active_script = False
            self._pieces = []


def check_js_and_html() -> None:
    files = [ROOT / "index.html", ROOT / "listening/30-minute.html"]
    with tempfile.TemporaryDirectory() as dirname:
        tmp = Path(dirname)
        for page in files:
            if not page.is_file():
                error(f"Missing HTML: {page.relative_to(ROOT)}")
                continue
            parser = SiteParser()
            parser.feed(page.read_text(encoding="utf-8"))
            for i, (kind, script) in enumerate(parser.scripts):
                if kind not in ("", "text/javascript", "module", "application/javascript") or not script.strip():
                    continue
                path = tmp / f"{page.stem}-{i}.{'mjs' if kind == 'module' else 'js'}"
                path.write_text(script, encoding="utf-8")
                result = subprocess.run(["node", "--check", str(path)], capture_output=True, text=True)
                if result.returncode:
                    error(f"JavaScript syntax in {page.relative_to(ROOT)} script {i}: {result.stderr.strip()[:500]}")
            for link in parser.assets:
                target = local_file(link, page.parent)
                # Navigation such as href="../" or href="../#listen-by-level"
                # legitimately points at a directory served as index.html.
                if target is not None and target.is_dir():
                    check_file(target / "index.html", "directory landing page", 1)
                else:
                    check_file(target, "HTML-linked asset", 1)
            print(f"JavaScript checked: {page.relative_to(ROOT)} ({len(parser.scripts)} inline scripts)")
    for script in set([ROOT / "sw.js", *ROOT.glob("**/*.js")]):
        if script.name == "sw.js" or (script.is_file() and "node_modules" not in script.parts and ".git" not in script.parts):
            if not script.is_file():
                error(f"Missing JavaScript: {script.relative_to(ROOT)}")
                continue
            result = subprocess.run(["node", "--check", str(script)], capture_output=True, text=True)
            if result.returncode:
                error(f"JavaScript syntax in {script.relative_to(ROOT)}: {result.stderr.strip()[:500]}")


def validate_all_json() -> None:
    for path in ROOT.rglob("*.json"):
        if "node_modules" in path.parts or ".git" in path.parts:
            continue
        read_json(path)
    print("All JSON files parse successfully.")


def validate_vocabulary(html: str) -> dict[str, list[dict]]:
    cards = {}
    for group, (constant, count, *_unused) in GROUPS.items():
        data = js_json_constant(html, constant)
        if not isinstance(data, list):
            error(f"Vocabulary {group} must be a JSON array")
            continue
        expect(len(data) == count, f"{group}: expected {count} cards, found {len(data)}")
        for i, card in enumerate(data):
            if not isinstance(card, dict):
                error(f"{group}[{i}] must be an object")
                continue
            for field in ("de", "en", "example", "exampleEn", "cefr", "type"):
                if not isinstance(card.get(field), str) or not card[field].strip():
                    error(f"{group}[{i}]: missing/empty {field}")
            if card.get("cefr") not in LEVELS:
                error(f"{group}[{i}]: unsupported CEFR {card.get('cefr')!r}")
            if group != "lookalikes" and not isinstance(card.get("topic"), str):
                error(f"{group}[{i}]: missing topic")
        cards[group] = data
    expect(sum(map(len, cards.values())) == 1300, "WortFlip must contain 1,300 vocabulary cards")
    print(f"Vocabulary validated: {sum(map(len, cards.values()))} cards in {len(cards)} collections.")
    return cards


def validate_audio_manifest(cards: dict[str, list[dict]]) -> None:
    doc = read_json(ROOT / "audio/tracks.json")
    if not isinstance(doc, dict):
        return
    expect(doc.get("version") == 1, "audio/tracks.json unexpected format version")
    groups = doc.get("collections", {})
    if not isinstance(groups, dict):
        error("audio/tracks.json collections must be an object")
        return
    all_expected: set[str] = set()
    for group, (_constant, size, words_key, examples_key, word_prefix, example_prefix) in GROUPS.items():
        if group not in cards:
            continue
        for key, prefix, field in ((words_key, word_prefix, "de"), (examples_key, example_prefix, "example")):
            entries = groups.get(key)
            if not isinstance(entries, list):
                error(f"Missing audio collection {key}")
                continue
            expect(len(entries) == size, f"Audio manifest {key} must have {size} entries")
            for i, card in enumerate(cards[group]):
                if i >= len(entries):
                    break
                entry = entries[i]
                filename = f"audio/{prefix}{i:03d}.mp3"
                if not isinstance(entry, dict):
                    error(f"Malformed entry {key}[{i}]")
                    continue
                expect(entry.get("text") == card.get(field), f"{key}[{i}] text mismatches vocabulary")
                expect(entry.get("file") == filename, f"{key}[{i}] audio path must be {filename}")
                all_expected.add(filename)
    expect(len(all_expected) == 2600, f"Expected 2600 distinct German audio paths; found {len(all_expected)}")
    for filename in sorted(all_expected):
        check_mp3(ROOT / filename)
    print(f"German audio checked: {len(checked_audio)} original-speed MP3s.")


def validate_images(html: str) -> None:
    pictures = js_json_constant(html, "WORD_PICTURES")
    if not isinstance(pictures, dict):
        error("WORD_PICTURES must be an object")
        return
    expected = set(GROUPS)
    expect(expected.issubset(pictures), f"Missing illustration groups: {expected - set(pictures)}")
    for group, mapping in pictures.items():
        # wortflip-bonus-picture-validator-v1: support separately installed bonus decks.
        if group not in GROUPS and group not in ('post','chapter8','chapter9','webwords','exam','newwords'):
            error(f"Unknown picture group: {group}")
            continue
        if group not in GROUPS:
            if not isinstance(mapping,dict):
                error(f'Malformed picture mapping for {group}')
                continue
            data = read_json(ROOT / (f'data/{group}-cards.json' if group!='exam' else 'data/b1-7-9-exam-cards.json'))
            if not isinstance(data, dict) or not isinstance(data.get('cards'), list):
                error(f"Missing data for picture group {group}")
                continue
            upper = len(data['cards'])
            if group=='exam':
                picture_indices={str(i) for i,c in enumerate(data['cards']) if c['topic'].startswith('Lektion')}
                expect(set(mapping)==picture_indices, 'Exam: 69 vocabulary picture mappings required')
            else:
                expect(len(mapping) == upper, f'{group}: every card must have an illustration')
                expect(set(mapping) == {str(j) for j in range(upper)}, f'{group}: picture index mapping is incomplete')
        else:
            upper = GROUPS[group][1]
        if not isinstance(mapping, dict):
            error(f"Malformed picture mapping for {group}")
            continue
        for key, stem in mapping.items():
            try:
                index = int(key)
            except (TypeError, ValueError):
                error(f"Invalid illustration card index {group}.{key}")
                continue
            if not (0 <= index < upper):
                error(f"Image index out of bounds: {group}[{index}]")
            if not isinstance(stem, str) or not re.fullmatch(r"[A-Za-z][A-Za-z0-9_-]*", stem):
                error(f"Unsafe image ID {group}.{key}: {stem!r}")
                continue
            check_webp(ROOT / "images" / f"{stem}.webp")
    print(f"Images checked: {len(checked_images)} unique referenced WebP files (unpictured cards are allowed).")


def validate_lessons(cards: dict[str, list[dict]]) -> None:
    doc = read_json(ROOT / "listening/lessons.json")
    if not isinstance(doc, dict) or not isinstance(doc.get("lessons"), list):
        return
    seen: set[tuple[str, int]] = set()
    for j, lesson in enumerate(doc["lessons"]):
        if not isinstance(lesson, dict) or lesson.get("group") not in cards:
            error(f"Invalid lesson {j} group")
            continue
        group = lesson["group"]
        indices = lesson.get("indices")
        if not isinstance(indices, list):
            error(f"Lesson {j} indices missing")
            continue
        for i in indices:
            if not isinstance(i, int) or not (0 <= i < len(cards[group])):
                error(f"Lesson {j}: index out of range {i!r}")
            elif (group, i) in seen:
                error(f"Lesson {j}: duplicate card {group} #{i}")
            else:
                seen.add((group, i))
    expect(len(seen) == 1300, f"Short-lesson catalog must cover all 1300 cards once; found {len(seen)}")
    # The 65 old listening/audio/lNNN.mp3 files are NOT present in this
    # project and are NOT used by its current filtered playback. Filtered lessons
    # use individual recorded German audio or browser speech. Do not falsely
    # fail a deployment on those unused legacy file strings.
    legacy_missing = [x.get("file") for x in doc["lessons"] if x.get("file") and not (ROOT / x["file"]).is_file()]
    if legacy_missing:
        print(f"NOTE: {len(legacy_missing)} optional legacy short-lesson MP3 links are absent; current filtered playback uses individual German clips instead.")


def validate_sessions(cards: dict[str, list[dict]]) -> None:
    doc = read_json(ROOT / "listening/30min-sessions.json")
    if not isinstance(doc, dict) or not isinstance(doc.get("sessions"), list):
        return
    expect(doc.get("version") == 3, "30-minute catalog must use the four-speed version 3 format")
    expect(set(map(str, doc.get("speeds", []))) == SPEEDS, "30-minute speed options must be 100/80/60/40")
    for j, session in enumerate(doc["sessions"]):
        if not isinstance(session, dict):
            error(f"Session {j} malformed")
            continue
        group = session.get("group")
        if group not in cards:
            error(f"Session {j} unknown group {group}")
            continue
        start, stop, total = session.get("first_card"), session.get("last_new_card"), session.get("cards")
        if not all(isinstance(n, int) for n in (start, stop, total)):
            error(f"Session {j} invalid card counts")
            continue
        expect(1 <= start <= stop <= len(cards[group]), f"Session {j} has invalid source card range")
        expect(total >= stop - start + 1, f"Session {j} has fewer cards than its range")
        variants = session.get("speeds", {})
        if not isinstance(variants, dict):
            error(f"Session {j} speed variants malformed")
            continue
        expect(set(variants) == SPEEDS, f"Session {j} must have four speed variants")
        for speed in SPEEDS:
            v = variants.get(speed)
            if not isinstance(v, dict):
                continue
            path = v.get("file", "")
            if not isinstance(path, str) or not path.startswith(f"listening/audio30/speeds/{speed}/"):
                error(f"Session {j} {speed}% has wrong file path {path!r}")
            elif path.endswith(".mp3"):
                check_mp3(ROOT / path)
            else:
                error(f"Session {j} {speed}% must reference MP3")
            if not isinstance(v.get("seconds"), (float, int)) or v["seconds"] < 1799.5:
                error(f"Session {j} {speed}% shorter than 30 minutes or lacks duration")
            offsets = v.get("card_offsets")
            if not isinstance(offsets, list) or len(offsets) != total:
                error(f"Session {j} {speed}% has mismatched card offsets")
            elif any(not isinstance(x, (float, int)) for x in offsets) or offsets != sorted(offsets):
                error(f"Session {j} {speed}% card offsets are invalid")
    print(f"Long listening audio checked: {len(doc['sessions']) * 4} four-speed MP3 references.")


def validate_device_data(cards: dict[str, list[dict]]) -> None:
    doc = read_json(ROOT / "listening/30min-device-cards.json")
    if not isinstance(doc, dict) or not isinstance(doc.get("cards"), dict):
        return
    for group, rows in cards.items():
        actual = doc["cards"].get(group)
        if not isinstance(actual, list) or len(actual) != len(rows):
            error(f"Device-listening data count mismatches {group}")
            continue
        for i, (expected, observed) in enumerate(zip(rows, actual)):
            if not isinstance(observed, dict) or any(observed.get(key) != expected[key] for key in ("en", "de", "exampleEn", "example")):
                error(f"Device-listening entry differs: {group}[{i}]")
    print("Device-listening text matches the vocabulary.")


def validate_pwa() -> None:
    manifest = read_json(ROOT / "manifest.webmanifest")
    if isinstance(manifest, dict):
        for icon in manifest.get("icons", []):
            source = icon.get("src")
            if isinstance(source, str):
                check_file(local_file(source), "PWA icon", 100)
    sw = (ROOT / "sw.js").read_text(encoding="utf-8") if (ROOT / "sw.js").is_file() else ""
    m = re.search(r"const\s+ASSETS\s*=\s*\[([^\]]+)\]", sw, re.S)
    if not m:
        error("Could not find the service worker's pre-cached ASSETS array")
    else:
        for rel in re.findall(r"['\"](\./[^'\"]+)['\"]", m.group(1)):
            if rel != "./":
                check_file(local_file(rel), "service-worker pre-cache file")


# wortflip-bonus-victoria-validator-v1
BONUS_EXPECTED = {'post': ('POST_CARDS', 32), 'chapter8': ('CHAPTER8_CARDS', 113)}

def validate_bonus_victoria(html: str) -> None:
    manifest = read_json(ROOT / 'audio/tracks.json')
    if not isinstance(manifest, dict):
        return
    collections = manifest.get('bonus_collections')
    if not isinstance(collections, dict):
        error('Victoria bonus audio collections are missing')
        return
    total = 0
    for deck, (constant, count) in BONUS_EXPECTED.items():
        data = read_json(ROOT / f'data/{deck}-cards.json')
        embedded = js_json_constant(html, constant)
        if not isinstance(data, dict) or not isinstance(data.get('cards'), list):
            error(f'{deck}: missing bonus card data')
            continue
        cards = data['cards']
        expect(len(cards) == count, f'{deck}: expected {count} bonus cards')
        expect(embedded == cards, f'{deck}: flashcard data differs from source JSON')
        normalized = []
        for i, card in enumerate(cards):
            if not isinstance(card, dict):
                error(f'{deck}[{i}]: not a flashcard')
                continue
            for field in ('de','en','example','exampleEn','topic','type','cefr'):
                if not isinstance(card.get(field), str) or not card[field].strip():
                    error(f'{deck}[{i}]: missing {field}')
            if card.get('cefr') not in LEVELS:
                error(f'{deck}[{i}]: unknown CEFR level')
            normalized.append(str(card.get('de','')).casefold().strip())
        expect(len(normalized) == len(set(normalized)), f'{deck}: duplicate German card text')
        for example in (False, True):
            name = f'{deck}_{"examples" if example else "words"}'
            rows = collections.get(name)
            if not isinstance(rows, list) or len(rows) != len(cards):
                error(f'{name}: incorrect recorded audio manifest')
                continue
            for i, card in enumerate(cards):
                expected = f'audio/bonus/{deck}/{"example" if example else "word"}-{i:03d}.mp3'
                entry = rows[i]
                if not isinstance(entry, dict) or entry.get('file') != expected or entry.get('text') != card['example' if example else 'de']:
                    error(f'{name}[{i}]: recorded file or text mismatch')
                check_mp3(ROOT / expected)
                total += 1
    print(f'Victoria bonus cards validated: 145 cards; {total} word/example audio files.')

# wortflip-chapter9-validator-v1
# The original 1,300 and earlier bonus decks retain their own CI tests.
def validate_chapter9_victoria(html: str) -> None:
    doc = read_json(ROOT / 'data/chapter9-cards.json')
    if not isinstance(doc, dict) or not isinstance(doc.get('cards'), list):
        error('Chapter 9 data file missing or invalid')
        return
    rows=doc['cards']
    expect(len(rows)==132, f'Chapter 9 must have 132 cards, got {len(rows)}')
    expect(js_json_constant(html,'CHAPTER9_CARDS')==rows, 'Embedded Chapter 9 cards differ from source JSON')
    manifest=read_json(ROOT/'audio/tracks.json')
    if not isinstance(manifest,dict): return
    bonus=manifest.get('bonus_collections',{})
    names=set()
    for i,card in enumerate(rows):
        if not isinstance(card,dict):
            error(f'Chapter 9 card {i} is not an object')
            continue
        for k in ('de','en','example','exampleEn','topic','type','cefr','source'):
            if not isinstance(card.get(k),str) or not card[k].strip():error(f'Chapter 9 {i} missing {k}')
        expect(card.get('cefr') in LEVELS, f'Chapter 9 {i} invalid CEFR')
        name=str(card.get('de','')).casefold().strip()
        expect(name not in names, f'Chapter 9 duplicate {name!r}')
        names.add(name)
    for example in (False,True):
        key=f'chapter9_{"examples" if example else "words"}'
        entries=bonus.get(key)
        if not isinstance(entries,list) or len(entries)!=len(rows):
            error(f'Chapter 9 audio manifest {key} has the wrong length')
            continue
        for i,card in enumerate(rows):
            if not isinstance(card,dict):continue
            expected=f'audio/bonus/chapter9/{"example" if example else "word"}-{i:03d}.mp3'
            e=entries[i]
            if not isinstance(e,dict) or e.get('file')!=expected or e.get('text')!=card.get('example' if example else 'de'):
                error(f'Chapter 9 audio manifest mismatch at {key}[{i}]')
            check_mp3(ROOT/expected)
    print('Chapter 9 Victoria cards checked: 132 cards and 264 MP3 clips.')


# wortflip-bonus-30min-validator-v1
# The original main-session generator/catalog remains unchanged.
def validate_bonus_30min() -> None:
    expected = {'post': 32, 'chapter8': 113, 'chapter9': 132}
    catalog = read_json(ROOT / 'listening/30min-bonus-sessions.json')
    device = read_json(ROOT / 'listening/30min-bonus-device-cards.json')
    if not isinstance(catalog, dict) or not isinstance(catalog.get('sessions'), list):
        error('Bonus 30-minute session catalog is missing or malformed')
        return
    if not isinstance(device, dict) or not isinstance(device.get('cards'), dict):
        error('Bonus device-listening text catalog is missing or malformed')
        return
    expect(catalog.get('version') == 1, 'Bonus listening catalog version must be 1')
    expect(set(map(str,catalog.get('speeds',[]))) == SPEEDS, 'Bonus sessions must support all 4 German speeds')
    expect(catalog.get('english_speed') == 1.0, 'Bonus recordings must keep English at 100%')
    covered = {group: [] for group in expected}
    ids = set()
    release_names = set()
    for i, session in enumerate(catalog['sessions']):
        if not isinstance(session, dict):
            error(f'Bonus session {i} must be an object'); continue
        sid, group = session.get('id'), session.get('group')
        if not isinstance(sid,str) or sid in ids:
            error(f'Invalid/duplicate bonus session id {sid!r}'); continue
        ids.add(sid)
        if group not in expected:
            error(f'Unknown bonus group {group!r}'); continue
        start, stop, total, repeats = (session.get(k) for k in ('first_card','last_new_card','cards','repeated_cards'))
        if not all(isinstance(n,int) for n in (start,stop,total,repeats)):
            error(f'Bonus session {sid}: invalid card counts');continue
        expect(1<=start<=stop<=expected[group],f'Bonus session {sid}: range out of bounds')
        expect(total==stop-start+1+repeats and repeats>=0,f'Bonus session {sid}: repeat count mismatch')
        covered[group].extend(range(start-1,stop))
        variants=session.get('speeds',{})
        if not isinstance(variants,dict) or set(variants)!=SPEEDS:
            error(f'Bonus session {sid}: must have four speed variants'); continue
        offsets_len=None
        for speed,meta in variants.items():
            if not isinstance(meta,dict):
                error(f'Bonus session {sid}/{speed}: metadata missing');continue
            rel=meta.get('file','')
            expected_url=f'https://github.com/YagmurKati/german-vocabulary-game/releases/download/wortflip-bonus-listening-20261201/{sid}-{speed}.mp3'
            if not isinstance(rel,str) or rel!=expected_url:
                error(f'Bonus session {sid}/{speed}: unexpected Release MP3 URL')
            else:
                release_names.add(f'{sid}-{speed}.mp3')
            if not isinstance(meta.get('seconds'),(int,float)) or meta['seconds']<1799.5:
                error(f'Bonus session {sid}/{speed}: below 30 minutes')
            offsets=meta.get('card_offsets')
            if not isinstance(offsets,list) or len(offsets)!=total or any(not isinstance(x,(int,float)) for x in offsets) or offsets!=sorted(offsets):
                error(f'Bonus session {sid}/{speed}: invalid timeline offsets')
    for group,size in expected.items():
        expect(covered[group] == list(range(size)), f'Bonus {group}: catalog must cover each card exactly once')
        original=read_json(ROOT/f'data/{group}-cards.json')
        rows=original.get('cards') if isinstance(original,dict) else None
        spoken=device['cards'].get(group)
        if not isinstance(rows,list) or len(rows)!=size or not isinstance(spoken,list) or len(spoken)!=size:
            error(f'Bonus {group}: device card count mismatch'); continue
        for i,(card,voicecard) in enumerate(zip(rows,spoken)):
            if not isinstance(voicecard,dict) or any(voicecard.get(k)!=card.get(k) for k in ('en','de','exampleEn','example')):
                error(f'Bonus {group}: device text differs for card {i}')
    # CI checks public Release asset existence and size without downloading huge MP3s.
    import os, urllib.request
    if os.environ.get('CI') == 'true':
        api='https://api.github.com/repos/YagmurKati/german-vocabulary-game/releases/tags/wortflip-bonus-listening-20261201'
        headers={'Accept':'application/vnd.github+json','User-Agent':'WortFlip-CI'}
        token=os.environ.get('GH_TOKEN','')
        if token:headers['Authorization']='Bearer '+token
        try:
            req=urllib.request.Request(api,headers=headers)
            with urllib.request.urlopen(req,timeout=45) as response:
                release=json.loads(response.read().decode('utf-8'))
            remote={asset['name']:asset['size'] for asset in release.get('assets',[])}
            for name in sorted(release_names):
                if remote.get(name,0) < 300000:
                    error(f'Missing/undersized public listening Release asset: {name}')
            print(f'Checked {len(release_names)} GitHub Release MP3 assets against the GitHub API.')
        except Exception as exc:
            error(f'Cannot verify the bonus MP3 GitHub Release assets: {exc}')
    print(f'Bonus listening checked: {len(catalog["sessions"])} continuous sessions, four speeds, all 277 cards.')



def validate_exam_victoria() -> None:
    """Verify Victoria MP3 text alignment and 30-minute session metadata."""
    src=read_json(ROOT/'data/b1-7-9-exam-cards.json')
    tracks=read_json(ROOT/'audio/tracks.json')
    sessions=read_json(ROOT/'listening/30min-exam-sessions.json')
    device=read_json(ROOT/'listening/30min-exam-device-cards.json')
    if any(not isinstance(x,dict) for x in (src,tracks,sessions,device)):
        error('B1.2 exam Victoria files missing or malformed');return
    rows=src.get('cards',[])
    expect(len(rows)==102, 'Exam: expected 102 cards')
    manifest=tracks.get('exam_collections',{})
    for kind,field in [('words','de'),('examples','example')]:
        entries=manifest.get(kind,[])
        expect(len(entries)==len(rows),f'Exam: {kind} recording count mismatches')
        for i,row in enumerate(rows):
            if i>=len(entries):break
            dest=f'audio/exam/{"word" if kind=="words" else "example"}-{i:03d}.mp3'
            expect(entries[i]=={'text':row[field],'file':dest}, f'Exam: {kind} #{i} audio text mismatch')
            check_mp3(ROOT/dest)
    expected={'exam7':41,'exam8':15,'exam9':13,'examgrammar':33}
    spoken=device.get('cards',{})
    for group,n in expected.items():
        expect(len(spoken.get(group,[]))==n,f'Exam: {group} device card count mismatch')
    found=set()
    for session in sessions.get('sessions',[]):
        group=session.get('group')
        sid=session.get('id')
        if group not in expected or sid in found:
            error('Exam: invalid/duplicate session');continue
        found.add(sid)
        expect(session['first_card']==1 and session['last_new_card']==expected[group],f'Exam: {group} coverage incorrect')
        expect(session['cards']==expected[group]+session['repeated_cards'],f'Exam: {group} repeats incorrect')
        expect(set(session.get('speeds',{}))=={'100','80','60','40'},f'Exam: {group} four-speed variants missing')
        for speed,entry in session.get('speeds',{}).items():
            expect(entry.get('seconds',0)>=1799.5,f'Exam: {group}/{speed} under 30 minutes')
            expect(entry.get('file')==f'https://github.com/YagmurKati/german-vocabulary-game/releases/download/wortflip-b1-exam-victoria-20261204/{sid}-{speed}.mp3',f'Exam: {sid}/{speed} URL mismatch')
            expect(len(entry.get('card_offsets',[]))==session['cards'],f'Exam: {sid}/{speed} timing mismatch')
    expect(len(found)==4,'Exam: expected four 30-minute sessions')
    print('Exam Victoria: 204 recordings, 4 thirty-minute sessions × 4 speeds validated.')



def validate_newword_victoria() -> None:
    """Additional My New Words cards must have aligned real Victoria MP3s and images."""
    doc=read_json(ROOT/'data/newwords-cards.json')
    tracks=read_json(ROOT/'audio/tracks.json')
    html=(ROOT/'index.html').read_text(encoding='utf-8')
    rows=doc.get('cards',[]) if isinstance(doc,dict) else []
    expect(bool(rows), 'New Words: cards not found')
    expect(js_json_constant(html,'NEW_WORD_CARDS')==rows,'New Words: JS/JSON mismatch')
    expect(len({str(c.get('de','')).casefold() for c in rows})==len(rows),'New Words: repeated German entries')
    for c in rows:
        for f in ('de','en','example','exampleEn','topic','type','cefr'):
            expect(bool(str(c.get(f,''))),f'New Words: missing {f}')
    collections=tracks.get('bonus_collections',{}) if isinstance(tracks,dict) else {}
    for kind,field in (('words','de'),('examples','example')):
        manifest=collections.get('newwords_'+kind,[])
        expect(len(manifest)==len(rows),f'New Words: {kind} MP3 count mismatch')
        for i,c in enumerate(rows):
            if i>=len(manifest):break
            dest=f'audio/bonus/newwords/{"word" if kind=="words" else "example"}-{i:03d}.mp3'
            expect(manifest[i]=={'text':c[field],'file':dest}, f'New Words: {kind} #{i} manifest mismatch')
            check_mp3(ROOT/dest)
    print(f'New Words: {len(rows)} cards, {2*len(rows)} Victoria audio clips verified.')

def main() -> int:
    if not (ROOT / "index.html").is_file():
        error("Run the validator in the WortFlip repository checkout")
    check_js_and_html()
    validate_all_json()
    html = (ROOT / "index.html").read_text(encoding="utf-8") if (ROOT / "index.html").exists() else ""
    cards = validate_vocabulary(html)
    validate_audio_manifest(cards)
    validate_bonus_victoria(html)
    validate_chapter9_victoria(html)
    validate_images(html)
    validate_lessons(cards)
    validate_sessions(cards)
    validate_device_data(cards)
    validate_bonus_30min()
    validate_exam_victoria()
    validate_newword_victoria()
    validate_pwa()
    if errors:
        print(f"FAILED: {len(errors)} checks failed.", file=sys.stderr)
        return 1
    print(f"PASSED: syntax, JSON, 1300 cards, {len(checked_audio)} audio files, {len(checked_images)} referenced images, listening data, PWA assets.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
