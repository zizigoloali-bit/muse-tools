#!/usr/bin/env python3
"""Complete subtitle tool: sync, translate, generate, extract, OCR."""
import sys
try:
    sys.stdout.reconfigure(encoding='utf-8',errors='replace')
except Exception:
    pass
import argparse, json, os, shutil, subprocess, sys, threading
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
ROOT=Path(__file__).resolve().parent
LOG=ROOT/'subtitle-tool.log'
def log(msg):
    print(msg,flush=True)
    with LOG.open('a',encoding='utf-8') as f:f.write(str(msg)+'\n')
def run(cmd,env=None):
    log('> '+' '.join(map(str,cmd)))
    r=subprocess.run([str(c) for c in cmd],env=env)
    log(f'Exit code: {r.returncode}')
    return r.returncode
def py(script,*args,env=None):
    return run([sys.executable,'-u',ROOT/script,*args],env=env)
def ollama_exe():
    p=shutil.which('ollama')
    if p:return p
    cand=Path(os.environ.get('LOCALAPPDATA',''))/'Programs'/'Ollama'/'ollama.exe'
    return str(cand) if cand.exists() else None
def ensure_ollama(model='qwen3:14b'):
    exe=ollama_exe()
    if not exe:
        log('Ollama not found. Installing with winget...')
        run(['winget','install','--id','Ollama.Ollama','-e','--accept-package-agreements','--accept-source-agreements'])
        exe=ollama_exe()
    if not exe:
        log('ERROR: Ollama still not found. Install it from https://ollama.com');return False
    import urllib.request
    try:
        urllib.request.urlopen('http://127.0.0.1:11434/api/version',timeout=3)
    except Exception:
        log('Starting Ollama server...')
        subprocess.Popen([exe,'serve'],stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
        import time;time.sleep(5)
    out=subprocess.run([exe,'list'],capture_output=True,text=True)
    if model not in out.stdout:
        log(f'Downloading model {model} (one time)...')
        if run([exe,'pull',model])!=0:return False
    return True
def cmd_sync(a):
    return py('sync/batch_sync.py',a.engine,*a.inputs,'-o',a.output_dir)
def cmd_translate(a):
    if not a.skip_ollama_check and not ensure_ollama(os.environ.get('OLLAMA_MODEL','qwen3:14b')):return 2
    return py('translate/translate_srt.py',a.input)
def cmd_generate(a):
    if not ensure_ollama('qwen3:14b' if a.professional else 'qwen3:8b'):return 2
    args=[*a.inputs,'-o',a.output_dir,'--language',a.language,'--target-language','Persian','--glossary','hua-jianghu','--translation-model','qwen3:14b' if a.professional else 'qwen3:8b']
    if a.professional:args.append('--professional')
    return py('generate/generate_subtitles.py',*args)
def cmd_extract(a):
    return py('extract/extract_subtitles.py',*a.inputs,'-o',a.output_dir,'--language',a.language)
def cmd_ocr(a):
    venv=Path(os.environ.get('LOCALAPPDATA',Path.home()))/'MuseSubtitleAI'/'professional-venv'
    exe=venv/'Scripts'/'pgsrip.exe'
    if not exe.exists():
        log('pgsrip not installed. Run install-tools.bat first.');return 2
    env=dict(os.environ);env['PATH']=str(Path(os.environ.get('ProgramFiles','C:/Program Files'))/'MKVToolNix')+';'+str(Path(os.environ.get('ProgramFiles','C:/Program Files'))/'Tesseract-OCR')+';'+env.get('PATH','')
    return run([exe,'-l',a.language,'-f',a.input],env=env)
def cmd_check(a):
    items={'python':sys.executable,'ffmpeg':shutil.which('ffmpeg'),'ffprobe':shutil.which('ffprobe'),'ollama':ollama_exe()}
    base=Path(os.environ.get('LOCALAPPDATA',Path.home()))/'MuseSubtitleAI'
    items['alass']=str(next(iter(list((base/'alass').rglob('alass.bat'))+list((base/'alass').rglob('alass-cli.exe'))),'')) or None
    items['pgsrip']=str(base/'professional-venv'/'Scripts'/'pgsrip.exe') if (base/'professional-venv'/'Scripts'/'pgsrip.exe').exists() else None
    for k,v in items.items():log(f'{k}: {v or "MISSING"}')
    return 0
def selftest(a):
    import tempfile
    tmp=Path(tempfile.mkdtemp(prefix='subtitle-selftest-'));log(f'Selftest folder: {tmp}')
    srt=tmp/'sample.srt';srt.write_text('1\n00:00:01,000 --> 00:00:02,000\nThe Xuanming Sect.\n\n2\n00:00:03,000 --> 00:00:04,500\nPretty good.\n',encoding='utf-8')
    # mock Ollama
    class H(BaseHTTPRequestHandler):
        def do_POST(self):
            body=json.loads(self.rfile.read(int(self.headers['Content-Length'])))
            content=json.dumps(['فرقه شوان‌مینگ.','خیلی خوبه.'],ensure_ascii=False)
            data=json.dumps({'message':{'content':content}}).encode()
            self.send_response(200);self.send_header('Content-Type','application/json');self.end_headers();self.wfile.write(data)
        def log_message(self,*x):pass
    srv=HTTPServer(('127.0.0.1',0),H);threading.Thread(target=srv.serve_forever,daemon=True).start()
    env=dict(os.environ);env['OLLAMA_URL']=f'http://127.0.0.1:{srv.server_port}/api/chat'
    rc=py('translate/translate_srt.py',srt,env=env);srv.shutdown()
    out=tmp/'sample.fa.srt'
    assert rc==0 and out.exists() and 'فرقه شوان‌مینگ' in out.read_text(encoding='utf-8') and '00:00:03,000' in out.read_text(encoding='utf-8')
    log('PASS translate (mock Ollama, timing preserved)')
    # sync pairing logic
    sys.path.insert(0,str(ROOT/'sync'));import batch_sync
    v=[tmp/'Show S01E02.mkv',tmp/'Show S01E01.mkv'];s=[tmp/'Sub S01E01.srt',tmp/'Sub S01E02.srt']
    assert [x[0].name for x in batch_sync.pairs(v,s)]==['Show S01E02.mkv','Show S01E01.mkv']
    log('PASS sync episode pairing')
    # generate cue building
    sys.path.insert(0,str(ROOT/'generate'));import generate_subtitles as g
    cues=g.build_cues([g.Speech(1,3,'hello'),g.Speech(4,6,'world')],['سلام','دنیا'])
    assert len(cues)==2 and cues[0].text=='سلام'
    log('PASS generate cue building')
    # extract embedded if ffmpeg present
    if shutil.which('ffmpeg') and shutil.which('ffprobe'):
        mkv=tmp/'clip.mkv'
        r=subprocess.run(['ffmpeg','-y','-f','lavfi','-i','color=c=black:s=320x240:d=5','-i',str(srt),'-c:v','libx264','-c:s','srt','-metadata:s:s:0','language=eng',str(mkv)],capture_output=True,text=True)
        assert r.returncode==0,r.stderr[-500:]
        rc=py('extract/extract_subtitles.py',mkv,'-o',tmp/'extracted','--language','en')
        files=list((tmp/'extracted').glob('*.srt'))
        assert rc==0 and files and 'Xuanming' in files[0].read_text(encoding='utf-8',errors='replace')
        log('PASS embedded extraction')
    else:
        log('SKIP embedded extraction (ffmpeg missing)')
    log('SELFTEST OK');return 0
def menu():
    print('''Complete Subtitle Tool
1) Sync subtitles to videos (folder)
2) Translate English SRT to fluent Persian
3) Generate Persian subtitles from video
4) Extract embedded subtitles
5) OCR SUB/IDX to SRT
6) Check installed tools
0) Exit''')
    c=input('Choose: ').strip()
    if c=='0':return 0
    path=input('Drag file/folder here or type path: ').strip().strip('"')
    class A:pass
    a=A();a.inputs=[path];a.input=path;a.output_dir='synced-professional';a.engine='alass';a.language='fa';a.professional=True;a.skip_ollama_check=False
    return {'1':cmd_sync,'2':cmd_translate,'3':cmd_generate,'4':cmd_extract,'5':cmd_ocr,'6':cmd_check}.get(c,lambda x:2)(a)
def main():
    ap=argparse.ArgumentParser();sub=ap.add_subparsers(dest='cmd')
    p=sub.add_parser('sync');p.add_argument('inputs',nargs='+');p.add_argument('--engine',default='alass',choices=['alass','ffsubsync']);p.add_argument('-o','--output-dir',default='synced-professional')
    p=sub.add_parser('translate');p.add_argument('input');p.add_argument('--skip-ollama-check',action='store_true')
    p=sub.add_parser('generate');p.add_argument('inputs',nargs='+');p.add_argument('-o','--output-dir',default='generated-subtitles');p.add_argument('--language',default='zh');p.add_argument('--professional',action='store_true')
    p=sub.add_parser('extract');p.add_argument('inputs',nargs='+');p.add_argument('-o','--output-dir',default='extracted-subtitles');p.add_argument('--language',default='fa')
    p=sub.add_parser('ocr');p.add_argument('input');p.add_argument('--language',default='fa')
    sub.add_parser('check');sub.add_parser('selftest')
    a=ap.parse_args()
    if not a.cmd:return menu()
    return {'sync':cmd_sync,'translate':cmd_translate,'generate':cmd_generate,'extract':cmd_extract,'ocr':cmd_ocr,'check':cmd_check,'selftest':selftest}[a.cmd](a)
if __name__=='__main__':
    try:raise SystemExit(main())
    except Exception as e:
        log(f'ERROR: {e}');raise SystemExit(1)
