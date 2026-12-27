import re,sys,os,json,urllib.request,pathlib
MODEL=os.environ.get('OLLAMA_MODEL','qwen3:14b'); URL=os.environ.get('OLLAMA_URL','http://127.0.0.1:11434/api/chat')
GLOSSARY='Xuanming Sect=فرقه شوان‌مینگ; Black Grim Reaper=عزرائیل سیاه; White Grim Reaper=عزرائیل سفید; Li Xingyun=لی شینگ‌یون; Lu Linxuan=لو لین‌شوان; Ji Ruxue=جی رو‌شوئه; Zhang Zifan=ژانگ زی‌فان; Yuan Tiangang=یوان تیان‌گانگ; Yang Shuzi=یانگ شو‌زی; Bu Liang Ren=آدم‌بدها; Dragon Sword/Longquan Sword=شمشیر لونگ‌چوان; Tongwen Guan=تونگ‌ون‌گوان; Huanyin Sect=فرقه هوان‌یین; Meng Po=منگ پو; Yanjun=یان‌جون'
def parse(p):
 t=pathlib.Path(p).read_text(encoding='utf-8-sig',errors='replace'); cues=[]
 for m in re.finditer(r'(\d+:\d+:\d+,\d+ --> \d+:\d+:\d+,\d+)\n(.*?)(?=\n\n|\Z)',t,re.S): cues.append([m.group(1),m.group(2).strip()])
 return cues
def ask(lines,context):
 prompt=f'''Translate these English anime subtitle lines into fluent natural Persian. Preserve meaning, tone, emotion and martial-arts atmosphere. Use this glossary exactly: {GLOSSARY}. Do not add explanations or notes. Keep each translation short enough for subtitles, maximum two lines. Return ONLY a JSON array of exactly {len(lines)} strings, in the same order.\nPrevious context (do not translate): {context}\nLines:\n'''+'\n'.join(f'{i+1}. {x}' for i,x in enumerate(lines))
 data=json.dumps({'model':MODEL,'stream':False,'format':'json','messages':[{'role':'user','content':prompt}],'options':{'temperature':0.2}}).encode()
 req=urllib.request.Request(URL,data=data,headers={'Content-Type':'application/json'})
 with urllib.request.urlopen(req,timeout=600) as r: out=json.loads(r.read())['message']['content']
 arr=json.loads(out)
 if isinstance(arr,dict): arr=next(v for v in arr.values() if isinstance(v,list))
 if len(arr)!=len(lines): raise ValueError(f'count {len(arr)} != {len(lines)}')
 return [str(x).strip() for x in arr]
def main():
 src=sys.argv[1]; cues=parse(src); cache=pathlib.Path(src+'.fa-cache.json')
 done=json.loads(cache.read_text(encoding='utf-8')) if cache.exists() else {}
 batch=25
 for start in range(0,len(cues),batch):
  key=str(start)
  if key not in done:
   lines=[c[1].replace('\n',' ') for c in cues[start:start+batch]]
   context=' | '.join(c[1].replace('\n',' ') for c in cues[max(0,start-3):start])
   for attempt in range(3):
    try: done[key]=ask(lines,context); break
    except Exception as e:
     print('retry',start,e,flush=True)
     if attempt==2: done[key]=[ask([x],context)[0] for x in lines]
   cache.write_text(json.dumps(done,ensure_ascii=False),encoding='utf-8')
  print(f'{min(start+batch,len(cues))}/{len(cues)}',flush=True)
 out=pathlib.Path(src).with_suffix('.fa.srt')
 with out.open('w',encoding='utf-8') as f:
  i=1
  for start in range(0,len(cues),batch):
   for (timing,_),text in zip(cues[start:start+batch],done[str(start)]):
    f.write(f'{i}\n{timing}\n{text}\n\n');i+=1
 print('Done:',out)
if __name__=='__main__':main()
