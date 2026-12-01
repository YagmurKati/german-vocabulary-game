#!/usr/bin/env python3
"""Add Chapter 9 to existing WortFlip without modifying original or earlier bonus cards.

Modes:
    generate --start 0 --end 66 --output chapter9-batch/...
    install [--check-only]

The Kokoro/df_victoria engine from generate_missing_victoria.py is used at
normal speed. Installing is permitted only after all 264 MP3s are present.
Do not run the old 'prepare_listening.py' after this installer: it targets a
previous version and is not required for Chapter 9.
"""
from __future__ import annotations

import argparse
import json
import re
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
NAME = 'chapter9'
CONSTANT = 'CHAPTER9_CARDS'
MARKER = 'wortflip-chapter9-victoria-v1'
DATA = ROOT / 'data/chapter9-cards.json'


def cards() -> list[dict[str, Any]]:
    doc = json.loads(DATA.read_text(encoding='utf-8'))
    rows = doc['cards']
    if len(rows) != 132:
        raise ValueError(f'Chapter 9 must contain exactly 132 curated cards, not {len(rows)}')
    names = set()
    for i, card in enumerate(rows):
        for field in ('de','en','example','exampleEn','topic','cefr','type','source'):
            if not isinstance(card.get(field), str) or not card[field].strip():
                raise ValueError(f'Chapter 9 [{i}] missing {field}')
        if card['cefr'] not in ('A1–A2','B1','B2','C1'):
            raise ValueError(f'Chapter 9 [{i}] invalid level: {card["cefr"]}')
        low=card['de'].casefold().strip()
        if low in names: raise ValueError(f'Duplicate Chapter 9 German entry: {low}')
        names.add(low)
    return rows


def path_for(index: int, example: bool) -> str:
    return f'audio/bonus/chapter9/{"example" if example else "word"}-{index:03d}.mp3'


def good_mp3(p: Path) -> bool:
    if not p.is_file() or p.stat().st_size < 500: return False
    head=p.read_bytes()[:3]
    return head.startswith(b'ID3') or head.startswith((b'\xff\xfb',b'\xff\xf3',b'\xff\xf2'))


def generate(start: int, end: int, output: Path) -> None:
    entries=cards()
    if not 0 <= start < end <= len(entries):
        raise ValueError(f'Invalid batch {start}:{end}')
    # The free Victoria TTS server is launched by the workflow, not here.
    from generate_missing_victoria import synthesize
    output.mkdir(parents=True,exist_ok=True)
    n=0
    for i in range(start,end):
        for field,prefix in (('de','word'),('example','example')):
            filename=f'{prefix}-{i:03d}.mp3'
            dest=output/filename
            if good_mp3(dest):
                n+=1; continue
            buf=synthesize(entries[i][field].strip())
            temp=dest.with_suffix('.mp3.part')
            temp.write_bytes(buf)
            temp.replace(dest)
            if not good_mp3(dest):raise ValueError(f'Generated MP3 is broken: {dest}')
            n+=1
        if (i-start+1)%10==0 or i+1==end:
            print(f'Victoria normal speed: {i+1}/{end} cards, {n} MP3s in batch',flush=True)
    assert n==(end-start)*2


def replace_once(src: str, old: str, new: str, label: str) -> str:
    k=src.count(old)
    if k!=1: raise ValueError(f'{label}: required exactly one matching anchor, found {k}; file not modified')
    return src.replace(old,new,1)


def patch_html(html: str, rows: list[dict[str, Any]]) -> str:
    if MARKER in html:
        if f'const {CONSTANT}=' not in html or 'id="tab-chapter9"' not in html:
            raise ValueError('Detected incomplete pre-existing Chapter 9 installation')
        return html
    # Require previous 145-card upgrade to be installed; it already provides
    # separate bonus filters, saved progress, and Victoria playback.
    if not all(token in html for token in ('const POST_CARDS=', 'const CHAPTER8_CARDS=',
                                           'id="bonus-options"', 'id="tab-post"')):
        raise ValueError('Please install the previous Chapter 8 + DHL Victoria upgrade first')
    constant=f'// {MARKER}: additive Chapter 9 library; all older card IDs unchanged.\nconst {CONSTANT}='+json.dumps(rows,ensure_ascii=False,separators=(',',':'))+';\n'
    html=replace_once(html,'const COMBINED_EVERYDAY_CARDS=EVERYDAY_CARDS.concat(NOUN_CARDS,SPEAKING_CARDS,VERB_CARDS);',
        constant+'const COMBINED_EVERYDAY_CARDS=EVERYDAY_CARDS.concat(NOUN_CARDS,SPEAKING_CARDS,VERB_CARDS);','inject Chapter 9 data')
    tab='  <button class="library-tile" role="tab" type="button" id="tab-chapter9" aria-selected="false" aria-controls="bonus-options" data-lib="chapter9"><span class="library-icon" aria-hidden="true">🎨</span><span><b>Everyday German · Ch. 9</b><small>132 art &amp; everyday expressions · Victoria voice</small></span></button>\n'
    html=replace_once(html,'</nav>\n<!-- Mobile-only controls',tab+'</nav>\n<!-- Mobile-only controls','inject fifth tab')
    html=replace_once(html,'.library-picker{display:grid;grid-template-columns:repeat(4,minmax(0,1fr));',
           '.library-picker{display:grid;grid-template-columns:repeat(5,minmax(0,1fr));','five desktop tabs')
    # Existing device voice and 4 speeds are shared; no new widgets are needed.
    html=replace_once(html,
        "function activeLibrary(){return library==='lookalikes'?LOOKALIKE_CARDS:library==='everyday'?COMBINED_EVERYDAY_CARDS:library==='post'?POST_CARDS:CHAPTER8_CARDS;}",
        "function activeLibrary(){return library==='lookalikes'?LOOKALIKE_CARDS:library==='everyday'?COMBINED_EVERYDAY_CARDS:library==='post'?POST_CARDS:library==='chapter8'?CHAPTER8_CARDS:CHAPTER9_CARDS;}",
        'Chapter 9 library lookup')
    html=replace_once(html,
        " if(library==='chapter8')return 'b'+i;",
        " if(library==='chapter8')return 'b'+i;\n if(library==='chapter9')return 'k'+i;",
        'stable saved progress keys')
    html=replace_once(html,
        "||/^b\\d{1,3}$/.test(id)&&Number(id.slice(1))<CHAPTER8_CARDS.length)",
        "||/^b\\d{1,3}$/.test(id)&&Number(id.slice(1))<CHAPTER8_CARDS.length||/^k\\d{1,3}$/.test(id)&&Number(id.slice(1))<CHAPTER9_CARDS.length)",
        'restore Chapter 9 progress')
    # These are all bonus decks and need the same CEFR, picture, recorded MP3 rules.
    old="library==='post'||library==='chapter8'"
    if html.count(old) not in (2,3):
        raise ValueError(f'Unexpected bonus branch count: {html.count(old)}')
    html=html.replace(old,"(library==='post'||library==='chapter8'||library==='chapter9')")
    html=replace_once(html,
        "if(!['lookalikes','everyday','post','chapter8'].includes(next))return;",
        "if(!['lookalikes','everyday','post','chapter8','chapter9'].includes(next))return;",
        'enable Chapter 9 tab')
    html=replace_once(html,
        "el('bonus-options').hidden=next!=='post'&&next!=='chapter8';",
        "el('bonus-options').hidden=next!=='post'&&next!=='chapter8'&&next!=='chapter9';",
        'show shared bonus filters')
    if html.count("next==='post'||next==='chapter8'") not in (2,3):
        raise ValueError('Unexpected bonus setup branch count')
    html=html.replace("next==='post'||next==='chapter8'", "(next==='post'||next==='chapter8'||next==='chapter9')")
    html=replace_once(html,
        "el('picture-toggle').parentElement.hidden=(next==='post'||next==='chapter8');",
        "el('picture-toggle').parentElement.hidden=(next==='post'||next==='chapter8'||next==='chapter9');",
        'hide book picture control') if "el('picture-toggle').parentElement.hidden=(next==='post'||next==='chapter8');" in html else html
    # Add this branch without removing the existing descriptions.
    html=replace_once(html,
        "el('section-info').textContent=next==='post'?'Post & Pakete",
        "el('section-info').textContent=next==='chapter9'?'Chapter 9 · 132 book and homework expressions with Victoria audio':next==='post'?'Post & Pakete",
        'Chapter 9 description')
    html=replace_once(html,
        'Your learning progress for all four libraries (1,445 cards)',
        'Your learning progress for all five libraries (1,577 cards)',
        'learning progress information')
    return html


def patch_manifest(raw: dict, rows: list[dict[str, Any]]) -> dict:
    bonus=raw.setdefault('bonus_collections',{})
    if not ('post_words' in bonus and 'chapter8_words' in bonus):
        raise ValueError('Previous DHL and Chapter 8 Victoria manifest entries missing')
    for example in (False,True):
        key=f'chapter9_{"examples" if example else "words"}'
        bonus[key]=[{'text':card['example' if example else 'de'],'file':path_for(i,example)}
                    for i,card in enumerate(rows)]
    info=raw.setdefault('bonus_voice',{})
    counts=info.setdefault('counts',{})
    counts['chapter9']=len(rows)
    return raw


def patch_validator(src: str) -> str:
    marker='# wortflip-chapter9-validator-v1'
    if marker in src: return src
    add='''# wortflip-chapter9-validator-v1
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

'''
    src=replace_once(src,'def main() -> int:',add+'def main() -> int:','insert Chapter 9 CI validator')
    src=replace_once(src,'    validate_bonus_victoria(html)\n','    validate_bonus_victoria(html)\n    validate_chapter9_victoria(html)\n','call Chapter 9 CI validator')
    return src


def patch_playwright(src: str, rows: list[dict[str, Any]]) -> str:
    if '// wortflip-chapter9-playwright-v1' in src:return src
    example=rows[0]['example']
    title=rows[0]['en']
    de=rows[0]['de']
    add=f'''\n// wortflip-chapter9-playwright-v1
 test('Chapter 9 art and everyday expressions flip, filter, save, and play Victoria', async ({{page}}) => {{
   await page.goto(HOME);
   await page.locator('#tab-chapter9').click();
   await expect(page.locator('#total-count')).toHaveText('132');
   await expect(page.locator('#word')).toHaveText({json.dumps(title,ensure_ascii=False)});
   await page.locator('#flashcard').click();
   await expect(page.locator('#word')).toHaveText({json.dumps(de,ensure_ascii=False)});
   await expect(page.locator('#example-de')).toHaveText({json.dumps(example,ensure_ascii=False)});
   await page.locator('#sound').click();
   await expect.poll(async () => page.evaluate(() => typeof recordingPlayer !== 'undefined' && recordingPlayer ? new URL(recordingPlayer.src).pathname : '')).toContain('/audio/bonus/chapter9/word-000.mp3');
   await page.locator('#example-audio-btn').click();
   await expect.poll(async () => page.evaluate(() => typeof recordingPlayer !== 'undefined' && recordingPlayer ? new URL(recordingPlayer.src).pathname : '')).toContain('/audio/bonus/chapter9/example-000.mp3');
   await page.locator('#known-btn').click();
   await expect(page.locator('#known')).toHaveText('1');
   await page.reload();
   await page.locator('#tab-chapter9').click();
   await expect(page.locator('#known')).toHaveText('1');
   await page.locator('#bonus-topic').selectOption('Homework: asking politely');
   await expect(page.locator('#total-count')).toHaveText('4');
 }});
'''
    return src.rstrip()+'\n'+add


def patch_cache(src: str) -> str:
    src,n=re.subn(r"const CACHE_NAME = 'wortspiel-pwa-[^']+';",
        "const CACHE_NAME = 'wortspiel-pwa-v36-victoria-chapter9';",src,count=1)
    if n!=1: raise ValueError('Could not update PWA cache name')
    return src


def install(check_only: bool) -> None:
    rows=cards()
    if not check_only:
        for i in range(len(rows)):
            for example in (False,True):
                p=ROOT/path_for(i,example)
                if not good_mp3(p):
                    raise FileNotFoundError(f'Install aborted: missing/corrupt Victoria MP3: {p}')
    paths={k:ROOT/k for k in ('index.html','audio/tracks.json','sw.js',
                            'tests/validate_repo.py','tests/wortflip.spec.cjs')}
    # Transactional transformation: do not modify any file until all anchors pass.
    original={key:p.read_text(encoding='utf-8') for key,p in paths.items()}
    result=dict(original)
    result['index.html']=patch_html(original['index.html'],rows)
    manifest=json.loads(original['audio/tracks.json'])
    result['audio/tracks.json']=json.dumps(patch_manifest(manifest,rows),ensure_ascii=False,indent=2)+'\n'
    result['sw.js']=patch_cache(original['sw.js'])
    result['tests/validate_repo.py']=patch_validator(original['tests/validate_repo.py'])
    result['tests/wortflip.spec.cjs']=patch_playwright(original['tests/wortflip.spec.cjs'],rows)
    if check_only:
        print('Chapter 9 patch anchor check passed; no original files changed.')
        return
    for key,p in paths.items():
        if result[key]!=original[key]:
            p.write_text(result[key],encoding='utf-8')
            print('Updated:',key)
    print(f'Installed {len(rows)} Chapter 9 flashcards and validated 264 Victoria recordings.')


def main() -> None:
    p=argparse.ArgumentParser()
    sub=p.add_subparsers(dest='mode',required=True)
    gen=sub.add_parser('generate')
    gen.add_argument('--start',type=int,required=True)
    gen.add_argument('--end',type=int,required=True)
    gen.add_argument('--output',type=Path,required=True)
    inst=sub.add_parser('install')
    inst.add_argument('--check-only',action='store_true')
    args=p.parse_args()
    if args.mode=='generate':generate(args.start,args.end,args.output)
    else:install(args.check_only)

if __name__=='__main__':main()
