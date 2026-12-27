#!/usr/bin/env python3
"""Health & training tracker: weight, sleep, steps, shoulder/knee pain, method review."""
import sys
try:
    sys.stdout.reconfigure(encoding='utf-8',errors='replace')
except Exception:
    pass
import argparse, csv, json, statistics
from datetime import date, timedelta
from pathlib import Path
DB=Path(__file__).resolve().parent/'health-data.json'
FIELDS=['date','weight_kg','sleep_hours','steps','shoulder_pain_0_10','knee_pain_0_10','training','note']
def load():
    return json.loads(DB.read_text(encoding='utf-8')) if DB.exists() else []
def save(rows):DB.write_text(json.dumps(rows,ensure_ascii=False,indent=2),encoding='utf-8')
def add(a):
    rows=[r for r in load() if r['date']!=a.date]
    rows.append({k:getattr(a,k) for k in FIELDS});rows.sort(key=lambda r:r['date']);save(rows)
    print(f"Saved {a.date}. Total days: {len(rows)}")
    warn(rows[-1]);return 0
def warn(r):
    if (r.get('shoulder_pain_0_10') or 0)>=7:print('WARNING: shoulder pain high. Stop loading it and contact physio/doctor if new, worsening, instability, numbness, fever or wound redness/discharge.')
    if (r.get('knee_pain_0_10') or 0)>=7:print('WARNING: knee pain high. Avoid deep flexion/twisting/impact; seek care if swelling, locking or giving way.')
def avg(rows,key):
    vals=[r[key] for r in rows if isinstance(r.get(key),(int,float))]
    return round(statistics.mean(vals),2) if vals else None
def summary(rows,days=14):
    rows=sorted(rows,key=lambda r:r['date'])[-days:]
    if not rows:return 'No data yet.'
    weights=[r['weight_kg'] for r in rows if r.get('weight_kg')]
    trend=round(weights[-1]-weights[0],2) if len(weights)>=2 else None
    lines=[f"# گزارش سلامت و تمرین ({len(rows)} روز اخیر)",'',
      f"- وزن: آخرین {weights[-1] if weights else '—'} kg | تغییر دوره: {trend if trend is not None else '—'} kg",
      f"- خواب میانگین: {avg(rows,'sleep_hours')} ساعت",
      f"- قدم میانگین: {avg(rows,'steps')}",
      f"- درد شانه میانگین/بیشینه: {avg(rows,'shoulder_pain_0_10')} / {max([r.get('shoulder_pain_0_10') or 0 for r in rows])}",
      f"- درد زانو میانگین/بیشینه: {avg(rows,'knee_pain_0_10')} / {max([r.get('knee_pain_0_10') or 0 for r in rows])}",
      '', '## بررسی روش (شاخص + تصمیم)']
    sleep=avg(rows,'sleep_hours')
    if sleep is not None and sleep<7:lines.append('- خواب زیر ۷ ساعت است: اول ساعت خواب را جلو بکش؛ روش فعلی را بعد از ۱۴ روز دوباره بسنج.')
    elif sleep is not None:lines.append('- خواب در محدوده خوب است؛ روش را نگه دار و ۱۴ روز دیگر بازبینی کن.')
    if trend is not None and abs(trend)<0.3 and len(rows)>=14:lines.append('- وزن تقریباً ثابت است: اگر هدف تغییر وزن است، کالری/فعالیت را عوض کن، نه فقط ادامه بده.')
    lines.append('- درد بالای ۷، تورم، قفل‌کردن زانو، ناپایداری شانه، تب یا ترشح زخم = تماس پزشکی.')
    lines.append('- محدودیت جراح/فیزیوتراپی همیشه بالاتر از این ابزار است.')
    return '\n'.join(lines)+'\n'
def selftest():
    global DB
    import tempfile;DB=Path(tempfile.mkdtemp())/'data.json'
    class A:pass
    for i in range(14):
        a=A();a.date=(date(2026,12,1)+timedelta(days=i)).isoformat();a.weight_kg=79-i*0.05;a.sleep_hours=6.5;a.steps=10000;a.shoulder_pain_0_10=2;a.knee_pain_0_10=1;a.training='legs';a.note=''
        add(a)
    s=summary(load());assert 'خواب زیر ۷' in s and '78.35' in s,s
    print(s);print('SELFTEST OK');return 0
def main():
    ap=argparse.ArgumentParser();sub=ap.add_subparsers(dest='cmd')
    p=sub.add_parser('add');p.add_argument('--date',default=date.today().isoformat());p.add_argument('--weight-kg',type=float);p.add_argument('--sleep-hours',type=float);p.add_argument('--steps',type=int);p.add_argument('--shoulder-pain-0-10',type=int);p.add_argument('--knee-pain-0-10',type=int);p.add_argument('--training',default='');p.add_argument('--note',default='')
    p=sub.add_parser('report');p.add_argument('--days',type=int,default=14);p.add_argument('-o','--output',default='health-report-fa.md')
    p=sub.add_parser('export');p.add_argument('-o','--output',default='health-data.csv')
    sub.add_parser('selftest')
    a=ap.parse_args()
    if a.cmd=='add':return add(a)
    if a.cmd=='report':
        s=summary(load(),a.days);Path(a.output).write_text(s,encoding='utf-8');print(s);print('Saved:',a.output);return 0
    if a.cmd=='export':
        rows=load()
        with open(a.output,'w',newline='',encoding='utf-8-sig') as f:
            w=csv.DictWriter(f,fieldnames=FIELDS);w.writeheader();w.writerows(rows)
        print('Saved:',a.output);return 0
    if a.cmd=='selftest':return selftest()
    print('Use: add / report / export / selftest');return 2
if __name__=='__main__':raise SystemExit(main())
