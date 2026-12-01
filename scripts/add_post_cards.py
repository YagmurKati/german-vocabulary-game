#!/usr/bin/env python3
"""Add 32 Post & Pakete bonus flashcards without altering the recorded 1300 cards.

Designed to run in GitHub Actions after uploading data/post-cards.json.
Idempotent: running twice updates the embedded bonus data, never duplicates UI.
"""
from __future__ import annotations

import json
from pathlib import Path
import re

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / 'data/post-cards.json'
INDEX = ROOT / 'index.html'
VALIDATOR = ROOT / 'tests/validate_repo.py'
TESTS = ROOT / 'tests/wortflip.spec.cjs'
SW = ROOT / 'sw.js'


def replace_once(text: str, old: str, new: str, what: str) -> str:
    if old == new:
        return text
    if new in text:
        return text
    n = text.count(old)
    if n != 1:
        raise ValueError(f'{what}: expected exactly one original anchor, found {n}')
    return text.replace(old, new, 1)


def insert_once(text: str, anchor: str, addition: str, marker: str) -> str:
    if marker in text:
        return text
    if text.count(anchor) != 1:
        raise ValueError(f'Missing/ambiguous insertion point for {marker}: {text.count(anchor)} matches')
    return text.replace(anchor, addition + anchor, 1)


def process_index(text: str, cards: list[dict]) -> str:
    assert len(cards) == 32
    compact = json.dumps(cards, ensure_ascii=False, separators=(',', ':'))
    # The five original arrays and the listening/audio manifest are unchanged.
    bonus = 'const POST_CARDS=' + compact + '; // wortflip-post-data-v1'
    data_anchor = 'const COMBINED_EVERYDAY_CARDS=EVERYDAY_CARDS.concat(NOUN_CARDS,SPEAKING_CARDS,VERB_CARDS);'
    if 'wortflip-post-data-v1' in text:
        text, count = re.subn(r'^const POST_CARDS=.*?; // wortflip-post-data-v1$',
                              lambda _: bonus, text, count=1, flags=re.MULTILINE)
        if count != 1:
            raise ValueError('Could not update existing Post & Pakete data safely')
    else:
        text = replace_once(text, data_anchor, data_anchor + '\n' + bonus,
                            'Insert separate bonus vocabulary')

    css = '''<style id="wortflip-post-style-v1">
/* Post & Pakete is an optional third library. Keep the two legacy libraries intact. */
.library-picker{grid-template-columns:repeat(3,minmax(0,1fr))}
@media(max-width:680px){
 .library-picker{grid-template-columns:repeat(2,minmax(0,1fr))}
 .library-tile[data-lib="post"]{grid-column:span 2;display:flex;flex-direction:row;align-items:center;min-height:70px}
}
</style>
'''
    text = insert_once(text, '</head>', css, 'wortflip-post-style-v1')
    tab = '''  <button class="library-tile" role="tab" type="button" id="tab-post" aria-selected="false" aria-controls="post-options" data-lib="post"><span class="library-icon" aria-hidden="true">📦</span><span><b>Post &amp; Pakete</b><small>32 useful words for deliveries, collection &amp; returns</small></span></button>
'''
    text = insert_once(text, '</nav>\n<!-- Mobile-only controls', tab,
                       'id="tab-post"')
    options = '''  <div id="post-options" role="tabpanel" aria-labelledby="tab-post" hidden>
    <div class="control-group"><label for="post-topic">Post &amp; Packages · Situation</label>
      <select id="post-topic" aria-label="Post and packages topic">
        <option value="all">All 32 practical cards</option>
        <option value="Tracking &amp; status">Tracking &amp; status · 8</option>
        <option value="Delivery &amp; notifications">Delivery &amp; notifications · 8</option>
        <option value="Pickup &amp; redirection">Pickup &amp; redirection · 8</option>
        <option value="Sending &amp; returns">Sending &amp; returns · 8</option>
      </select>
    </div>
    <div class="control-group"><label for="post-type">Word or phrase</label>
      <select id="post-type" aria-label="Post and packages card type">
        <option value="all">All words and expressions</option>
        <option value="Nomen">Nouns</option>
        <option value="Ausdruck">Useful expressions</option>
      </select>
    </div>
    <p class="deck-hint">Everyday German for tracking a parcel, receiving deliveries, using a Packstation and returning an order. Grouped from common DHL-style notifications rather than copying all website menus.</p>
    <p class="deck-hint">Audio: these 32 bonus flashcards currently use your phone or computer's German voice (at your selected speed). The original 1,300 recorded cards and long listening sessions are unchanged.</p>
  </div>
'''
    text = insert_once(text, '  <div id="everyday-options"', options,
                       'id="post-options"')

    text = replace_once(text,
        "let records={},canStore=true,library='lookalikes',deck='original',lookalikeType='all',everydayTopic='all',everydayType='all',cefrLevel='all',mode='all',queue=[],cursor=0,flipped=false;",
        "let records={},canStore=true,library='lookalikes',deck='original',lookalikeType='all',everydayTopic='all',everydayType='all',postTopic='all',postType='all',cefrLevel='all',mode='all',queue=[],cursor=0,flipped=false;",
        'Separate post filters')
    text = replace_once(text,
        "function activeLibrary(){return library==='lookalikes'?LOOKALIKE_CARDS:COMBINED_EVERYDAY_CARDS;}",
        "function activeLibrary(){return library==='lookalikes'?LOOKALIKE_CARDS:(library==='post'?POST_CARDS:COMBINED_EVERYDAY_CARDS);}",
        'Bonus library lookup')
    text = replace_once(text,
        "function cardKey(i){\n if(library==='lookalikes')return String(i);",
        "function cardKey(i){\n if(library==='post')return 'p'+i; // independent IDs preserve existing ratings\n if(library==='lookalikes')return String(i);",
        'Independent post progress keys')
    text = replace_once(text,
        "function selectedIds(){const cards=activeLibrary();return cards.map((_,i)=>i).filter(i=>{\n if(library==='lookalikes')",
        "function selectedIds(){const cards=activeLibrary();return cards.map((_,i)=>i).filter(i=>{\n if(library==='post')return (postTopic==='all'||cards[i].topic===postTopic)&&(postType==='all'||cards[i].type===postType)&&(cefrLevel==='all'||cards[i].cefr===cefrLevel);\n if(library==='lookalikes')",
        'Post topic, type and CEFR filtering')
    text = replace_once(text,
        "if(!['lookalikes','everyday'].includes(next))return;",
        "if(!['lookalikes','everyday','post'].includes(next))return;",
        'Allow third library')
    text = replace_once(text,
        "el('everyday-options').hidden=next!=='everyday';",
        "el('everyday-options').hidden=next!=='everyday';\n  el('post-options').hidden=next!=='post';",
        'Show/hide post filters')
    text = replace_once(text,
        "el('section-info').textContent=next==='everyday'?'Everyday German · 800 expressions, nouns, and verbs with examples and pictures':'English lookalikes · 500 words with German example sentences';",
        "el('section-info').textContent=next==='post'?'Post & Pakete · 32 practical words and expressions with examples, grouped into four situations':(next==='everyday'?'Everyday German · 800 expressions, nouns, and verbs with examples and pictures':'English lookalikes · 500 words with German example sentences');",
        'Study header label')
    text = replace_once(text,
        "el('picture-toggle').parentElement.hidden=false;",
        "el('picture-toggle').parentElement.hidden=next==='post'; // no pictures for bonus cards",
        'Hide unavailable images for Post cards')
    text = replace_once(text,
        "const setSource=el(library==='lookalikes'?'deck':'everyday-topic');\n const typeSource=el(library==='lookalikes'?'lookalike-type':'everyday-type');",
        "const setSource=el(library==='lookalikes'?'deck':library==='post'?'post-topic':'everyday-topic');\n const typeSource=el(library==='lookalikes'?'lookalike-type':library==='post'?'post-type':'everyday-type');",
        'Mobile bonus filters')
    text = replace_once(text,
        "function imageKeyForCard(i){\n if(library==='lookalikes')",
        "function imageKeyForCard(i){\n if(library==='post')return null; // bonus cards are text-first, no missing WebP\n if(library==='lookalikes')",
        'No missing bonus images')
    text = replace_once(text,
        "function canPlayRecording(){return queue.length>0&&cursor<queue.length;}",
        "function canPlayRecording(){return library!=='post'&&queue.length>0&&cursor<queue.length;} // bonus cards use device TTS",
        'Device voice fallback for new cards')
    text = replace_once(text,
        "Number(id.slice(1))<100)&&(value==='known'||value==='again')",
        "Number(id.slice(1))<100||/^p\\d{1,2}$/.test(id)&&Number(id.slice(1))<POST_CARDS.length)&&(value==='known'||value==='again')",
        'Persist bonus progress and restore backups')
    text = replace_once(text,
        "el('everyday-type').addEventListener('change',e=>{everydayType=e.target.value;buildQueue();});el('cefr-level')",
        "el('everyday-type').addEventListener('change',e=>{everydayType=e.target.value;buildQueue();});el('post-topic').addEventListener('change',e=>{postTopic=e.target.value;buildQueue();});el('post-type').addEventListener('change',e=>{postType=e.target.value;buildQueue();});el('cefr-level')",
        'Wire Post topic and word filters')
    text = replace_once(text,
        "const original=el(library==='lookalikes'?'deck':'everyday-topic');",
        "const original=el(library==='lookalikes'?'deck':library==='post'?'post-topic':'everyday-topic');",
        'Mobile Post topics event')
    text = replace_once(text,
        "const original=el(library==='lookalikes'?'lookalike-type':'everyday-type');",
        "const original=el(library==='lookalikes'?'lookalike-type':library==='post'?'post-type':'everyday-type');",
        'Mobile Post types event')
    text = replace_once(text,
        "Reset all 1,200-word progress on this device?",
        "Reset all WortFlip learning progress on this device?",
        'Accurate progress reset warning')
    text = replace_once(text,
        'Your learning progress for both libraries (all 1,200 cards)',
        'Your learning progress for all three libraries (1,332 cards)',
        'Accurate saved progress description')
    text = replace_once(text,
        "{app:'WortFlip 1300',version:1,exportedAt:",
        "{app:'WortFlip 1332',version:1,exportedAt:",
        'Accurate exported progress metadata')
    return text


VALIDATOR_EXTRA = '''\n\ndef validate_post_cards(html: str, originals: dict[str, list[dict]]) -> None:
    """Bonus flashcards require no new MP3s/illustrations; existing 1300 remain fixed."""
    doc = read_json(ROOT / "data/post-cards.json")
    bonus = js_json_constant(html, "POST_CARDS")
    if not isinstance(doc, dict) or not isinstance(doc.get("cards"), list):
        error("data/post-cards.json is missing/malformed")
        return
    expect(doc.get("version") == 1, "Post & Pakete dataset version must be 1")
    expect(isinstance(bonus, list), "POST_CARDS must be an embedded JSON array")
    if not isinstance(bonus, list):
        return
    expect(bonus == doc["cards"], "Embedded POST_CARDS differs from data/post-cards.json; rerun the Add Post workflow")
    expect(len(bonus) == 32, f"Post & Pakete must contain 32 cards (got {len(bonus)})")
    existing = {c["de"].strip().casefold() for group in originals.values() for c in group}
    seen: set[str] = set()
    topics = {"Tracking & status", "Delivery & notifications", "Pickup & redirection", "Sending & returns"}
    topic_counts: Counter = Counter()
    for i, card in enumerate(bonus):
        if not isinstance(card, dict):
            error(f"POST_CARDS[{i}] must be an object")
            continue
        for k in ("en", "de", "example", "exampleEn", "topic", "type", "cefr"):
            expect(isinstance(card.get(k), str) and bool(card[k].strip()), f"POST_CARDS[{i}] missing {k}")
        if not isinstance(card.get("de"), str):
            continue
        key = card["de"].strip().casefold()
        expect(key not in seen, f"Duplicate Post flashcard {card['de']}")
        expect(key not in existing, f"Post flashcard duplicates an existing WortFlip card: {card['de']}")
        seen.add(key)
        expect(card.get("cefr") in LEVELS, f"Post card {i} has invalid CEFR")
        expect(card.get("type") in ("Nomen", "Ausdruck"), f"Post card {i} has invalid type")
        expect(card.get("topic") in topics, f"Post card {i} has invalid topic")
        topic_counts[card.get("topic")] += 1
    expect(all(topic_counts[t] == 8 for t in topics), f"Expected eight Post cards per topic, got {dict(topic_counts)}")
    expect("library!=='post'" in html, "Bonus cards must use device voice when recorded audio is absent")
    expect('id="tab-post"' in html and 'id="post-options"' in html, "Post flashcard UI is missing")
    print(f"Post & Pakete checked: {len(bonus)} useful bonus cards; device voice, no missing MP3/image dependencies.")
'''

TEST_EXTRA = '''\n\ntest('Post and Packages bonus cards offer useful examples and preserve original progress', async ({ page }) => {
  await page.goto(HOME);
  await page.locator('#tab-post').click();
  await expect(page.locator('#total-count')).toHaveText('32');
  await expect(page.locator('#word')).toHaveText('shipment / parcel');
  await expect(page.locator('#audio-mode')).toHaveValue('device');
  await expect(page.locator('#audio-mode')).toBeDisabled();
  await page.locator('#flashcard').click();
  await expect(page.locator('#word')).toHaveText('die Sendung');
  await expect(page.locator('#example-de')).toContainText('Meine Sendung kommt heute an.');
  await page.locator('#known-btn').click();
  await expect(page.locator('#known')).toHaveText('1');
  await page.reload();
  await page.locator('#tab-post').click();
  await expect(page.locator('#known')).toHaveText('1');
  await page.locator('#post-topic').selectOption('Sending & returns');
  await expect(page.locator('#total-count')).toHaveText('8');
  await page.locator('#post-topic').selectOption('all');
  await page.locator('#tab-everyday').click();
  await expect(page.locator('#total-count')).toHaveText('800');
  await page.locator('#tab-lookalikes').click();
  await expect(page.locator('#total-count')).toHaveText('100');
});

test('Post and Packages filters are available on mobile', async ({ page }) => {
  await page.setViewportSize({width:390,height:844});
  await page.goto(HOME);
  await page.locator('#tab-post').click();
  await expect(page.locator('#mobile-wordset')).toHaveValue('all');
  await page.locator('#mobile-wordset').selectOption('Pickup & redirection');
  await expect(page.locator('#total-count')).toHaveText('8');
  await page.locator('#mobile-wordset').selectOption('all');
  await expect(page.locator('#session-count')).toContainText('/ 32');
});
'''


def main() -> None:
    doc = json.loads(DATA.read_text(encoding='utf-8'))
    cards = doc['cards']
    if len(cards) != 32:
        raise SystemExit('Expected exactly 32 curated Post & Pakete cards')
    original = INDEX.read_text(encoding='utf-8')
    changed = process_index(original, cards)
    # Require correct source anchors before writing any file; tests are committed atomically.
    validator = VALIDATOR.read_text(encoding='utf-8')
    if 'def validate_post_cards(' not in validator:
        validator = insert_once(validator, '\ndef main() -> int:', VALIDATOR_EXTRA + '\n',
                                'def validate_post_cards(')
    validator = replace_once(validator, '    cards = validate_vocabulary(html)\n',
                             '    cards = validate_vocabulary(html)\n    validate_post_cards(html, cards)\n',
                             'Run Post dataset validation in CI')
    test_text = TESTS.read_text(encoding='utf-8')
    if "test('Post and Packages bonus cards offer" not in test_text:
        test_text += TEST_EXTRA
    sw = SW.read_text(encoding='utf-8')
    sw, n = re.subn(r"const CACHE_NAME = 'wortspiel-pwa-[^']+';",
                    "const CACHE_NAME = 'wortspiel-pwa-v35-post-pakete-cards';", sw, count=1)
    if n != 1:
        raise SystemExit('PWA service worker version declaration missing')
    INDEX.write_text(changed, encoding='utf-8')
    VALIDATOR.write_text(validator, encoding='utf-8')
    TESTS.write_text(test_text, encoding='utf-8')
    SW.write_text(sw, encoding='utf-8')
    print('Added 32 Post & Pakete flashcards, four topics, saved progress, device German voice.')
    print('Updated CI vocabulary checks, Playwright tests and PWA cache.')
    print('All 1,300 existing vocabulary cards, 2,600 MP3 clips and 30-minute recordings are unchanged.')


if __name__ == '__main__':
    main()
