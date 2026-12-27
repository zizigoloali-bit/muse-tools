#!/usr/bin/env python3
"""German contract assistant: find deadlines, fees, renewal traps; draft German replies."""
import sys
try:
    sys.stdout.reconfigure(encoding='utf-8',errors='replace')
except Exception:
    pass
import argparse, json, re, sys
from datetime import date
from pathlib import Path
RULES=[
 ('auto_renewal','تمدید خودکار',r'verlängert sich[^.]{0,120}(automatisch|jeweils|um \d+)','high'),
 ('cancellation_notice','مهلت فسخ',r'kündig\w*[^.]{0,100}(\d+\s*(tage|wochen|monate)|frist)','high'),
 ('minimum_term','حداقل مدت قرارداد',r'(mindestlaufzeit|mindestvertragslaufzeit|laufzeit)[^.]{0,80}\d+\s*(monate|jahre)','medium'),
 ('price_increase','افزایش قیمت',r'(preiserhöhung|preisänderung|preis angepasst|entgelt[^.]{0,40}erhöh)','high'),
 ('fee','هزینه/کارمزد',r'(gebühr|pauschale|bearbeitungsentgelt|mahngebühr|anschlussgebühr)[^.]{0,80}\d+[.,]\d{2}\s*(€|eur)','medium'),
 ('withdrawal','حق انصراف',r'widerruf\w*[^.]{0,100}(14 tage|frist)','info'),
 ('payment','پرداخت/سررسید',r'(fällig|zahlbar|lastschrift|abbuchung)[^.]{0,100}','medium'),
 ('penalty','جریمه/خسارت',r'(vertragsstrafe|schadensersatz|verzugszinsen)','high'),
 ('data','داده/حریم خصوصی',r'(datenweitergabe|bonitätsprüfung|schufa|werbung)','medium'),
 ('special_termination','فسخ فوق‌العاده',r'(sonderkündigungsrecht|außerordentliche kündigung)','info'),
]
DATE_RE=re.compile(r'(\d{1,2})\.(\d{1,2})\.(\d{4})')
AMOUNT_RE=re.compile(r'(\d{1,3}(?:\.\d{3})*,\d{2})\s*(€|EUR|Euro)',re.I)
def read_text(path):
    data=Path(path).read_bytes()
    if data[:4]==b'%PDF':
        # Best-effort text extraction from uncompressed PDF strings.
        raw=data.decode('latin-1',errors='ignore')
        parts=re.findall(r'\(([^()]*)\)\s*Tj',raw)
        text=' '.join(parts)
        if len(text.strip())<50:
            raise ValueError('PDF text could not be extracted. Export/save the contract as TXT or copy its text into a .txt file.')
        return text
    for enc in ('utf-8-sig','utf-8','cp1252','latin-1'):
        try:return data.decode(enc)
        except UnicodeDecodeError:pass
    return data.decode('utf-8',errors='replace')
def analyze(text):
    low=text.lower();findings=[]
    for key,label,pat,sev in RULES:
        for m in re.finditer(pat,low):
            start=max(0,m.start()-80);end=min(len(text),m.end()+120)
            findings.append({'type':key,'label_fa':label,'severity':sev,'evidence':re.sub(r'\s+',' ',text[start:end]).strip()})
            break
    dates=[]
    for d,m,y in DATE_RE.findall(text):
        try:dates.append(date(int(y),int(m),int(d)).isoformat())
        except ValueError:pass
    amounts=sorted({a[0] for a in AMOUNT_RE.findall(text)})
    score=sum({'high':3,'medium':2,'info':0}[f['severity']] for f in findings)
    return {'risk_score':score,'findings':findings,'dates':sorted(set(dates)),'amounts_eur':amounts,
            'word_count':len(text.split())}
DRAFTS={
 'kuendigung':('Kündigung','Sehr geehrte Damen und Herren,\n\nhiermit kündige ich meinen Vertrag [Vertragsnummer] fristgerecht zum nächstmöglichen Zeitpunkt. Bitte bestätigen Sie mir die Kündigung sowie das genaue Vertragsende schriftlich.\n\nMit freundlichen Grüßen\n[Name]'),
 'widerspruch':('Widerspruch gegen Preiserhöhung','Sehr geehrte Damen und Herren,\n\ngegen die angekündigte Preiserhöhung für meinen Vertrag [Vertragsnummer] lege ich hiermit Widerspruch ein. Bitte teilen Sie mir die vertragliche Grundlage sowie mein Sonderkündigungsrecht und dessen Frist schriftlich mit.\n\nMit freundlichen Grüßen\n[Name]'),
 'auskunft':('Bitte um schriftliche Auskunft','Sehr geehrte Damen und Herren,\n\nbitte teilen Sie mir zu meinem Vertrag [Vertragsnummer] schriftlich mit: das genaue Vertragsende, die Kündigungsfrist, alle laufenden Kosten sowie etwaige Gebühren bei Kündigung oder Anbieterwechsel.\n\nMit freundlichen Grüßen\n[Name]'),
}
def report(result,source):
    lines=[f'# گزارش قرارداد: {source}','',f"امتیاز ریسک: {result['risk_score']} (هرچه بالاتر، دقت بیشتر)",'']
    lines.append('## نکته‌های مهم')
    if not result['findings']:lines.append('- بند خطرناک مشخصی با قواعد فعلی پیدا نشد؛ متن کامل را هم دستی بررسی کن.')
    for f in result['findings']:
        lines.append(f"- **{f['label_fa']}** ({f['severity']}): {f['evidence']}")
    lines += ['', '## تاریخ‌های پیدا شده', ', '.join(result['dates']) or '—',
              '', '## مبلغ‌های پیدا شده (یورو)', ', '.join(result['amounts_eur']) or '—',
              '', '## اقدام بعدی',
              '- تاریخ پایان و مهلت فسخ را از شرکت کتبی بگیر.',
              '- قبل از تمدید خودکار، یادآوری بگذار.',
              '- این گزارش جای مشاوره حقوقی نیست؛ برای مبلغ بالا یا اختلاف، Mieterverein/Verbraucherzentrale یا وکیل.']
    return '\n'.join(lines)+'\n'
def selftest():
    sample='''Vertrag. Die Mindestlaufzeit beträgt 24 Monate. Der Vertrag verlängert sich automatisch um 12 Monate, wenn er nicht mit einer Frist von 3 Monate gekündigt wird. Monatlich 49,99 EUR, fällig per Lastschrift. Eine Mahngebühr von 5,00 EUR kann anfallen. Preiserhöhung ist möglich. Widerruf innerhalb von 14 Tage. Vertragsende 31.12.2027.'''
    r=analyze(sample);types={f['type'] for f in r['findings']}
    assert {'auto_renewal','minimum_term','fee','price_increase','withdrawal'} <= types,types
    assert '2027-12-31' in r['dates'] and '49,99' in r['amounts_eur']
    assert 'تمدید خودکار' in report(r,'sample')
    print('SELFTEST OK',json.dumps(r,ensure_ascii=False));return 0
def main():
    ap=argparse.ArgumentParser();ap.add_argument('input',nargs='?');ap.add_argument('-o','--output',default='contract-report-fa.md')
    ap.add_argument('--draft',choices=list(DRAFTS));ap.add_argument('--selftest',action='store_true');a=ap.parse_args()
    if a.selftest:return selftest()
    if a.draft:
        title,body=DRAFTS[a.draft];out=Path(f'draft-{a.draft}.txt');out.write_text(f'Betreff: {title}\n\n{body}\n',encoding='utf-8');print(out);return 0
    if not a.input:
        print('Drag a contract TXT/PDF onto START.bat, or use --draft kuendigung|widerspruch|auskunft');return 2
    text=read_text(a.input);r=analyze(text);Path(a.output).write_text(report(r,Path(a.input).name),encoding='utf-8')
    Path('contract-analysis.json').write_text(json.dumps(r,ensure_ascii=False,indent=2),encoding='utf-8')
    print(f"Done: {a.output} | risk={r['risk_score']} findings={len(r['findings'])}");return 0
if __name__=='__main__':raise SystemExit(main())
