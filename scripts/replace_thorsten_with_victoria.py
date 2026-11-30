#!/usr/bin/env python3
"""Regenerate the original 1,600 Thorsten MP3s as Victoria at natural speed.

Batch mode creates NEW files without touching published recordings. Finalize
runs only after all 1,600 replacements have been gathered and validated.
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path
import re
import subprocess

from generate_listening_mp3 import ROOT, GROUP_SOURCES, SAMPLE_RATE, get_pcm, load_cards, silence
from generate_missing_victoria import synthesize, VOICE

STAGE = ROOT / 'victoria-replacement' / 'audio'
AUDIO = ROOT / 'audio'
SOURCE = {
    'lookalikes': ('l', 'y', 'lookalikes', 'lookalike_examples'),
    'everyday': ('e', 'x', 'everyday', 'examples'),
}
ALL = 400
EXPECTED = 1600
VERSION = 'victoria-all-20261130'


def load_source():
    text = (ROOT / 'index.html').read_text(encoding='utf-8')
    return {name: load_cards(text, cname) for name, cname in GROUP_SOURCES.items()}


def paths():
    for group, (word_prefix, example_prefix, *_rest) in SOURCE.items():
        for idx in range(ALL):
            yield group, idx, 'de', f'{word_prefix}{idx:03d}.mp3'
            yield group, idx, 'example', f'{example_prefix}{idx:03d}.mp3'


def check_source(source):
    if len(source['lookalikes']) != 500 or len(source['everyday']) != 400:
        raise ValueError('Original WortFlip card counts changed; refusing to replace audio.')
    manifest = json.loads((AUDIO / 'tracks.json').read_text(encoding='utf-8'))
    if manifest.get('version') != 1:
        raise ValueError('Unrecognized original audio manifest version')
    for group, (word_prefix, example_prefix, words_key, examples_key) in SOURCE.items():
        collections = manifest['collections']
        if len(collections[words_key]) < ALL or len(collections[examples_key]) < ALL:
            raise ValueError(f'Original {group} tracks are missing from the manifest')
        for idx in range(ALL):
            for field, key, prefix in [('de', words_key, word_prefix), ('example', examples_key, example_prefix)]:
                item = collections[key][idx]
                if item['file'] != f'audio/{prefix}{idx:03d}.mp3' or item['text'] != source[group][idx][field]:
                    raise ValueError(f'Track manifest mismatch for {group} #{idx} {field}')
    return manifest


def batch(group, start, end):
    source = load_source()
    check_source(source)
    if group not in SOURCE or not (0 <= start < end <= ALL):
        raise ValueError('Invalid batch range')
    STAGE.mkdir(parents=True, exist_ok=True)
    files = [entry for entry in paths() if entry[0] == group and start <= entry[1] < end]
    for n, (g, idx, field, filename) in enumerate(files, 1):
        phrase = source[g][idx][field].strip()
        if not phrase:
            raise ValueError(f'Empty text {g} {idx} {field}')
        output = STAGE / filename
        data = synthesize(phrase)  # Victoria df_victoria, original 100% speed.
        if len(data) < 500:
            raise ValueError(f'Invalid recording: {filename}')
        output.write_bytes(data)
        if n % 25 == 0 or n == len(files):
            print(f'Victoria {group} {start}:{end} [{n}/{len(files)}] completed', flush=True)
    print(f'Finished batch: {group}, {start}–{end-1}, {len(files)} files', flush=True)


def replace_one(text: str, old: str, new: str, *, required=False):
    if old not in text:
        if required:
            raise ValueError(f'Expected source string not found: {old[:90]}')
        return text
    return text.replace(old, new)


def regenerate_short_lessons(source):
    """Refresh the 65 older bilingual lesson MP3s so none still contain Thorsten."""
    from piper import PiperVoice
    catalog = json.loads((ROOT / 'listening' / 'lessons.json').read_text(encoding='utf-8'))
    lessons = catalog['lessons']
    if len(lessons) != 65 or sum(len(s['indices']) for s in lessons) != 1300:
        raise ValueError('Original 65 lessons changed; refusing to generate partial lesson audio')
    voice = PiperVoice.load(str((ROOT / 'en_US-lessac-medium.onnx').resolve()))
    for number, lesson in enumerate(lessons, 1):
        cards = source[lesson['group']]
        dest = ROOT / lesson['file']
        dest.parent.mkdir(parents=True, exist_ok=True)
        tmp = dest.with_suffix('.mp3.replacing')
        proc = subprocess.Popen([
            'ffmpeg', '-nostdin', '-y', '-hide_banner', '-loglevel', 'error',
            '-f', 's16le', '-ar', str(SAMPLE_RATE), '-ac', '1', '-i', 'pipe:0',
            '-codec:a', 'libmp3lame', '-b:a', '40k', '-f', 'mp3', str(tmp)
        ], stdin=subprocess.PIPE)
        try:
            assert proc.stdin is not None
            proc.stdin.write(silence(.5))
            for idx in lesson['indices']:
                card = cards[idx]
                for field, example, gap in [('en', None, 2.5), ('de', False, .7),
                                            ('exampleEn', None, 2.5), ('example', True, 1.15)]:
                    if example is None:
                        pcm = get_pcm(voice, card[field].strip())
                    else:
                        prefix = {'lookalikes': ('l', 'y'), 'everyday': ('e', 'x'),
                                  'nouns': ('n', 'z'), 'speaking': ('s', 't'), 'verbs': ('v', 'w')}[lesson['group']][int(example)]
                        clip = AUDIO / f'{prefix}{idx:03d}.mp3'
                        pcm = subprocess.check_output([
                            'ffmpeg', '-nostdin', '-v', 'error', '-i', str(clip),
                            '-f', 's16le', '-acodec', 'pcm_s16le',
                            '-ar', str(SAMPLE_RATE), '-ac', '1', 'pipe:1'
                        ])
                    proc.stdin.write(pcm)
                    proc.stdin.write(silence(gap))
            proc.stdin.close()
            if proc.wait():
                raise RuntimeError(f'ffmpeg failed for lesson {lesson["id"]}')
            if not tmp.is_file() or tmp.stat().st_size < 20000:
                raise RuntimeError(f'Invalid lesson output {lesson["id"]}')
            tmp.replace(dest)
        except BaseException:
            if proc.stdin and not proc.stdin.closed:
                proc.stdin.close()
            if proc.poll() is None:
                proc.kill()
            proc.wait()
            tmp.unlink(missing_ok=True)
            raise
        if number % 10 == 0 or number == len(lessons):
            print(f'Rebuilt {number}/{len(lessons)} older bilingual lessons with Victoria.', flush=True)


def finalize():
    source = load_source()
    manifest = check_source(source)
    expected = list(paths())
    if len(expected) != EXPECTED or len({name for _, _, _, name in expected}) != EXPECTED:
        raise AssertionError('Expected exactly 1,600 unique legacy clips')
    if not STAGE.is_dir():
        raise FileNotFoundError('Victoria replacement files have not been generated')
    observed = {p.name for p in STAGE.glob('*.mp3')}
    required = {name for _, _, _, name in expected}
    if observed != required:
        raise ValueError(f'Incomplete artifact: missing {len(required-observed)} files, unexpected {len(observed-required)} files')
    # Reject corrupt files *before* overwriting anything in Git workspace.
    for num, (_, _, _, name) in enumerate(expected, 1):
        path = STAGE / name
        if path.stat().st_size < 500:
            raise ValueError(f'Suspiciously small MP3: {name}')
        result = subprocess.run(['ffprobe', '-v', 'error', '-show_entries', 'format=duration',
                                 '-of', 'default=noprint_wrappers=1:nokey=1', str(path)],
                                capture_output=True, text=True, check=True)
        if float(result.stdout.strip()) <= 0.1:
            raise ValueError(f'Invalid MP3 duration: {name}')
        if num % 400 == 0:
            print(f'Validated {num}/{EXPECTED} new Victoria MP3s', flush=True)
    # Originals stay recoverable from the Git history before the final commit.
    for _, _, _, name in expected:
        (STAGE / name).replace(AUDIO / name)
    regenerate_short_lessons(source)
    manifest['recorded_german_voice'] = VOICE
    manifest['all_german_voice'] = VOICE
    manifest['replaced_legacy_german_clips'] = EXPECTED
    manifest['additional_voice'] = {
        'id': VOICE,
        'source': 'Free German Victoria Kokoro voice',
        'scope': 'All 1,300 German cards and their example sentences',
        'recorded_speed': 1.0,
        'playback_speed_options': [1, .8, .6, .4],
        'original_thorsten_restorable_from_git_history': True,
    }
    (AUDIO / 'tracks.json').write_text(json.dumps(manifest, ensure_ascii=False, indent=2)+'\n', encoding='utf-8')
    index = ROOT / 'index.html'
    html = index.read_text(encoding='utf-8')
    html = replace_one(html, 'Thorsten/Victoria', 'Victoria')
    html = replace_one(html, "const siteUrl='./'+file;", "const siteUrl='./'+file+'?voice=victoria-all-20261130';", required=True)
    html = replace_one(html, 'const githubUrl=DIRECT_AUDIO_ROOT+file;',
                       "const githubUrl=DIRECT_AUDIO_ROOT+file+'?voice=victoria-all-20261130';", required=True)
    html = replace_one(html, "const url='./'+lesson.file;",
                       "const url='./'+lesson.file+'?voice=victoria-all-20261130';")
    html = replace_one(html,
        "return './audio/'+two[isExample?1:0]+String(index).padStart(3,'0')+'.mp3';",
        "return './audio/'+two[isExample?1:0]+String(index).padStart(3,'0')+'.mp3?voice=victoria-all-20261130';")
    # Existing offline cache contains Thorsten clips: use versioned URLs for new downloads.
    html = replace_one(html, "new URL('./'+track.file, location.href).href",
                       "new URL('./'+track.file+'?voice=victoria-all-20261130', location.href).href")
    html = replace_one(html, 'DIRECT_AUDIO_ROOT+track.file);',
                       "DIRECT_AUDIO_ROOT+track.file+'?voice=victoria-all-20261130');")
    index.write_text(html, encoding='utf-8')
    player = ROOT / 'listening' / '30-minute.html'
    page = player.read_text(encoding='utf-8')
    page = replace_one(page, 'Thorsten / Victoria', 'Victoria')
    page = replace_one(page, 'const urlFor=info=>new URL(info.file,root).href;',
                       "const urlFor=info=>new URL(info.file,root).href+'?voice=victoria-all-20261130';", required=True)
    player.write_text(page, encoding='utf-8')
    builder = ROOT / 'scripts' / 'generate_30min_listening.py'
    content = builder.read_text(encoding='utf-8')
    content = replace_one(content, 'All stored German Thorsten and Victoria MP3s remain untouched at 100%.',
                          'All stored German Victoria MP3s remain untouched at 100%.')
    content = replace_one(content, "'german_voices':'existing Thorsten and additional Victoria at original source speed'",
                          "'german_voices':'Victoria for all 1300 German cards at original source speed'", required=True)
    builder.write_text(content, encoding='utf-8')
    sw = ROOT / 'sw.js'
    s = sw.read_text(encoding='utf-8')
    s, count = re.subn(r"const CACHE_NAME = 'wortspiel-pwa-[^']+';",
                       "const CACHE_NAME = 'wortspiel-pwa-v34-victoria-all';", s, count=1)
    if count != 1:
        raise ValueError('Service worker cache name unexpectedly changed')
    s = replace_one(s, "name.startsWith(CACHE_PREFIX) && name !== CACHE_NAME",
                    "(name.startsWith(CACHE_PREFIX) && name !== CACHE_NAME) || name === 'wortspiel-recorded-german-v1'", required=True)
    sw.write_text(s, encoding='utf-8')
    print('Replaced 1,600 legacy clips, all 65 older lessons, and updated app references.')
    print('Next run scripts/generate_30min_listening.py to refresh all 4-speed continuous MP3s.')


def main():
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest='mode', required=True)
    sb = sub.add_parser('batch')
    sb.add_argument('--group', required=True, choices=list(SOURCE))
    sb.add_argument('--start', type=int, required=True)
    sb.add_argument('--end', type=int, required=True)
    sub.add_parser('finalize')
    args = ap.parse_args()
    if args.mode == 'batch':
        batch(args.group, args.start, args.end)
    else:
        finalize()


if __name__ == '__main__':
    main()
