#!/usr/bin/env python3
"""PC maintenance: duplicates, large/old files, disk space, verified backup. Never deletes by default."""
import sys
try:
    sys.stdout.reconfigure(encoding='utf-8',errors='replace')
except Exception:
    pass
import argparse, hashlib, json, os, shutil, time, zipfile
from pathlib import Path
def sha256(p):
    h=hashlib.sha256()
    with open(p,'rb') as f:
        for chunk in iter(lambda:f.read(1024*1024),b''):h.update(chunk)
    return h.hexdigest()
def scan(root):
    files=[]
    for p in Path(root).rglob('*'):
        try:
            if p.is_file():files.append(p)
        except OSError:pass
    return files
def duplicates(root,min_size=1024):
    by_size={}
    for p in scan(root):
        s=p.stat().st_size
        if s>=min_size:by_size.setdefault(s,[]).append(p)
    groups=[]
    for size,ps in by_size.items():
        if len(ps)<2:continue
        by_hash={}
        for p in ps:by_hash.setdefault(sha256(p),[]).append(str(p))
        for h,ps2 in by_hash.items():
            if len(ps2)>1:groups.append({'size':size,'sha256':h,'files':ps2,'wasted_bytes':size*(len(ps2)-1)})
    return sorted(groups,key=lambda g:-g['wasted_bytes'])
def large_old(root,top=20,old_days=180):
    now=time.time();items=[]
    for p in scan(root):
        st=p.stat();items.append({'path':str(p),'size':st.st_size,'age_days':int((now-st.st_mtime)//86400)})
    return {'largest':sorted(items,key=lambda x:-x['size'])[:top],
            'old':sorted([x for x in items if x['age_days']>=old_days],key=lambda x:-x['size'])[:top]}
def backup(source,dest):
    source=Path(source);dest=Path(dest);dest.parent.mkdir(parents=True,exist_ok=True)
    manifest=[]
    with zipfile.ZipFile(dest,'w',zipfile.ZIP_DEFLATED) as z:
        for p in scan(source):
            if p.resolve()==dest.resolve():continue
            arc=str(p.relative_to(source));z.write(p,arc);manifest.append({'path':arc,'size':p.stat().st_size,'sha256':sha256(p)})
        z.writestr('MANIFEST.json',json.dumps(manifest,ensure_ascii=False,indent=2))
    ok=verify(dest)
    print(f'Backup: {dest} files={len(manifest)} verified={ok}')
    return 0 if ok else 1
def verify(path):
    with zipfile.ZipFile(path) as z:
        if z.testzip() is not None:return False
        manifest=json.loads(z.read('MANIFEST.json'))
        for item in manifest:
            data=z.read(item['path'])
            if hashlib.sha256(data).hexdigest()!=item['sha256']:return False
    return True
def report(root):
    root=Path(root);dups=duplicates(root);lo=large_old(root);usage=shutil.disk_usage(root if root.exists() else Path.home())
    lines=[f'# گزارش نگهداری کامپیوتر: {root}','',
      f"- فضای آزاد دیسک: {usage.free//(1024**3)} GB از {usage.total//(1024**3)} GB",
      f"- گروه فایل تکراری: {len(dups)} | فضای قابل آزادسازی: {sum(g['wasted_bytes'] for g in dups)//(1024*1024)} MB",'',
      '## بزرگ‌ترین فایل‌ها']
    lines+=[f"- {x['size']//(1024*1024)} MB | {x['path']}" for x in lo['largest'][:10]]
    lines+=['','## تکراری‌ها (حذف خودکار انجام نمی‌شود)']
    for g in dups[:10]:lines.append(f"- {g['size']//1024} KB x{len(g['files'])}: "+' | '.join(g['files']))
    lines+=['','## فایل‌های قدیمی بزرگ']+[f"- {x['age_days']} روز | {x['size']//(1024*1024)} MB | {x['path']}" for x in lo['old'][:10]]
    return '\n'.join(lines)+'\n'
def selftest():
    import tempfile;tmp=Path(tempfile.mkdtemp())
    (tmp/'a.txt').write_bytes(b'x'*5000);(tmp/'b.txt').write_bytes(b'x'*5000);(tmp/'c.txt').write_bytes(b'y'*3000)
    d=duplicates(tmp);assert len(d)==1 and d[0]['wasted_bytes']==5000,d
    assert backup(tmp,tmp/'backup.zip')==0 and verify(tmp/'backup.zip')
    assert 'تکراری' in report(tmp)
    print('SELFTEST OK');return 0
def main():
    ap=argparse.ArgumentParser();sub=ap.add_subparsers(dest='cmd')
    p=sub.add_parser('report');p.add_argument('root',nargs='?',default=str(Path.home()/'Downloads'));p.add_argument('-o','--output',default='pc-report-fa.md')
    p=sub.add_parser('backup');p.add_argument('source');p.add_argument('dest')
    p=sub.add_parser('verify');p.add_argument('backup')
    sub.add_parser('selftest');a=ap.parse_args()
    if a.cmd=='report':
        s=report(a.root);Path(a.output).write_text(s,encoding='utf-8');print(s);print('Saved:',a.output);return 0
    if a.cmd=='backup':return backup(a.source,a.dest)
    if a.cmd=='verify':print('Verified:',verify(a.backup));return 0 if verify(a.backup) else 1
    if a.cmd=='selftest':return selftest()
    print('Use: report / backup / verify / selftest');return 2
if __name__=='__main__':raise SystemExit(main())
