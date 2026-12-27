#!/usr/bin/env python3
"""Contract & deal watcher: deadlines + total-cost comparison, alert only if truly better."""
import sys
try:
    sys.stdout.reconfigure(encoding='utf-8',errors='replace')
except Exception:
    pass
import argparse, json
from datetime import date
from pathlib import Path
DB=Path(__file__).resolve().parent/'contracts.json'
def load():return json.loads(DB.read_text(encoding='utf-8')) if DB.exists() else []
def save(x):DB.write_text(json.dumps(x,ensure_ascii=False,indent=2),encoding='utf-8')
def total(monthly,months,upfront=0,bonus=0):return round(monthly*months+upfront-bonus,2)
def add(a):
    rows=[r for r in load() if r['name']!=a.name]
    rows.append({'name':a.name,'provider':a.provider,'monthly':a.monthly,'months':a.months,'upfront':a.upfront,'bonus':a.bonus,'end_date':a.end_date,'cancel_by':a.cancel_by})
    save(rows);print(f"Saved {a.name}: total {total(a.monthly,a.months,a.upfront,a.bonus)} EUR / {a.months} months");return 0
def check(rows,today=None,within=60):
    today=today or date.today();alerts=[]
    for r in rows:
        for field,label in [('cancel_by','مهلت فسخ'),('end_date','پایان قرارداد')]:
            if r.get(field):
                d=date.fromisoformat(r[field]);days=(d-today).days
                if days<0:alerts.append(f"گذشته: {label} {r['name']} ({r[field]})")
                elif days<=within:alerts.append(f"{label} {r['name']}: {days} روز دیگر ({r[field]})")
    return alerts
def compare(current,offers,min_saving=50):
    cur=total(current['monthly'],current['months'],current.get('upfront',0),current.get('bonus',0))
    ranked=[]
    for o in offers:
        t=total(o['monthly'],o['months'],o.get('upfront',0),o.get('bonus',0))
        # normalize to current contract length
        t_norm=round(t/o['months']*current['months'],2)
        ranked.append({**o,'total':t,'normalized_total':t_norm,'saving_vs_current':round(cur-t_norm,2)})
    ranked.sort(key=lambda x:x['normalized_total'])
    best=ranked[0] if ranked else None
    verdict='پیشنهاد واقعاً بهتر پیدا نشد؛ عوض نکن.' if not best or best['saving_vs_current']<min_saving else f"پیشنهاد بهتر: {best['name']} با صرفه‌جویی تقریبی {best['saving_vs_current']} یورو در دوره مشابه."
    return {'current_total':cur,'ranked':ranked,'verdict_fa':verdict}
def report(rows):
    lines=['# نگهبان قرارداد و پیشنهادها','']
    for r in rows:
        lines.append(f"- {r['name']} ({r.get('provider','')}): ماهانه {r['monthly']} یورو، مجموع {total(r['monthly'],r['months'],r.get('upfront',0),r.get('bonus',0))} یورو / {r['months']} ماه، پایان {r.get('end_date') or '—'}، فسخ تا {r.get('cancel_by') or '—'}")
    lines+=['','## هشدارها']+([f'- {a}' for a in check(rows)] or ['- هشدار نزدیکی نیست.'])
    return '\n'.join(lines)+'\n'
def selftest():
    cur={'name':'current','monthly':67,'months':24,'upfront':0,'bonus':0,'end_date':'2027-12-31','cancel_by':'2027-09-30'}
    offers=[{'name':'cheap-trap','monthly':20,'months':12,'upfront':600,'bonus':0},{'name':'good','monthly':40,'months':24,'upfront':0,'bonus':100}]
    r=compare(cur,offers);assert r['ranked'][0]['name']=='good' and 'بهتر' in r['verdict_fa'],r
    alerts=check([cur],today=date(2027,9,1),within=60);assert alerts and 'مهلت فسخ' in alerts[0]
    print(json.dumps(r,ensure_ascii=False,indent=2));print('SELFTEST OK');return 0
def main():
    ap=argparse.ArgumentParser();sub=ap.add_subparsers(dest='cmd')
    p=sub.add_parser('add');p.add_argument('name');p.add_argument('--provider',default='');p.add_argument('--monthly',type=float,required=True);p.add_argument('--months',type=int,default=24);p.add_argument('--upfront',type=float,default=0);p.add_argument('--bonus',type=float,default=0);p.add_argument('--end-date');p.add_argument('--cancel-by')
    p=sub.add_parser('compare');p.add_argument('current');p.add_argument('--offer',action='append',required=True,help='name:monthly:months:upfront:bonus');p.add_argument('--min-saving',type=float,default=50)
    p=sub.add_parser('report');p.add_argument('-o','--output',default='deal-report-fa.md')
    sub.add_parser('selftest');a=ap.parse_args()
    if a.cmd=='add':return add(a)
    if a.cmd=='compare':
        cur=next((r for r in load() if r['name']==a.current),None)
        if not cur:print('Contract not found:',a.current);return 2
        offers=[]
        for o in a.offer:
            n,m,mo,u,b=o.split(':');offers.append({'name':n,'monthly':float(m),'months':int(mo),'upfront':float(u),'bonus':float(b)})
        r=compare(cur,offers,a.min_saving);print(json.dumps(r,ensure_ascii=False,indent=2));print(r['verdict_fa']);return 0
    if a.cmd=='report':
        s=report(load());Path(a.output).write_text(s,encoding='utf-8');print(s);return 0
    if a.cmd=='selftest':return selftest()
    print('Use: add / compare / report / selftest');return 2
if __name__=='__main__':raise SystemExit(main())
