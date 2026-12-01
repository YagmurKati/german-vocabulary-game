#!/usr/bin/env python3
"""Install picture-on-flip illustrations for WortFlip's optional German decks.

Uses one original image atlas bundled with this release. Creates small distinct
WebP study pictures for each entry, adds mappings to the EXISTING WORD_PICTURES
constant and keeps older card text, audio, storage IDs and listening code intact.

Optional Chapter 9 is processed only after its Victoria flashcards are installed.
Safe to run again after Chapter 9 is added. No web/API calls or paid services.
"""
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
import re
import sys

ROOT = Path(__file__).resolve().parents[1]
ATLAS = ROOT / "images/bonus/scene-atlas.png"
HTML = ROOT / "index.html"
VALIDATOR = ROOT / "tests/validate_repo.py"
BROWSER_TESTS = ROOT / "tests/wortflip.spec.cjs"
CACHE = ROOT / "sw.js"
DECKS = {"post": ("POST_CARDS", 32), "chapter8": ("CHAPTER8_CARDS", 113), "chapter9": ("CHAPTER9_CARDS", 132)}
MARKER = "wortflip-bonus-picture-support-v1"

# 4 x 4 concept illustration atlas; each cell is an original educational image.
# 0 parcel, 1 delivery truck, 2 parcel locker, 3 tracking device,
# 4 medicine, 5 doctor's room, 6 clinic, 7 exercise,
# 8 meal, 9 personal hygiene, 10 electronics, 11 brain,
# 12 gallery, 13 sculpture, 14 performance, 15 home objects.
TOPIC_SCENES = {
    "Tracking & status": [3, 1, 0],
    "Delivery & notifications": [3, 1, 2],
    "Pickup & redirection": [2, 1, 3],
    "Sending & returns": [0, 1, 2],
    "Health & fitness": [7, 11, 5],
    "Food & drink": [8],
    "Body & symptoms": [5, 4],
    "At the hospital": [6, 5, 4],
    "Clothing & hygiene": [9],
    "Technology": [10],
    "Music & emotions": [11, 14],
    "Special places": [13, 12],
    "Art & objects": [12, 13, 15],
    "Art & exhibitions": [12, 13],
    "Music & performance": [14, 12],
    "Objects & home": [15, 9],
    "Describing things": [15, 13, 12],
    "Useful everyday verbs": [11, 15, 12],
    "Homework: describing pictures": [12, 13],
    "Homework: discussing art": [12, 11],
    "Homework: asking politely": [11, 12],
    "Homework: sentence patterns": [11, 15],
}

# Prefer a picture of the specific object/action rather than a generic topic.
OVERRIDE = [
 ("ablageort|safe place|paketshop|post office|pickup|abholung|abholort", 2),
 ("chest|breast|brust|shoulder|schulter|dizzy|schwindelig|breathing|atmen", 5),
 ("probably|presumably|vermutlich|voraussichtlich|scheinbar|bisher|einigermaßen|einschließlich|unterdessen|whether|either|neither|although|obwohl", 11),
 ("foreground|background|oben|ober|unten|mitt|center|links|rechts|colour|color|gemalt|painted|bildbeschreibung|bildtext", 12),
 ("anwenden|apply|technique|technik|verfahren|research|forschen|forscher", 10),
 ("parcel locker|packstation|locker", 2),
 ("tracking|track|tracking number|sendungsverfolgung|sendungsnummer|online|digital|notification|benachrichtigung", 3),
 ("courier|delivery truck|driver|transport|unterwegs|fahrt|route|redirect", 1),
 ("hospital|emergency|ambulance|clinic|krankenwagen|notaufnahme|notausgang|notruf", 6),
 ("medication|medicine|pill|prescribe|prescription|schmerzmittel|medicine|tablette", 4),
 ("doctor|nurse|patient|appointment|treatment|health insurance|versichertenkarte", 5),
 ("exercise|gymnastics|fit|fitness|training|workout", 7),
 ("brain|mind|memory|thinking|idea|thought|gedanke|geist|riddle|rätsel", 11),
 ("food|meal|dumpling|pancake|steak|pork|raw|edible|drinking|snack|buffet|knödel|food", 8),
 ("toothbrush|toothpaste|pyjama|slipper|bathrobe|hair|hygiene|clothing", 9),
 ("laptop|computer|remote control|machine|technical|alarm button|device", 10),
 ("statue|sculpture|fountain|original artwork|brunnen|bronz", 13),
 ("stage|actor|acting|theater|costume|performance|concert|music|choir|jazz|sing|dance", 14),
 ("museum|gallery|painting|artwork|exhibition|art|picture|architecture", 12),
 ("rose|vase|sofa|couch|oven|kitchen|pen|stamp|mirror|stairs|treppenhaus|step|wall", 15),
]

# Emoji are optional secondary visual cues, not substitutes for the scene photo.
EMOJIS = [
 ("nummer|number|code", "🔢"),
 ("track|verfolgen|follow|location|abholort", "📍"),
 ("sendung|paket|parcel|package|shipping|delivery|retoure|return", "📦"),
 ("truck|transport|driver|courier|delivering", "🚚"),
 ("post|brief|mail|letter|marke|stamp", "✉️"),
 ("versich|insurance|card|karte|ausweis", "💳"),
 ("krankenwagen|ambulance|emergency", "🚑"),
 ("hospital|clinic|krankenhaus|notaufnahme", "🏥"),
 ("doctor|arzt|nurse|pfleger|medizin", "🩺"),
 ("schmerz|pain|pill|medication|medizin|tablette", "💊"),
 ("gymnast|fitness|sport|exercise|anstrengen|fit", "🏋️"),
 ("gehirn|brain|geist|think|gedanke|memory|idea", "🧠"),
 ("pfannkuchen|pancake|breakfast", "🥞"),
 ("eiskalt|cold|ice|freeze", "🧊"),
 ("essen|food|meal|steak|meat|roast|sauce|snack|buffet", "🍽️"),
 ("trinken|drink|flüssigkeit|water|liquid", "💧"),
 ("hair|frisur|kämm|comb", "💇"),
 ("schlaf|sleep|pajama", "🛌"),
 ("zahnbürste|zahn|tooth", "🪥"),
 ("computer|device|machine|technical|remote", "💻"),
 ("galerie|gallery|museum|artwork|kunstwerk|painting|bild|gemälde", "🖼️"),
 ("statue|sculpture|brunnen|fountain", "🏛️"),
 ("bühne|theater|aufführ|kostüm|schauspiel", "🎭"),
 ("musik|music|jazz|chor|sing|klang", "🎵"),
 ("original|creative|invent|erfinden", "💡"),
 ("buch|book|broschür|text|lesen|read|referat", "📚"),
 ("stift|kuli|pen|write|schreiben", "🖊️"),
 ("rose|flower|vase|blume", "🌹"),
 ("spiegel|mirror", "🪞"),
 ("erklären|explain|nachfrag|question|ask|riddle|rätsel", "❓"),
 ("sprechen|speech|talk|discussion|besprechen", "💬"),
 ("glück|happy|freuen|begeistert|feeling|emotion", "😊"),
 ("fahren|arrival|transport|route|weg|running", "🚶"),
 ("zeit|termin|date|schedule|öffnung", "🗓️"),
 ("telephone|notruf|call|anruf", "☎️"),
 ("stufe|treppe|step", "🪜"),
 ("sofa|couch", "🛋️"),
 ("ofen|oven", "🍞"),
 ("schloss|castle", "🏰"),
 ("biene|bee", "🐝"),
]
DEFAULT_EMOJI = {"post":"📦", "chapter8":"🌿", "chapter9":"🎨"}


def installed_decks():
    src = HTML.read_text(encoding="utf-8")
    selected = {}
    for key, (constant, size) in DECKS.items():
        path = ROOT / f"data/{key}-cards.json"
        if f"const {constant}=" not in src or not path.is_file():
            continue
        cards = json.loads(path.read_text(encoding="utf-8"))["cards"]
        if len(cards) != size:
            raise ValueError(f"{key} has {len(cards)} cards; expected {size}")
        selected[key] = cards
    if "post" not in selected or "chapter8" not in selected:
        raise ValueError("Please finish the Chapter 8 + DHL Victoria upgrade before adding pictures")
    return src, selected


def select_scene(deck: str, card: dict, index: int) -> int:
    hay = (card.get("de", "") + " " + card.get("en", "")).casefold()
    for words, scene in OVERRIDE:
        if any(w in hay for w in words.split("|")):
            return scene
    scenes = TOPIC_SCENES.get(card.get("topic", ""))
    if not scenes:
        if card.get('type') in ('Ausdruck', 'Adverb', 'Konjunktion', 'Präposition'):
            scenes = {"post":[3,1,0], "chapter8":[11,5,15], "chapter9":[11,12,15]}[deck]
        else:
            scenes = {"post":[0,1,2,3], "chapter8":[4,5,7,8,9,10,11], "chapter9":[12,13,14,15]}[deck]
    return scenes[index % len(scenes)]


def select_emoji(deck: str, card: dict) -> str:
    hay = (card.get("de", "") + " " + card.get("en", "")).casefold()
    for words, emoji in EMOJIS:
        if any(w in hay for w in words.split("|")):
            return emoji
    return DEFAULT_EMOJI[deck]


def make_images(data: dict[str, list[dict]], *, dry_run: bool = False) -> dict[str, dict[str, str]]:
    from PIL import Image, ImageDraw, ImageFont, ImageFilter
    if not ATLAS.is_file():
        raise FileNotFoundError(f"Missing original illustration sheet: {ATLAS}")
    atlas = Image.open(ATLAS).convert("RGB")
    cell_w, cell_h = atlas.width / 4, atlas.height / 4
    out_dir = ROOT / "images"
    out_dir.mkdir(exist_ok=True)
    bold = "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"
    regular = "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"
    fonts = {s: ImageFont.truetype(bold if Path(bold).exists() else "DejaVuSans.ttf", s) for s in range(12, 33)}
    try:
        emoji_font = ImageFont.truetype("/usr/share/fonts/truetype/noto/NotoColorEmoji.ttf", 109)
    except (OSError, ValueError):
        emoji_font = None
    mappings: dict[str, dict[str, str]] = {}
    for deck, cards in data.items():
        mapping: dict[str, str] = {}
        for i, card in enumerate(cards):
            stem = f"bonus-{deck}-{i:03d}"
            mapping[str(i)] = stem
            path = out_dir / f"{stem}.webp"
            if dry_run:
                if not path.is_file() or path.stat().st_size < 1800:
                    raise ValueError(f"Missing or unusually small generated WebP: {path}")
                continue
            scene = select_scene(deck, card, i)
            col, row = scene % 4, scene // 4
            left, top = col * cell_w, row * cell_h
            # Crop a little inside atlas cell dividers; preserve composition.
            rect = (int(left + 4), int(top + 4), int(left + cell_w - 4), int(top + cell_h - 4))
            crop = atlas.crop(rect)
            # Different consistent, small focal crops so each card isn't identical.
            key = hashlib.sha256((deck + ':' + card['de']).encode()).digest()
            zoom = 1.02 + (key[0] % 7) * .009
            crop = crop.resize((int(300 * zoom), int(300 * zoom)), Image.Resampling.LANCZOS)
            max_offset = crop.width - 300
            dx = key[1] % (max_offset + 1)
            dy = key[2] % (max_offset + 1)
            tile = crop.crop((dx, dy, dx + 300, dy + 300)).convert("RGBA")
            # Glass title band with word-specific natural German label.
            overlay = Image.new("RGBA", (300, 300), (0, 0, 0, 0))
            draw = ImageDraw.Draw(overlay)
            for j in range(120):
                y = 180 + j
                draw.line([(0, y), (299, y)], fill=(12, 24, 43, int(230 * (j / 119) ** .68)))
            text = card['de'].strip().replace(' / ', ' · ')
            maxwidth = 270
            fitted = None
            for fontsize in range(26, 13, -1):
                font = fonts[fontsize]
                words = text.split(' ')
                lines: list[str] = []
                current = ''
                for word in words:
                    trial = (current + ' ' + word).strip()
                    if draw.textbbox((0,0), trial, font=font)[2] <= maxwidth or not current:
                        current = trial
                    else:
                        lines.append(current)
                        current = word
                if current:
                    lines.append(current)
                if len(lines) <= 2 and max(draw.textbbox((0,0), line, font=font)[2] for line in lines) <= maxwidth:
                    fitted = (font, lines)
                    break
            if fitted is None:
                font = fonts[13]
                # Display a short visual anchor only; full word is on the flashcard.
                label = text[:40].rsplit(' ', 1)[0] if len(text) > 40 and ' ' in text[:40] else text[:40]
                fitted = (font, [label])
            font, lines = fitted
            line_h = font.size + 5
            y = 293 - len(lines) * line_h - 6
            for line in lines:
                draw.text((15,y),line,font=font,fill=(255,255,255,245),stroke_width=1,stroke_fill=(25,32,55,90))
                y += line_h
            tile = Image.alpha_composite(tile, overlay)
            if emoji_font is not None:
                emoji = select_emoji(deck, card)
                bubble = Image.new('RGBA',(74,74),(0,0,0,0))
                bd = ImageDraw.Draw(bubble)
                bd.rounded_rectangle((1,1,72,72),radius=23,fill=(255,255,255,232))
                em = Image.new('RGBA',(140,140),(0,0,0,0))
                try:
                    ImageDraw.Draw(em).text((12,8),emoji,font=emoji_font,embedded_color=True)
                    em = em.resize((57,57),Image.Resampling.LANCZOS)
                    bubble.alpha_composite(em,(8,6))
                except Exception:
                    pass
                tile.alpha_composite(bubble,(12,12))
            else:
                d=ImageDraw.Draw(tile)
                d.rounded_rectangle((14,14,72,72),radius=18,fill=(255,255,255,227))
                d.text((25,20),card['de'].strip()[0].upper(),font=fonts[30],fill=(32,55,92))
            rgb = Image.new("RGB", (300,300), "#ffffff")
            rgb.paste(tile, mask=tile.getchannel('A'))
            rgb.save(path,"WEBP",quality=80,method=5)
            if path.stat().st_size < 1800:
                raise ValueError(f"Suspiciously short generated image: {path}")
        mappings[deck] = mapping
        print(f"{deck}: {len(cards)} illustrated flashcards")
    return mappings


def replace_exact(src: str, old: str, new: str, where: str) -> str:
    count = src.count(old)
    if count != 1:
        raise ValueError(f"{where}: expected one anchor, found {count}")
    return src.replace(old,new,1)


def patch_html(src: str, mappings: dict[str, dict[str, str]]) -> str:
    m = re.search(r"\bconst\s+WORD_PICTURES\s*=\s*",src)
    if not m:
        raise ValueError("Original picture-mapping constant not found in index.html")
    pics, consumed = json.JSONDecoder().raw_decode(src[m.end():])
    if not isinstance(pics,dict) or 'lookalikes' not in pics or 'nouns' not in pics:
        raise ValueError("Existing original image mapping is unexpected")
    for deck, mapping in mappings.items():
        pics[deck] = mapping
    src = src[:m.end()] + json.dumps(pics,ensure_ascii=False,separators=(',',':')) + src[m.end()+consumed:]
    # Add this before the old special-case line. Its presence does not alter the
    # old Chapter 9 installer anchors, which are still needed if Ch. 9 is pending.
    picture_line = "function imageKeyForCard(i){\n"
    custom = " if(['post','chapter8','chapter9'].includes(library))return WORD_PICTURES[library]?.[i]||null;\n"
    if custom not in src:
        src = replace_exact(src,picture_line,picture_line+custom,"bonus picture lookup")
    # The current game hides the Pictures checkbox when switching to bonus decks.
    # A second listener runs AFTER the original changeLibrary listener, showing
    # the existing checkbox without editing any Chapter 9 installer match tokens.
    old = "document.querySelectorAll('[data-lib]').forEach(b=>b.addEventListener('click',()=>changeLibrary(b.dataset.lib)));"
    listener = "\ndocument.querySelectorAll('[data-lib]').forEach(b=>b.addEventListener('click',()=>{el('picture-toggle').parentElement.hidden=false;})); // wortflip-bonus-picture-visibility-v1"
    if 'wortflip-bonus-picture-visibility-v1' not in src:
        src = replace_exact(src,old,old+listener,'picture toggle visibility')
    return src


def patch_validator(src: str) -> str:
    if '# wortflip-bonus-picture-validator-v1' in src:
        return src
    old = '''        if group not in GROUPS:
            error(f"Unknown picture group: {group}")
            continue
'''
    new = '''        # wortflip-bonus-picture-validator-v1: support separately installed bonus decks.
        if group not in GROUPS and group not in ('post','chapter8','chapter9'):
            error(f"Unknown picture group: {group}")
            continue
        if group not in GROUPS:
            if not isinstance(mapping,dict):
                error(f'Malformed picture mapping for {group}')
                continue
            data = read_json(ROOT / f'data/{group}-cards.json')
            if not isinstance(data, dict) or not isinstance(data.get('cards'), list):
                error(f"Missing data for picture group {group}")
                continue
            upper = len(data['cards'])
            expect(len(mapping) == upper, f'{group}: every card must have an illustration')
            expect(set(mapping) == {str(j) for j in range(upper)}, f'{group}: picture index mapping is incomplete')
        else:
            upper = GROUPS[group][1]
'''
    src = replace_exact(src,old,new,'CI picture-group validator')
    src = replace_exact(src,
        "if not (0 <= index < GROUPS[group][1]):",
        "if not (0 <= index < upper):",
        "CI picture index upper bound")
    return src


def patch_playwright(src: str) -> str:
    if '// wortflip-bonus-pictures-playwright-v1' in src:
        return src
    addition = '''
// wortflip-bonus-pictures-playwright-v1
 test('bonus flashcards display topic pictures after the German answer', async ({page}) => {
   await page.goto(HOME);
   for (const [tab, stem] of [['post','bonus-post-000'], ['chapter8','bonus-chapter8-000']]) {
     await page.locator('#tab-' + tab).click();
     await expect(page.locator('#picture-toggle')).toBeChecked();
     await page.locator('#flashcard').click();
     const picture = page.locator('#word-picture');
     await expect(page.locator('#word-picture-frame')).toBeVisible();
     await expect(picture).toHaveAttribute('src', './images/' + stem + '.webp');
     await expect.poll(async () => picture.evaluate(img => img.complete && img.naturalWidth > 0)).toBe(true);
   }
   const hasChapter9 = await page.evaluate(() => typeof WORD_PICTURES !== 'undefined' && !!WORD_PICTURES.chapter9);
   if (hasChapter9) {
     await page.locator('#tab-chapter9').click();
     await page.locator('#flashcard').click();
     await expect(page.locator('#word-picture')).toHaveAttribute('src','./images/bonus-chapter9-000.webp');
     await expect(page.locator('#word-picture-frame')).toBeVisible();
   }
 });
'''
    return src.rstrip()+addition+'\n'


def patch_cache(src: str) -> str:
    if "wortspiel-pwa-v37-bonus-illustrations" in src:
        return src
    out,n = re.subn(r"const CACHE_NAME = 'wortspiel-pwa-[^']+';",
                    "const CACHE_NAME = 'wortspiel-pwa-v37-bonus-illustrations';", src,count=1)
    if n != 1:
        raise ValueError("Cannot find existing PWA cache name")
    return out


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--check', action='store_true',help='check generated assets without modifying files')
    args = parser.parse_args()
    html, decks = installed_decks()
    maps = make_images(decks, dry_run=args.check)
    if args.check:
        # Check that all known bonus images exist and source text remains unchanged.
        existing = HTML.read_text(encoding='utf-8')
        m = re.search(r"\bconst\s+WORD_PICTURES\s*=\s*",existing)
        mapping = json.JSONDecoder().raw_decode(existing[m.end():])[0]
        for name, entries in maps.items():
            if mapping.get(name) != entries:
                raise ValueError(f'Incorrect image mapping for {name}')
        print('All installed bonus images present and mapped correctly')
        return
    originals={p:p.read_text(encoding='utf-8') for p in (HTML,VALIDATOR,BROWSER_TESTS,CACHE)}
    updated={
        HTML:patch_html(originals[HTML],maps),
        VALIDATOR:patch_validator(originals[VALIDATOR]),
        BROWSER_TESTS:patch_playwright(originals[BROWSER_TESTS]),
        CACHE:patch_cache(originals[CACHE]),
    }
    # Complete every transformation before writing any file.
    for path, text in updated.items():
        path.write_text(text,encoding='utf-8')
        print('Updated:',path.relative_to(ROOT))
    print(f'Completed {sum(map(len,decks.values()))} new picture-backed flashcards. No existing MP3 or vocabulary was changed.')

if __name__ == '__main__':
    main()
