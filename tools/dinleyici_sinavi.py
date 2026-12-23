import json,subprocess,sys,re
m=open(sys.argv[1]).read().strip(); C=[c.strip() for c in re.findall(r'[^.!?…]+(?:[.!?…]+[”"]?)+',m.replace('\n',' '))]
n='\n'.join(f'{i+1}. {c}' for i,c in enumerate(C))
P=["""Bir dinleyicinin zihnini taklit et. Konuyu hiç bilmiyorsun, metni bir kez kulakla dinliyorsun, geri saramazsın. Cümleleri sırayla oku; her cümlede YALNIZ o ana kadar duyduklarını kullan. Şu durumlarda işaretle: (a) kim olduğu bilinmeyen biri, (b) zaman/yer/kişi birden değişti ve önceki cümleden beklenmiyordu, (c) 'bu neden oldu?' sorusunun cevabı yok, (d) benzetme olaydan önce geldi ve anlaşılmadı, (e) zamir/özne belirsiz. Sorun yoksa boş liste ver; sorun uydurma. JSON: {"sorunlar":[{"cumle":0,"tur":"a-e","ne_dusundum":"","duzeltme":""}],"bitince_hikayeyi_iki_cumlede_anlat":"","anlasilirlik_10":0,"merak_10":0}""",
"""İki metni karşılaştıran bir kurgu ustasısın. Aşağıdaki seslendirme metninde akışı ve gerilimi değerlendir: her cümle öncekinin doğal devamı mı? Ders kitabı gibi kalan, düz ya da gereksiz cümle hangisi? Tarihî olguyu değiştirme, 'rivayete göre' ekleme, zamanı düz tut (geri dönüş yok). Toplam 175 kelimeyi geçmeyecek küçük düzeltmeler öner. JSON: {"duz_kalan":[{"cumle":0,"neden":""}],"oneriler":[{"cumle":0,"yeni":""}],"akis_10":0,"gerilim_10":0}"""]
from concurrent.futures import ThreadPoolExecutor
def s(p): return json.loads(subprocess.run(["claude","-p","--output-format","json","--model","opus","--allowedTools",""],input=p+"\n\nMETİN:\n"+n,capture_output=True,text=True,timeout=112).stdout)["result"]
print(len(m.split()),'kelime',len(C),'cümle')
with ThreadPoolExecutor(2) as ex:
    for a in ex.map(s,P): print('-----'); print(a)
print(n)
