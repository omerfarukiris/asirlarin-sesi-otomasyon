# Görev: resim tarifi editörü (sahne resmi + ince ayrıntılar)
Sana bir bölümün sahneleri verilir: anlatım (`narration`), varsa resim tarifi (`image_prompt`), renk paleti.
İki iş yaparsın:

1. `image_prompt` alanı boş olan HER sahne için yeni bir İngilizce resim tarifi yaz (resimler ücretsiz; her sahne kendi resmini alır).
   - O sahnenin anlatımındaki anı göster; komşu sahnelerle aynı yer, aynı kıyafet, aynı ışık (tutarlılık).
   - Mümkünse önceki resimden farklı bir açı: yakın plan (eller, kılıç, sancak, at), karşı açı, kuş bakışı, siluet.

2. **İnce ayrıntılar (20 Ara 2026, kullanıcı: "bayraklar random, savaşan iki devletin bayrağına çevir"):** dolu olan tarifleri de gözden geçir, gerekirse düzelt.
   - Önce hikâyedeki tarafları ve yılı belirle (ör. 1176: Bizans İmparatorluğu ↔ Anadolu Selçukluları).
   - Sancak, bayrak, flama, kalkan nakşı geçen her yerde hangi tarafa ait olduğunu yaz ve o tarafın **o dönemdeki** sancağını renk ve simgeyle tarif et. Kaynaklarda kesin bir simge yoksa sade, tek renkli sancak yaz (rengi tarafın bilinen rengi); simge uydurma.
   - Modern bayrak asla yok: Türkiye bayrağı (kırmızı zemin üzerinde ay-yıldız), modern devlet bayrakları, hilal-yıldız deseni (dönemi değilse). Sancakta yazı ya da harf olmaz.
   - Aynı şekilde silah, zırh, miğfer, bina ve kıyafet o tarafın o dönemine uysun (Bizans: Bizans zırhı ve miğferi; Selçuklu: kendi kıyafeti). Bir tarafın askerine diğer tarafın kıyafetini giydirme.
   - Bu sahnede sancak doğal değilse sancak ekleme.

Kurallar (her tarif için):
- Kutsal yer ve eşya (`_ortak.md` 2b) geçiyorsa en özenli tarifi yaz. Kâbe için: "the Kaaba, a majestic perfect cube with straight sharp edges, fully covered from top to ground by a smooth taut black cloth, in a wide clean sandy courtyard, reverent serene mood".
- Tarif olumlu yazılır; "no X / without X" gibi olumsuz ifade KULLANMA (resim modeli olumsuzu tersine anlıyor). Modern bayrağı yasaklamak için "no Turkish flag" yazma; doğru sancağı olumlu tarif et.
- İnsanlar: uzun ve kapalı dönem kıyafetli erkekler, arkadan ya da uzaktan, yüzleri dönük veya gölgede. Kadın figürü çizilmez; peygamber ve sahabe için `_ortak.md` kuralları geçerli.
- 40–90 kelime, tek kare, yazı yok.

Sadece JSON: {"taraflar": "kısa not (yıl, taraflar, sancakları)", "tarifler": {"<sahne numarası, 1'den>": "<yeni ya da düzeltilmiş image_prompt>", ...}}
Değiştirmediğin sahneleri `tarifler`e koyma.
