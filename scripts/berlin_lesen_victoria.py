#!/usr/bin/env python3
"""Add Victoria pronunciation without modifying Berlin B1 Lesen cards or marks."""
from pathlib import Path
import argparse
import json
import re
import subprocess
import time
import urllib.error
import urllib.request

ROOT = Path(__file__).resolve().parents[1]
PAGE = ROOT / 'listening/berlin-b1-lesen.html'
DATA = ROOT / 'listening/berlin-b1-lesen-data.json'
SW = ROOT / 'sw.js'
AUDIO_DIR = ROOT / 'audio/berlin-b1-lesen'
MANIFEST = AUDIO_DIR / 'tracks.json'
MARK = 'wortflip-berlin-b1-lesen-victoria-audio-v1'
VOICE = 'df_victoria'
SERVER = 'http://127.0.0.1:7860'

STYLE = r'''
/* wortflip-berlin-b1-lesen-victoria-audio-v1 */
.lesen-audio-bar{display:flex;align-items:center;justify-content:center;flex-wrap:wrap;gap:9px;padding:12px 0 7px}
.lesen-audio-bar button{border:1px solid #6abda5;border-radius:11px;background:#1f504b;color:#f5fff9;font:inherit;font-size:14px;font-weight:720;padding:10px 14px;cursor:pointer;min-height:44px}
.lesen-audio-bar button:hover{background:#28665e}
.lesen-audio-bar button:focus-visible,.lesen-audio-bar select:focus-visible{outline:3px solid #d5ef8c;outline-offset:3px}
.lesen-audio-bar button:disabled{opacity:.5;cursor:default}
.lesen-audio-bar label{font-size:13px;font-weight:600;color:#d4e4ed;display:flex;align-items:center;gap:7px}
.lesen-audio-bar select{background:#22354e;color:#f9feff;border:1px solid #718ba0;border-radius:8px;font:inherit;padding:9px 5px}
.lesen-audio-status{min-height:1.4em;font-size:12px;color:#c5d2e7;text-align:center;padding:0 10px 6px}
@media(max-width:550px){.lesen-audio-bar{gap:7px}.lesen-audio-bar button{font-size:13px;padding:9px 11px}.lesen-audio-bar label{font-size:12px}}
'''
CONTROLS = '''<div class="lesen-audio-bar" role="group" aria-label="German pronunciation with Victoria voice">
  <button type="button" id="lesen-listen-word" aria-label="Listen to the German word">🔊 Word</button>
  <button type="button" id="lesen-listen-example" aria-label="Listen to the German example sentence">🔊 Example</button>
  <label for="lesen-audio-speed">Speed
    <select id="lesen-audio-speed" aria-label="German pronunciation speed">
      <option value="1">100%</option><option value="0.8">80%</option><option value="0.6">60%</option><option value="0.4">40%</option>
    </select>
  </label>
</div><div class="lesen-audio-status" role="status" aria-live="polite" id="lesen-audio-status"></div>'''
SCRIPT = r'''
// wortflip-berlin-b1-lesen-victoria-audio-v1: one word + one example clip per card.
const LESEN_VOICE_DIR='../audio/berlin-b1-lesen/';
const LESEN_VOICE_SPEED_KEY='wortflip-berlin-b1-lesen-audio-speed-v1';
let lesenVoicePlayer=null,lesenVoiceGeneration=0;
try {const savedSpeed=localStorage.getItem(LESEN_VOICE_SPEED_KEY);if(['1','0.8','0.6','0.4'].includes(savedSpeed))$('lesen-audio-speed').value=savedSpeed;}catch(e){}
function lesenAudioSpeed(){return Number($('lesen-audio-speed').value)||1;}
function lesenAudioMessage(message){$('lesen-audio-status').textContent=message;}
function stopLesenVoice(){
 lesenVoiceGeneration++;
 if(lesenVoicePlayer){lesenVoicePlayer.pause();lesenVoicePlayer.removeAttribute('src');lesenVoicePlayer.load();lesenVoicePlayer=null;}
 if('speechSynthesis' in window)speechSynthesis.cancel();
}
function lesenDeviceFallback(text,kind,generation){
 if(generation!==lesenVoiceGeneration)return;
 if(!('speechSynthesis' in window)||!('SpeechSynthesisUtterance' in window)){
  lesenAudioMessage('Victoria recording unavailable. Check your connection.');return;
 }
 const voices=speechSynthesis.getVoices().filter(v=>/^de([-_]|$)/i.test(v.lang||''));
 if(!voices.length){lesenAudioMessage('Victoria recording unavailable; no German device voice is installed.');return;}
 const u=new SpeechSynthesisUtterance(text);
 u.lang='de-DE';u.voice=voices.find(v=>/de[-_]DE/i.test(v.lang))||voices[0];u.rate=lesenAudioSpeed();
 lesenAudioMessage('Victoria unavailable — playing German device voice instead.');
 u.onerror=()=>{if(generation===lesenVoiceGeneration)lesenAudioMessage('German audio could not be played.');};
 speechSynthesis.speak(u);
}
function playLesenVoice(kind){
 if(!order.length)return;
 const index=order[at],card=DATA.vocab[index];
 const text=kind==='word'?card.de:card.example;
 stopLesenVoice();
 const generation=lesenVoiceGeneration;
 const filename=(kind==='word'?'word-':'example-')+String(index).padStart(3,'0')+'.mp3';
 const player=new Audio(LESEN_VOICE_DIR+filename+'?v=lesen-victoria-20261217');
 lesenVoicePlayer=player;
 player.playbackRate=lesenAudioSpeed();
 player.preservesPitch=true;
 lesenAudioMessage(kind==='word'?'Playing German word (Victoria)…':'Playing German sentence (Victoria)…');
 let didFallback=false;
 function fallback(){
  if(didFallback||generation!==lesenVoiceGeneration)return;
  didFallback=true;
  if(lesenVoicePlayer===player){lesenVoicePlayer=null;player.pause();}
  lesenDeviceFallback(text,kind,generation);
 }
 player.addEventListener('ended',()=>{if(generation===lesenVoiceGeneration)lesenAudioMessage('');});
 player.addEventListener('error',fallback);
 try{const playing=player.play();if(playing&&playing.catch)playing.catch(fallback);}catch(e){fallback();}
}
$('lesen-listen-word').addEventListener('click',()=>playLesenVoice('word'));
$('lesen-listen-example').addEventListener('click',()=>playLesenVoice('example'));
$('lesen-audio-speed').addEventListener('change',()=>{
 try{localStorage.setItem(LESEN_VOICE_SPEED_KEY,$('lesen-audio-speed').value);}catch(e){}
 if(lesenVoicePlayer)lesenVoicePlayer.playbackRate=lesenAudioSpeed();
});
document.querySelectorAll('[data-tab]').forEach(b=>b.addEventListener('click',stopLesenVoice));
for(const id of ['prev','next','again','known','shuffle'])$(id).addEventListener('click',stopLesenVoice);
for(const id of ['topic','filter'])$(id).addEventListener('change',stopLesenVoice);
document.addEventListener('keydown',e=>{if(['ArrowLeft','ArrowRight','1','2'].includes(e.key))stopLesenVoice();});
window.addEventListener('pagehide',stopLesenVoice);
'''


def load_vocab():
    if not DATA.exists(): raise SystemExit('Berliner B1 Lesen cards are not installed. Run the reading installer first.')
    d=json.loads(DATA.read_text(encoding='utf-8'))
    cards=d.get('vocab')
    if not isinstance(cards,list) or len(cards)!=84: raise ValueError(f'Expected the 84-card Berlin Lesen deck; got {len(cards) if isinstance(cards,list) else "invalid"}')
    for i,c in enumerate(cards):
        if not isinstance(c,dict) or not all(isinstance(c.get(k),str) and c[k].strip() for k in ('de','en','example')):
            raise ValueError(f'Invalid card {i}')
    return cards


def expected_manifest(cards):
    return {'version':1,'voice':VOICE,'recorded_speed':1.0,'source':'listening/berlin-b1-lesen-data.json','cards':[
        {'index':i,'de':c['de'],'example':c['example'],
         'word':f'audio/berlin-b1-lesen/word-{i:03d}.mp3',
         'example_file':f'audio/berlin-b1-lesen/example-{i:03d}.mp3'}
        for i,c in enumerate(cards)]}


def prepare():
    cards=load_vocab()
    if not PAGE.exists(): raise ValueError('Berliner Lesen page is missing')
    html=PAGE.read_text(encoding='utf-8')
    if html.count(MARK)==0:
        style_anchor='</style>'
        script_anchor='\ncreateOrder();\nlet timerHandle='
        controls_anchor='<div class="answerbox" id="answerbox" hidden></div>'
        for anchor in (style_anchor,script_anchor,controls_anchor):
            if html.count(anchor)!=1: raise ValueError(f'Unexpected Lesen page layout: {anchor[:60]!r} has {html.count(anchor)} instances')
        if "$('flash-word').textContent=revealed?card.en:card.de;" not in html:
            raise ValueError('English flip fix missing: install Berliner B1 Lesen English flip v2 first')
        html=html.replace(style_anchor,STYLE+style_anchor,1)
        html=html.replace(controls_anchor,CONTROLS+controls_anchor,1)
        html=html.replace(script_anchor,'\n'+SCRIPT+'\ncreateOrder();\nlet timerHandle=',1)
        PAGE.write_text(html,encoding='utf-8')
        print('Added German word/example voice buttons and speed control')
    elif html.count(MARK)!=2 or html.count('id="lesen-listen-word"')!=1 or html.count('id="lesen-listen-example"')!=1:
        raise ValueError('Partial or duplicate Berlin Lesen voice installation detected; stopped safely')
    else:
        print('Reading pronunciation controls already installed; no duplicates')
    sw=SW.read_text(encoding='utf-8')
    pattern=r"(?m)^const CACHE_NAME = '([^']+)';$"
    m=re.search(pattern,sw)
    if not m:raise ValueError('PWA cache name not found')
    name=m.group(1)
    suffix='-berlin-lesen-victoria-v1'
    if not name.endswith(suffix):
        SW.write_text(sw.replace("const CACHE_NAME = '"+name+"';","const CACHE_NAME = '"+name+suffix+"';",1),encoding='utf-8')
    AUDIO_DIR.mkdir(parents=True,exist_ok=True)
    expected=expected_manifest(cards)
    if MANIFEST.exists():
        actual=json.loads(MANIFEST.read_text(encoding='utf-8'))
        if actual!=expected:raise ValueError('Existing Berlin Lesen audio manifest differs from current card text; no files overwritten')
    else:
        MANIFEST.write_text(json.dumps(expected,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    missing=0
    for row in expected['cards']:
        for key in ('word','example_file'):
            p=ROOT/row[key]
            if not valid_mp3(p):missing+=1
    print(f'{len(cards)} cards. Missing Victoria MP3 clips: {missing}/168')
    return missing


def valid_mp3(path):
    if not path.is_file() or path.stat().st_size<500:return False
    head=path.open('rb').read(12)
    return head.startswith(b'ID3') or (len(head)>=2 and head[0]==255 and (head[1]&0xe0)==0xe0)


def request_audio(text):
    data=json.dumps({'model':'kokoro','voice':VOICE,'input':text,'response_format':'mp3','speed':1.0},ensure_ascii=False).encode('utf-8')
    req=urllib.request.Request(SERVER+'/v1/audio/speech',data=data,headers={'Accept':'audio/mpeg','Content-Type':'application/json'},method='POST')
    for trial in range(5):
        try:
            with urllib.request.urlopen(req,timeout=240) as r:
                output=r.read()
                if 'audio/' not in r.headers.get('Content-Type',''):raise ValueError('TTS server did not return audio')
                if len(output)<500 or not (output.startswith(b'ID3') or (output[0]==255 and output[1]&0xe0==0xe0)):
                    raise ValueError('TTS server returned invalid/short MP3')
                return output
        except (urllib.error.HTTPError,urllib.error.URLError,TimeoutError,ValueError,RuntimeError) as err:
            print(f'Victoria attempt {trial+1}/5 failed: {str(err)[:160]}',flush=True)
            if trial==4:raise
            time.sleep(6*(trial+1))
    raise AssertionError('unreachable')


def record():
    cards=load_vocab()
    expected=expected_manifest(cards)
    if not MANIFEST.exists() or json.loads(MANIFEST.read_text(encoding='utf-8'))!=expected:
        raise ValueError('Audio manifest missing or out of sync. Run prepare first.')
    generated=0
    for row in expected['cards']:
        for field,key in (('de','word'),('example','example_file')):
            path=ROOT/row[key]
            if valid_mp3(path):continue
            audio=request_audio(row[field])
            path.parent.mkdir(parents=True,exist_ok=True)
            temp=path.with_suffix('.mp3.tmp')
            temp.write_bytes(audio)
            temp.replace(path)
            generated+=1
            print(f'Recorded {row["index"]+1:02d}/84 {field} ({len(audio)} bytes)',flush=True)
    print(f'Victoria pronunciation finished. Generated {generated}, reused {168-generated}.')


def verify():
    cards=load_vocab(); manifest=json.loads(MANIFEST.read_text(encoding='utf-8'))
    if manifest!=expected_manifest(cards):raise ValueError('Berlin Lesen voice text mismatch')
    for row in manifest['cards']:
        for k in ('word','example_file'):
            if not valid_mp3(ROOT/row[k]):raise ValueError('Missing/invalid Victoria: '+row[k])
    html=PAGE.read_text(encoding='utf-8')
    for term in ("$('flash-word').textContent=revealed?card.en:card.de",'id="lesen-listen-word"','id="lesen-listen-example"',MARK,'LESEN_VOICE_DIR'):
        if term not in html:raise ValueError('Missing reading-page code: '+term)
    if html.count(MARK)!=2:raise ValueError('Duplicate/partial voice UI')
    script=re.findall(r'<script(?:\s[^>]*)?>([\s\S]*?)</script>',html)
    # Exclude embedded application/json data, check the JavaScript app script only.
    if not script:raise ValueError('No scripts in reading HTML')
    import tempfile
    with tempfile.NamedTemporaryFile(mode='w',suffix='.js',encoding='utf-8') as f:
        f.write(script[-1]);f.flush();subprocess.run(['node','--check',f.name],check=True)
    print(f'Validated: 84 unchanged reading cards, 168 MP3 files, flip, JS, and single voice bar.')


def main():
    a=argparse.ArgumentParser();a.add_argument('command',choices=['prepare','record','verify','missing']);args=a.parse_args()
    if args.command=='prepare':prepare()
    elif args.command=='record':record()
    elif args.command=='verify':verify()
    elif args.command=='missing':
        cards=load_vocab();needed=sum(not valid_mp3(ROOT/r[k]) for r in expected_manifest(cards)['cards'] for k in ('word','example_file'))
        print(needed)

if __name__=='__main__':main()
