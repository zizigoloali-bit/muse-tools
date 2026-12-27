#!/usr/bin/env python3
import argparse, os, re, subprocess, sys
from pathlib import Path
VIDEO={'.mkv','.mp4','.m4v','.mov','.avi','.webm','.ts','.m2ts'}
EP=re.compile(r'(?:s\d{1,2}\s*ep?|episode|ep|e)[ _.-]*(\d{1,3})',re.I)
def ep(p):
 m=EP.search(p.stem)
 if m:return int(m.group(1))
 n=re.findall(r'\d{1,3}',p.stem);return int(n[-1]) if n else None
def collect(paths):
 v=[];s=[]
 for path in paths:
  items=sorted(path.rglob('*')) if path.is_dir() else [path]
  for x in items:
   if x.is_file() and x.suffix.lower() in VIDEO:v.append(x)
   elif x.is_file() and x.suffix.lower() in {'.srt','.ass','.ssa'}:s.append(x)
 return v,s
def pairs(videos,subs):
 by={}
 for s in subs:
  if ep(s) is not None:by.setdefault(ep(s),[]).append(s)
 used=set();out=[]
 for v in videos:
  cand=[s for s in by.get(ep(v),[]) if s not in used]
  if cand:out.append((v,cand[0]));used.add(cand[0])
 return out
def find_alass():
 base=Path(os.environ.get('LOCALAPPDATA',Path.home()))/'MuseSubtitleAI'/'alass'
 found=list(base.rglob('alass.bat'))+list(base.rglob('alass-cli.exe'))
 return found[0] if found else None
def main():
 ap=argparse.ArgumentParser();ap.add_argument('engine',choices=['alass','ffsubsync']);ap.add_argument('inputs',nargs='+',type=Path);ap.add_argument('-o','--output-dir',type=Path,default=Path('synced-professional'));a=ap.parse_args()
 videos,subs=collect(a.inputs);matched=pairs(videos,subs)
 if not matched:print('No matching video/subtitle pairs found.',file=sys.stderr);return 2
 a.output_dir.mkdir(parents=True,exist_ok=True)
 venv=Path(os.environ.get('LOCALAPPDATA',Path.home()))/'MuseSubtitleAI'/'professional-venv'/'Scripts'
 alass=find_alass()
 if a.engine=='alass' and not alass:print('alass is not installed. Run install-professional-tools.bat first.',file=sys.stderr);return 2
 failures=0
 for i,(video,sub) in enumerate(matched,1):
  output=a.output_dir/f'{video.stem}{sub.suffix.lower()}'
  print(f'\n[{i}/{len(matched)}] {video.name}\nSubtitle: {sub.name}\nOutput: {output}',flush=True)
  if a.engine=='alass':cmd=[str(alass),str(video),str(sub),str(output),'--no-split']
  else:cmd=[str(venv/'ffs.exe'),str(video),'-i',str(sub),'-o',str(output)]
  result=subprocess.run(cmd)
  if result.returncode!=0:failures+=1;print(f'Failed with code {result.returncode}',file=sys.stderr)
 return 1 if failures else 0
if __name__=='__main__':raise SystemExit(main())
