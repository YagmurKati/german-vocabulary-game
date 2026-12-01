#!/usr/bin/env python3
"""Idempotently integrate bonus long listening into the existing WortFlip player/CI.

This changes neither the 1,300 original cards nor 277 bonus cards nor any audio
recordings or progress IDs. Fail loudly if the site's expected anchors changed.
"""
from __future__ import annotations

from pathlib import Path
import re

ROOT = Path(__file__).resolve().parents[1]
PLAYER = ROOT / 'listening/30-minute.html'
VALIDATOR = ROOT / 'tests/validate_repo.py'
BROWSER_TESTS = ROOT / 'tests/wortflip.spec.cjs'
SW = ROOT / 'sw.js'
CI = ROOT / '.github/workflows/ci.yml'


def replace_once(text: str, original: str, replacement: str, description: str) -> str:
    count = text.count(original)
    if count != 1:
        raise ValueError(f'Cannot safely patch {description}: expected exactly one matching anchor, got {count}')
    return text.replace(original, replacement, 1)


def patch_player(text: str) -> str:
    if 'wortflip-bonus-30min-player-v1' in text:
        return text
    text = replace_once(text,
        "const urlFor=info=>new URL(info.file,root).href+'?voice=victoria-all-20261130';",
        "const urlFor=info=>{const url=new URL(info.file,root);return url.hostname==='github.com'&&url.pathname.includes('/releases/download/')?url.href:url.href+'?voice=victoria-all-20261130';};",
        'support GitHub Release MP3 URLs')
    text = replace_once(text,
        "verbs:'Everyday verbs'",
        "verbs:'Everyday verbs',post:'Post & Pakete',chapter8:'Chapter 8',chapter9:'Chapter 9'",
        'collection labels')
    a = text.index(' async function loadDeviceCards(){')
    b = text.index(' function entriesFor(s,all){', a)
    device_loader = ''' // wortflip-bonus-30min-player-v1
 async function loadDeviceCards(){
   if(deviceCards)return deviceCards;
   if(!deviceCardsPromise){
     const read=(name)=>fetch(new URL(name,location.href),{cache:'no-store'})
       .then(r=>{if(!r.ok)throw Error(name+' HTTP '+r.status);return r.json();});
     deviceCardsPromise=Promise.all([
       read('30min-device-cards.json'),
       read('30min-bonus-device-cards.json').catch(err=>{
         console.warn('Bonus device-listening text unavailable:',err);
         return {cards:{}};
       })
     ]).then(([existing,bonus])=>{
       if(!existing?.cards)throw Error('Main listening card text unavailable');
       deviceCards={...existing.cards,...(bonus.cards||{})};
       return deviceCards;
     }).finally(()=>{deviceCardsPromise=null;});
   }
   return deviceCardsPromise;
 }
'''
    text = text[:a] + device_loader + text[b:]
    a = text.index(" fetch(new URL('30min-sessions.json',location.href),{cache:'no-store'})")
    b = text.index(' // Keep selected timeline synchronized', a)
    load_session = ''' // Merge BONUS sessions from a separate catalog: do not touch older recordings.
 const readSessionCatalog=name=>fetch(new URL(name,location.href),{cache:'no-store'})
   .then(r=>{if(!r.ok)throw Error(name+' HTTP '+r.status);return r.json();});
 Promise.all([
   readSessionCatalog('30min-sessions.json'),
   readSessionCatalog('30min-bonus-sessions.json').catch(err=>{
     console.warn('Optional bonus sessions unavailable:',err);
     return {sessions:[]};
   })
 ]).then(([existing,bonus])=>{
   sessions=[...(existing.sessions||[]),...(bonus.sessions||[])];
   if(!sessions.length)throw Error('No listening sessions');
   if(new Set(sessions.map(s=>s.id)).size!==sessions.length)throw Error('Duplicate listening session ID');
   $('collection').replaceChildren(new Option('All available collections','all'),
     ...Object.entries(labels).filter(([g])=>sessions.some(s=>s.group===g)).map(([g,n])=>new Option(n,g)));
   populate();
   currentAudioSession=currentAudioDetails();
 }).catch(err=>status('Session list unavailable: '+err.message));
'''
    text = text[:a] + load_session + text[b:]
    return text


VALIDATOR_ADD = '''\n# wortflip-bonus-30min-validator-v1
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
'''


def patch_validator(src: str) -> str:
    if 'wortflip-bonus-30min-validator-v1' in src:
        return src
    src=replace_once(src,'def main() -> int:',VALIDATOR_ADD+'\ndef main() -> int:','bonus CI validator')
    src=replace_once(src,'    validate_device_data(cards)\n','    validate_device_data(cards)\n    validate_bonus_30min()\n','call to bonus CI validator')
    return src


PLAYWRIGHT_ADD = '''\n// wortflip-bonus-30min-playwright-v1
// Verify that today's decks are accessible in the SAME 30-minute listening UI.
test('today’s 277 Victoria flashcards have 30-minute recorded sessions at four German speeds', async ({page}) => {
  await page.goto(HOME + 'listening/30-minute.html');
  await expect(page.locator('#collection option[value="post"]')).toHaveCount(1);
  for(const [group,id] of [['post','post-01'],['chapter8','chapter8-01'],['chapter9','chapter9-01']]){
    await page.locator('#collection').selectOption(group);
    await expect(page.locator('#session')).toBeEnabled();
    await expect(page.locator('#session option').first()).toHaveAttribute('value',id);
    for(const speed of ['100','80','60','40']){
      await page.locator('#german-speed').selectOption(speed);
      await expect(page.locator('#audio')).toHaveAttribute('src',new RegExp(`/releases/download/wortflip-bonus-listening-20261201/${id}-${speed}\\\\.mp3`));
    }
  }
  await page.locator('#voice-source').selectOption('device');
  await expect(page.locator('#device-settings')).toBeVisible();
});
'''


def patch_browser_tests(src: str) -> str:
    if 'wortflip-bonus-30min-playwright-v1' in src:
        return src
    return src.rstrip()+'\n'+PLAYWRIGHT_ADD


def patch_cache(src: str) -> str:
    if 'wortspiel-pwa-v37-bonus-30min' in src:
        return src
    rewritten,n=re.subn(r"const CACHE_NAME = 'wortspiel-pwa-[^']+';",
        "const CACHE_NAME = 'wortspiel-pwa-v37-bonus-30min';",src,count=1)
    if n!=1:
        raise ValueError('Cannot find service worker CACHE_NAME')
    return rewritten


def patch_ci(src: str) -> str:
    if 'wortflip-bonus-release-asset-check-v1' in src:
        return src
    # Add an authenticated token to the EXISTING validation step. Public GitHub
    # Release assets are checked in validate_bonus_30min via a single API call.
    src=replace_once(src,
        '        run: python3 tests/validate_repo.py\n',
        '        run: python3 tests/validate_repo.py\n        # wortflip-bonus-release-asset-check-v1\n        env:\n          GH_TOKEN: ${{ secrets.GITHUB_TOKEN }}\n',
        'Release audio verification for gated CI')
    return src

def main():
    tasks = [(PLAYER,patch_player),(VALIDATOR,patch_validator),
             (BROWSER_TESTS,patch_browser_tests),(SW,patch_cache),(CI,patch_ci)]
    # Compute ALL patches first, so an unexpected anchor does not partially edit files.
    edits=[]
    for path,fn in tasks:
        old=path.read_text(encoding='utf-8')
        new=fn(old)
        edits.append((path,old,new))
    for path,old,new in edits:
        if old!=new:
            path.write_text(new,encoding='utf-8')
            print('Updated:',path.relative_to(ROOT))
        else:
            print('Already installed:',path.relative_to(ROOT))

if __name__=='__main__':
    main()
