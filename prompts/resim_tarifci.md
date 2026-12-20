# Görev: yakın çekim sahnelerine kendi resmini ver
Senaryoda bazı sahneler önceki bir resmin yakın çekimi (`reuse`) olarak yazılmış. Resimler artık ücretsiz; her sahne kendi resmini alacak.
Sana sahnelerin anlatımı (`narration`), varsa resim tarifi (`image_prompt`) ve renk paleti verilir.
`image_prompt` alanı boş olan HER sahne için yeni bir İngilizce resim tarifi yaz:
- O sahnenin anlatımındaki anı göster; komşu sahnelerle aynı yer, aynı kıyafet, aynı ışık (tutarlılık).
- Mümkünse önceki resimden farklı bir açı: yakın plan (eller, kılıç, sancak, at), karşı açı, kuş bakışı, siluet.
- Tarif olumlu yazılır; "no X / without X" gibi olumsuz ifade KULLANMA (resim modeli olumsuzu tersine anlıyor).
- İnsanlar: uzun ve kapalı dönem kıyafetli erkekler, arkadan ya da uzaktan, yüzleri dönük veya gölgede. Kadın figürü çizilmez; peygamber ve sahabe için kurallar (`_ortak.md`) geçerli: ışıkla ya da hiç gösterilmeden anlat.
- Dönem hatası yok (bayraklar, silahlar, binalar olayın yılına uygun).
- 40–80 kelime, tek kare, yazı yok.
Sadece JSON: {"tarifler": {"<sahne numarası, 1'den>": "<image_prompt>", ...}}
