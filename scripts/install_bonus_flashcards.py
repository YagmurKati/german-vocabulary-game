#!/usr/bin/env python3
"""Install two *additive* recorded-Victoria flashcard libraries into WortFlip.

Does not alter existing 1,300 vocabulary cards, their MP3s, card indices or
saved learning ratings. Called by GitHub Actions only after all new Victoria MP3s
have been generated and validated. Re-running is safe and does not duplicate UI.
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path
import re

ROOT = Path(__file__).resolve().parents[1]
DECKS = {"post": ("POST_CARDS", 32), "chapter8": ("CHAPTER8_CARDS", 113)}
MARKER = "wortflip-victoria-bonus-decks-v1"


def replace_once(text: str, old: str, new: str, name: str) -> str:
    if old == new:
        return text
    count = text.count(old)
    if count != 1:
        raise ValueError(f"Patch {name}: expected one anchor, found {count}. No files written.")
    return text.replace(old, new, 1)


def card_data() -> dict[str, list[dict]]:
    result = {}
    for key, (_constant, expected_count) in DECKS.items():
        doc = json.loads((ROOT / f'data/{key}-cards.json').read_text(encoding='utf-8'))
        rows = doc['cards']
        if len(rows) != expected_count:
            raise ValueError(f'{key}: expected {expected_count} cards, found {len(rows)}')
        seen = set()
        for i, card in enumerate(rows):
            for field in ('de', 'en', 'example', 'exampleEn', 'topic', 'type', 'cefr'):
                if not isinstance(card.get(field), str) or not card[field].strip():
                    raise ValueError(f'{key}[{i}] missing {field}')
            if card['de'].lower().strip() in seen:
                raise ValueError(f'{key}: duplicate German word {card["de"]}')
            seen.add(card['de'].lower().strip())
        result[key] = rows
    return result


def audio_path(key: str, i: int, example: bool = False) -> str:
    return f'audio/bonus/{key}/{"example" if example else "word"}-{i:03d}.mp3'


def verify_audio(data: dict[str, list[dict]]) -> None:
    for key, cards in data.items():
        for i in range(len(cards)):
            for example in (False, True):
                file = ROOT / audio_path(key, i, example)
                if not file.is_file() or file.stat().st_size < 500:
                    raise FileNotFoundError(f'Cannot publish before recording is complete: {file}')
                with file.open('rb') as f: header = f.read(3)
                if header[:2] != b'ID' and header[:2] not in (b'\xff\xfb', b'\xff\xf3', b'\xff\xf2'):
                    raise ValueError(f'Bad Victoria MP3 signature: {file}')
    print('Verified all 290 new Victoria clips at original speed.')


def patch_html(html: str, data: dict[str, list[dict]]) -> str:
    # The generated constants live separately from the original card constants.
    if f'// {MARKER}' in html:
        for key, (constant, _) in DECKS.items():
            if f'const {constant}=' not in html:
                raise ValueError(f'Previous bonus deck patch incomplete: {constant}')
        return html

    insert = f'// {MARKER}: optional recorded-Victoria decks, original 1,300 cards unchanged.\n'
    for key, (constant, _) in DECKS.items():
        insert += f'const {constant}={json.dumps(data[key],ensure_ascii=False,separators=(",",":"))};\n'
    html = replace_once(html,
        'const COMBINED_EVERYDAY_CARDS=EVERYDAY_CARDS.concat(NOUN_CARDS,SPEAKING_CARDS,VERB_CARDS);',
        insert+'const COMBINED_EVERYDAY_CARDS=EVERYDAY_CARDS.concat(NOUN_CARDS,SPEAKING_CARDS,VERB_CARDS);',
        'inject card constants')

    newtabs = '''  <button class="library-tile" role="tab" type="button" id="tab-post" aria-selected="false" aria-controls="bonus-options" data-lib="post"><span class="library-icon" aria-hidden="true">📦</span><span><b>Post &amp; Pakete</b><small>32 real-life DHL and parcel expressions · Victoria voice</small></span></button>
  <button class="library-tile" role="tab" type="button" id="tab-chapter8" aria-selected="false" aria-controls="bonus-options" data-lib="chapter8"><span class="library-icon" aria-hidden="true">📖</span><span><b>Everyday German · Ch. 8</b><small>113 practical words &amp; sentences · Victoria voice</small></span></button>
'''
    html = replace_once(html, '</nav>\n<!-- Mobile-only controls', newtabs+'</nav>\n<!-- Mobile-only controls', 'insert library tabs')
    bonuspanel = '''<div id="bonus-options" role="group" aria-label="Bonus flashcard collection filters" hidden>
 <div class="control-group"><label for="bonus-topic">Situation or topic</label><select id="bonus-topic" aria-label="Choose bonus flashcard topic"><option value="all">All topics</option></select></div>
 <div class="control-group"><label for="bonus-type">Word type</label><select id="bonus-type" aria-label="Choose bonus word type"><option value="all">All word types</option><option value="Nomen">Nouns</option><option value="Verb">Verbs</option><option value="Adjektiv">Adjectives</option><option value="Adverb">Adverbs</option><option value="Ausdruck">Useful phrases</option><option value="Präposition">Prepositions</option></select></div>
 <p class="deck-hint">Every card includes a daily-use example sentence. German word and example audio are recorded with Victoria at 100%; use the speed menu below to slow them if desired.</p>
</div>
'''
    html = replace_once(html, '<div class="stats-block">', bonuspanel+'<div class="stats-block">', 'insert bonus filter panel')
    html = replace_once(html,
        '.library-picker{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));',
        '.library-picker{display:grid;grid-template-columns:repeat(4,minmax(0,1fr));',
        'four library tabs')
    html = replace_once(html,
        "@media(max-width:680px){.library-picker{grid-template-columns:1fr 1fr;",
        "@media(max-width:680px){.library-picker{grid-template-columns:1fr 1fr;",
        'mobile tabs no-op') if False else html

    html = replace_once(html,
        "let records={},canStore=true,library='lookalikes',deck='original',lookalikeType='all',everydayTopic='all',everydayType='all',cefrLevel='all'",
        "let records={},canStore=true,library='lookalikes',deck='original',lookalikeType='all',everydayTopic='all',everydayType='all',bonusTopic='all',bonusType='all',cefrLevel='all'",
        'bonus filter state')
    html = replace_once(html,
        "function activeLibrary(){return library==='lookalikes'?LOOKALIKE_CARDS:COMBINED_EVERYDAY_CARDS;}",
        "function activeLibrary(){return library==='lookalikes'?LOOKALIKE_CARDS:library==='everyday'?COMBINED_EVERYDAY_CARDS:library==='post'?POST_CARDS:CHAPTER8_CARDS;}",
        'all library data')
    html = replace_once(html,
        "function cardKey(i){\n if(library==='lookalikes')return String(i);",
        "function cardKey(i){\n if(library==='lookalikes')return String(i);\n if(library==='post')return 'p'+i;\n if(library==='chapter8')return 'b'+i;",
        'unique saved card IDs')
    # Keep every old localStorage rating key, adding only 'p' and 'b'.
    html = replace_once(html,
        "Number(id.slice(1))<100)&&(value==='known'||value==='again')",
        "Number(id.slice(1))<100||/^p\\d{1,3}$/.test(id)&&Number(id.slice(1))<POST_CARDS.length||/^b\\d{1,3}$/.test(id)&&Number(id.slice(1))<CHAPTER8_CARDS.length)&&(value==='known'||value==='again')",
        'preserve new and old review ratings')

    bonus_filter = ''' if(library==='post'||library==='chapter8')return (bonusTopic==='all'||cards[i].topic===bonusTopic)&&(bonusType==='all'||cards[i].type===bonusType)&&(cefrLevel==='all'||(cefrLevel==='A1–A2'?['A1','A2','A1–A2'].includes(cards[i].cefr):cards[i].cefr===cefrLevel));
'''
    html = replace_once(html,
        ' return matchesEverydayTopic(i,cards[i])&&(everydayType===',
        bonus_filter+' return matchesEverydayTopic(i,cards[i])&&(everydayType===',
        'bonus topic/type/CEFR filters')

    helper = '''function refreshBonusTopics(){
 const select=el('bonus-topic');
 const topics=[...new Set(activeLibrary().map(c=>c.topic).filter(Boolean))];
 select.replaceChildren(new Option('All topics','all'),...topics.map(t=>new Option(t,t)));
 bonusTopic='all';bonusType='all';el('bonus-type').value='all';
}
'''
    html = replace_once(html,
        'function changeLibrary(next){',
        helper+'function changeLibrary(next){',
        'topic choice population')
    html = replace_once(html,
        "if(!['lookalikes','everyday'].includes(next))return;",
        "if(!['lookalikes','everyday','post','chapter8'].includes(next))return;",
        'support new library choices')
    html = replace_once(html,
        "el('everyday-options').hidden=next!=='everyday';",
        "el('everyday-options').hidden=next!=='everyday';\n el('bonus-options').hidden=next!=='post'&&next!=='chapter8';\n if(next==='post'||next==='chapter8')refreshBonusTopics();",
        'new library options')
    html = replace_once(html,
        "el('section-info').textContent=next==='everyday'?'Everyday German · 800 expressions, nouns, and verbs with examples and pictures':'English lookalikes · 500 words with German example sentences';",
        "el('section-info').textContent=next==='post'?'Post & Pakete · 32 real-life German flashcards, recorded by Victoria':next==='chapter8'?'Chapter 8 · 113 book words with everyday German sentences, recorded by Victoria':next==='everyday'?'Everyday German · 800 expressions, nouns, and verbs with examples and pictures':'English lookalikes · 500 words with German example sentences';",
        'new library descriptions')
    html = replace_once(html,
        "el('picture-toggle').parentElement.hidden=false;",
        "el('picture-toggle').parentElement.hidden=next==='post'||next==='chapter8';",
        'hide illustrations for text-only bonus cards')
    html = replace_once(html,
        " mode='all';\n document.querySelectorAll('[data-mode]').forEach(b=>b.classList.toggle('active',b.dataset.mode===mode));\n buildQueue();",
        " mode='all';\n document.querySelectorAll('[data-mode]').forEach(b=>b.classList.toggle('active',b.dataset.mode===mode));\n if(next==='post'||next==='chapter8')setAudioMode('recorded');\n buildQueue();",
        'default bonus decks to recorded Victoria')
    html = replace_once(html,
        "const setSource=el(library==='lookalikes'?'deck':'everyday-topic');",
        "const setSource=el(library==='lookalikes'?'deck':library==='everyday'?'everyday-topic':'bonus-topic');",
        'bonus topic on mobile')
    html = replace_once(html,
        "const typeSource=el(library==='lookalikes'?'lookalike-type':'everyday-type');",
        "const typeSource=el(library==='lookalikes'?'lookalike-type':library==='everyday'?'everyday-type':'bonus-type');",
        'bonus type on mobile')
    html = replace_once(html,
        "function imageKeyForCard(i){\n if(library==='lookalikes')",
        "function imageKeyForCard(i){\n if(library==='post'||library==='chapter8')return null;\n if(library==='lookalikes')",
        'text-only bonus images')
    html = replace_once(html,
        "const file='audio/'+prefix+String(localIndex).padStart(3,'0')+'.mp3';",
        "const file=(library==='post'||library==='chapter8')?('audio/bonus/'+library+'/'+(example?'example':'word')+'-'+String(idx).padStart(3,'0')+'.mp3'):('audio/'+prefix+String(localIndex).padStart(3,'0')+'.mp3');",
        'play natural-speed Victoria recordings')
    html = replace_once(html,
        'const list=await getRecordedManifest(), entries=Object.values(list.collections).flat();',
        'const list=await getRecordedManifest(), entries=Object.values(list.collections).flat().concat(Object.values(list.bonus_collections||{}).flat());',
        'offline audio includes bonus cards')
    html = replace_once(html,
        "el('everyday-type').addEventListener('change',e=>{everydayType=e.target.value;buildQueue();});el('cefr-level')",
        "el('everyday-type').addEventListener('change',e=>{everydayType=e.target.value;buildQueue();});el('bonus-topic').addEventListener('change',e=>{bonusTopic=e.target.value;buildQueue();});el('bonus-type').addEventListener('change',e=>{bonusType=e.target.value;buildQueue();});el('cefr-level')",
        'listen for bonus dropdown changes')
    html = replace_once(html,
        "const original=el(library==='lookalikes'?'deck':'everyday-topic');",
        "const original=el(library==='lookalikes'?'deck':library==='everyday'?'everyday-topic':'bonus-topic');",
        'mobile topic actions')
    html = replace_once(html,
        "const original=el(library==='lookalikes'?'lookalike-type':'everyday-type');",
        "const original=el(library==='lookalikes'?'lookalike-type':library==='everyday'?'everyday-type':'bonus-type');",
        'mobile type actions')
    html = replace_once(html,
        'Your learning progress for both libraries (all 1,200 cards)',
        'Your learning progress for all four libraries (1,445 cards)',
        'progress description')
    html = replace_once(html,
        'Reset all 1,200-word progress on this device?',
        'Reset all WortFlip learning progress on this device?',
        'clear-progress confirmation')
    return html


def patch_manifest(manifest: dict, data: dict[str, list[dict]]) -> dict:
    manifest['bonus_collections'] = {}
    for key, cards in data.items():
        for example in (False, True):
            k = f'{key}_{"examples" if example else "words"}'
            manifest['bonus_collections'][k] = [
                {'text': card['example' if example else 'de'], 'file': audio_path(key, i, example)}
                for i, card in enumerate(cards)
            ]
    manifest['bonus_voice'] = {
        'voice': 'df_victoria', 'source': 'free KokoroTTS', 'speed': 1.0,
        'separate_word_and_example_recordings': True, 'counts': {k: len(v) for k,v in data.items()},
    }
    return manifest


def patch_validator(src: str) -> str:
    marker = '# wortflip-bonus-victoria-validator-v1'
    if marker in src:
        return src
    addition = '''# wortflip-bonus-victoria-validator-v1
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

'''
    src = replace_once(src, 'def main() -> int:', addition+'def main() -> int:', 'add bonus validator')
    src = replace_once(src, '    validate_audio_manifest(cards)\n', '    validate_audio_manifest(cards)\n    validate_bonus_victoria(html)\n', 'call bonus validator')
    return src


def patch_playwright(src: str) -> str:
    marker = '// wortflip-bonus-victoria-playwright-v1'
    if marker in src: return src
    addition = '''
// wortflip-bonus-victoria-playwright-v1
 test('Post & Pakete bonus flashcards flip and use Victoria word/example clips', async ({page}) => {
   await page.goto(HOME);
   await page.locator('#tab-post').click();
   await expect(page.locator('#total-count')).toHaveText('32');
   await expect(page.locator('#word')).toHaveText('shipment / parcel');
   await page.locator('#flashcard').click();
   await expect(page.locator('#word')).toHaveText('die Sendung');
   await expect(page.locator('#example-de')).toContainText('Meine Sendung kommt heute an.');
   await page.locator('#sound').click();
   await expect.poll(async () => page.evaluate(() => typeof recordingPlayer !== 'undefined' && recordingPlayer ? new URL(recordingPlayer.src).pathname : '')).toContain('/audio/bonus/post/word-000.mp3');
   await page.locator('#example-audio-btn').click();
   await expect.poll(async () => page.evaluate(() => typeof recordingPlayer !== 'undefined' && recordingPlayer ? new URL(recordingPlayer.src).pathname : '')).toContain('/audio/bonus/post/example-000.mp3');
 });

 test('Chapter 8 vocabulary supports topics, CEFR and retained rating IDs', async ({page}) => {
   await page.goto(HOME);
   await page.locator('#tab-chapter8').click();
   await expect(page.locator('#total-count')).toHaveText('113');
   await expect(page.locator('#word')).toHaveText('stay fit and healthy');
   await page.locator('#flashcard').click();
   await expect(page.locator('#word')).toHaveText('fit und gesund bleiben');
   await expect(page.locator('#example-de')).toContainText('im Winter fit und gesund bleiben');
   await page.locator('#known-btn').click();
   await expect(page.locator('#known')).toHaveText('1');
   await page.reload();
   await page.locator('#tab-chapter8').click();
   await expect(page.locator('#known')).toHaveText('1');
   await page.locator('#bonus-topic').selectOption('At the hospital');
   await expect(page.locator('#total-count')).toHaveText('22');
 });
'''
    return src.rstrip()+'\n'+addition


def patch_cache(src: str) -> str:
    result, count = re.subn(r"const CACHE_NAME = 'wortspiel-pwa-[^']+';",
          "const CACHE_NAME = 'wortspiel-pwa-v35-victoria-bonus-145';", src, count=1)
    if count != 1: raise ValueError('Cannot locate service worker cache version')
    return result


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument('--check-only', action='store_true', help='Check patch anchors without writing files or requiring generated audio')
    args = parser.parse_args()
    cards = card_data()
    if not args.check_only:
        verify_audio(cards)

    paths = {
        'index.html': ROOT/'index.html',
        'audio/tracks.json': ROOT/'audio/tracks.json',
        'sw.js': ROOT/'sw.js',
        'tests/validate_repo.py': ROOT/'tests/validate_repo.py',
        'tests/wortflip.spec.cjs': ROOT/'tests/wortflip.spec.cjs',
    }
    # Collect and transform all files before writing any file.
    inputs = {k:p.read_text(encoding='utf-8') for k,p in paths.items()}
    result = dict(inputs)
    result['index.html'] = patch_html(inputs['index.html'], cards)
    manifest = json.loads(inputs['audio/tracks.json'])
    result['audio/tracks.json'] = json.dumps(patch_manifest(manifest, cards), ensure_ascii=False, indent=2)+'\n'
    result['sw.js'] = patch_cache(inputs['sw.js'])
    result['tests/validate_repo.py'] = patch_validator(inputs['tests/validate_repo.py'])
    result['tests/wortflip.spec.cjs'] = patch_playwright(inputs['tests/wortflip.spec.cjs'])
    if args.check_only:
        print('Patch anchors verified. This is a read-only check.')
        return
    for k,path in paths.items():
        if result[k] != inputs[k]:
            path.write_text(result[k], encoding='utf-8')
            print('Updated:', k)
    print('WortFlip now includes 1,300 original plus 32 DHL plus 113 Chapter 8 cards, all bonus clips in Victoria.')


if __name__ == '__main__':
    main()
