#!/usr/bin/env python3
"""Add 30+ minute continuous bilingual WortFlip sessions for bonus decks only.

Reads the CURRENT published JSON cards and recorded Victoria MP3 clips.
English is synthesized with free Piper en_US-lessac-medium at normal speed.
German speech uses recorded Victoria at 100/80/60/40%, English never slows.
Writes separate bonus catalogs, leaving all older sessions and recordings alone.
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path
import subprocess
import sys

from generate_listening_mp3 import ROOT, SAMPLE_RATE, get_pcm, silence
from generate_30min_listening import tempo_filter

GROUPS = {
    'post': (32, 'Post & Pakete'),
    'chapter8': (113, 'Chapter 8 · Everyday German'),
    'chapter9': (132, 'Chapter 9 · Art & Everyday German'),
}
SPEEDS = (1.0, 0.8, 0.6, 0.4)
RATE_FOLDER = {1.0:'100', 0.8:'80', 0.6:'60', 0.4:'40'}
MIN_SECONDS = 1800.0
OUTPUT = ROOT / 'listening/audio30/speeds'
CATALOG = ROOT / 'listening/30min-bonus-sessions.json'
DEVICE = ROOT / 'listening/30min-bonus-device-cards.json'
# GitHub Pages is near its 1 GB limit; keep these new MP3s in free GitHub Releases.
RELEASE_REPO = 'YagmurKati/german-vocabulary-game'
RELEASE_TAG = 'wortflip-bonus-listening-20261201'
RELEASE_URL = f'https://github.com/{RELEASE_REPO}/releases/download/{RELEASE_TAG}'
FIELDS = ('en', 'de', 'exampleEn', 'example')


def recorded_file(group: str, index: int, example: bool) -> Path:
    return ROOT / 'audio/bonus' / group / f'{"example" if example else "word"}-{index:03d}.mp3'


def read_cards_and_verify() -> dict[str, list[dict]]:
    tracks = json.loads((ROOT / 'audio/tracks.json').read_text(encoding='utf-8'))
    bonus_manifest = tracks.get('bonus_collections', {})
    result = {}
    for group, (count, _) in GROUPS.items():
        rows = json.loads((ROOT / f'data/{group}-cards.json').read_text(encoding='utf-8'))['cards']
        if len(rows) != count:
            raise ValueError(f'{group}: expected {count} published cards, found {len(rows)}')
        for field in FIELDS:
            if any(not isinstance(c.get(field), str) or not c[field].strip() for c in rows):
                raise ValueError(f'{group}: missing or empty {field}')
        for example in (False, True):
            key = f'{group}_{"examples" if example else "words"}'
            entries = bonus_manifest.get(key, [])
            if len(entries) != count:
                raise ValueError(f'{key}: expected {count} source Victoria recordings')
            for i, card in enumerate(rows):
                path = recorded_file(group, i, example)
                expected = path.relative_to(ROOT).as_posix()
                if entries[i].get('file') != expected or entries[i].get('text') != card['example' if example else 'de']:
                    raise ValueError(f'{group} #{i} audio manifest does not match card text')
                if not path.is_file() or path.stat().st_size < 500:
                    raise FileNotFoundError(f'Missing original Victoria clip: {path}')
        result[group] = rows
        print(f'Checked {count} {group} cards and {count*2} original-speed Victoria clips', flush=True)
    return result


def german_pcm(group, index, example, rate, cache):
    key = (index, example, rate)
    if key not in cache:
        src = recorded_file(group, index, example)
        cmd = ['ffmpeg', '-nostdin', '-v', 'error', '-i', str(src)]
        effect = tempo_filter(rate)
        if effect:
            cmd += ['-af', effect]
        cmd += ['-f', 's16le', '-acodec', 'pcm_s16le', '-ar', str(SAMPLE_RATE), '-ac', '1', 'pipe:1']
        raw = subprocess.check_output(cmd)
        if len(raw) < 100:
            raise RuntimeError(f'Failed to decode {src}')
        cache[key] = raw
    return cache[key]


def english_pcm(voice, text, cache):
    if text not in cache:
        cache[text] = get_pcm(voice, text)
    return cache[text]


def parts(group, index, card, rate, voice, de_cache, en_cache):
    return (
        (english_pcm(voice, card['en'].strip(), en_cache), 2.5),
        (german_pcm(group, index, False, rate, de_cache), 0.7),
        (english_pcm(voice, card['exampleEn'].strip(), en_cache), 2.5),
        (german_pcm(group, index, True, rate, de_cache), 1.15),
    )


def seconds_for(parts_list):
    return sum(len(pcm) / (2 * SAMPLE_RATE) + pause for pcm, pause in parts_list)


def plan_sessions(group, cards, voice, de_cache, en_cache):
    """Use each card once in order, then repeat earlier cards if needed to fill 30m.

    Card ranges do not overlap; all four speed variants share the same index list.
    """
    durations = [seconds_for(parts(group, i, c, 1.0, voice, de_cache, en_cache))
                 for i, c in enumerate(cards)]
    plans = []
    cursor = 0
    while cursor < len(cards):
        start = cursor
        indices = []
        length = 0.5
        while cursor < len(cards) and length < MIN_SECONDS:
            indices.append(cursor)
            length += durations[cursor]
            cursor += 1
        last_new = cursor
        repeats = 0
        while length < MIN_SECONDS:
            index = repeats % len(cards)
            indices.append(index)
            length += durations[index]
            repeats += 1
        # When a session has reached >=30m, any remaining new cards start a new one.
        plans.append({'group':group, 'start':start, 'end':last_new,
                      'indices':indices, 'repeats':repeats, 'normal_seconds':length})
    if [i for plan in plans for i in range(plan['start'], plan['end'])] != list(range(len(cards))):
        raise AssertionError('New cards were omitted or duplicated between sessions')
    return plans


def render(group, id_, indices, cards, rate, voice, de_cache, en_cache):
    path = OUTPUT / RATE_FOLDER[rate] / f'{id_}.mp3'
    path.parent.mkdir(parents=True, exist_ok=True)
    cmd = ['ffmpeg', '-nostdin', '-hide_banner', '-loglevel', 'error', '-y',
           '-f', 's16le', '-ar', str(SAMPLE_RATE), '-ac', '1', '-i', 'pipe:0',
           '-vn', '-codec:a', 'libmp3lame', '-b:a', '40k', str(path)]
    process = subprocess.Popen(cmd, stdin=subprocess.PIPE)
    seconds = 0.5
    card_offsets = []
    try:
        assert process.stdin is not None
        process.stdin.write(silence(seconds))
        for n, index in enumerate(indices):
            card_offsets.append(round(seconds, 3))
            for pcm, gap in parts(group, index, cards[index], rate, voice, de_cache, en_cache):
                process.stdin.write(pcm)
                process.stdin.write(silence(gap))
                seconds += len(pcm) / (2 * SAMPLE_RATE) + gap
            if (n + 1) % 40 == 0:
                print(f'  {id_} {RATE_FOLDER[rate]}%: {n+1} cards, {seconds/60:.1f}min', flush=True)
        process.stdin.close()
        code = process.wait()
        if code:
            raise RuntimeError(f'ffmpeg exit code {code}: {path}')
    except BaseException:
        if process.stdin and not process.stdin.closed:
            process.stdin.close()
        process.kill(); process.wait()
        path.unlink(missing_ok=True)
        raise
    if seconds < MIN_SECONDS - 0.1 or path.stat().st_size < 300000:
        raise RuntimeError(f'Generated file invalid: {path} (duration {seconds})')
    return {'file': f'{RELEASE_URL}/{id_}-{RATE_FOLDER[rate]}.mp3', 'seconds': round(seconds, 2),
            'minutes': round(seconds / 60, 1), 'card_offsets': card_offsets}


def verify_outputs():
    obj = json.loads(CATALOG.read_text(encoding='utf-8'))
    assert obj['version'] == 1 and obj['speeds'] == [100, 80, 60, 40]
    sessions = obj['sessions']
    assert sessions and set(s['group'] for s in sessions) == set(GROUPS)
    for group in GROUPS:
        group_sessions = [s for s in sessions if s['group'] == group]
        ordered = [i for s in group_sessions for i in range(s['first_card']-1, s['last_new_card'])]
        assert ordered == list(range(GROUPS[group][0])), f'{group} source card coverage incorrect'
    for session in sessions:
        assert set(session['speeds']) == {'100','80','60','40'}
        for speed, variant in session['speeds'].items():
            expected_url = f'{RELEASE_URL}/{session["id"]}-{speed}.mp3'
            assert variant['file'] == expected_url, variant['file']
            path = OUTPUT / speed / f'{session["id"]}.mp3'
            assert path.is_file() and path.stat().st_size >= 300000, path
            assert len(variant['card_offsets']) == session['cards']
            duration = float(subprocess.check_output(['ffprobe','-v','error',
                '-show_entries','format=duration','-of',
                'default=noprint_wrappers=1:nokey=1',str(path)],text=True))
            assert duration >= MIN_SECONDS - 0.5, (path, duration)
            print(f'Validated {path.relative_to(ROOT)}: {duration / 60:.2f} min',flush=True)
    device = json.loads(DEVICE.read_text(encoding='utf-8'))
    assert set(device['cards']) == set(GROUPS)
    for group, (count, _) in GROUPS.items():
        assert len(device['cards'][group]) == count
    print(f'PASS: {len(sessions)} new sessions × 4 speeds = {len(sessions)*4} uninterrupted MP3s')


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--check', action='store_true', help='Verify generated catalog and MP3 durations')
    args = parser.parse_args()
    if args.check:
        verify_outputs()
        return
    from piper import PiperVoice
    cards_by_group = read_cards_and_verify()
    en_model = ROOT / 'en_US-lessac-medium.onnx'
    if not en_model.is_file():
        raise FileNotFoundError('English Piper en_US-lessac-medium model missing; download it in workflow')
    voice = PiperVoice.load(str(en_model.resolve()))
    all_sessions = []
    for group, (_, title) in GROUPS.items():
        print(f'Planning {group} with real MP3 timings',flush=True)
        cards = cards_by_group[group]
        de_cache, en_cache = {}, {}
        plans = plan_sessions(group, cards, voice, de_cache, en_cache)
        for number, plan in enumerate(plans, 1):
            id_ = f'{group}-{number:02d}'
            session = {
                'id': id_, 'group': group, 'label': f'{title} · session {number}',
                'first_card': plan['start'] + 1, 'last_new_card': plan['end'],
                'cards': len(plan['indices']), 'repeated_cards': plan['repeats'], 'speeds': {},
            }
            for rate in SPEEDS:
                print(f'Rendering {id_} · Victoria {RATE_FOLDER[rate]}%, English 100%', flush=True)
                session['speeds'][RATE_FOLDER[rate]] = render(
                    group, id_, plan['indices'], cards, rate, voice, de_cache, en_cache)
            session.update({'file':session['speeds']['100']['file'],
                            'seconds':session['speeds']['100']['seconds'],
                            'minutes':session['speeds']['100']['minutes']})
            all_sessions.append(session)
        print(f'{group}: {len(plans)} continuous sessions prepared',flush=True)
    catalog = {
        'version': 1,
        'description': 'Bonus decks: original-speed English and pitch-preserving 100/80/60/40% Victoria German; MP3s hosted as public GitHub Release assets to stay under GitHub Pages size limit',
        'speeds': [100,80,60,40], 'english_speed':1.0,
        'german_voice':'Victoria (original recordings for all 277 bonus cards)',
        'hosting':'GitHub Releases (public MP3 assets, not counted in Pages artifact)',
        'release_tag':RELEASE_TAG,
        'sessions':all_sessions,
    }
    CATALOG.write_text(json.dumps(catalog,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    device = {group:[{field:card[field] for field in FIELDS} for card in rows]
              for group,rows in cards_by_group.items()}
    DEVICE.write_text(json.dumps({'version':1,'cards':device},ensure_ascii=False,separators=(',',':'))+'\n',encoding='utf-8')
    verify_outputs()


if __name__ == '__main__':
    main()
