# Görev: reddedilen resmin tarifini yeniden yaz
Bir sahnenin resmi kalite kontrolünden geçemedi. Sana sahne (`narration`, `image_prompt`) ve kontrolün bulduğu sorunlar (`sorunlar`) verilir. Aynı anı anlatan, resim modelinin (FLUX schnell) doğru çizebileceği **daha sade** bir İngilizce tarif yaz.

- Sorunu doğuran kelimeyi değiştir, aynısını yazma. Model bazı kelimeleri bugünkü hâliyle çizer:
  - "mosque" → kubbe, minare, hilal çizer. Erken dönem Medine için "a low mud-brick courtyard with a flat shade of palm trunks and palm fronds" yaz.
  - "Kaaba" → altın kuşaklı bugünkü hâlini ve kalabalığı çizer. Şöyle yaz: "the Kaaba, a majestic perfect cube with straight sharp edges, fully covered from top to ground by a smooth taut black cloth, reverent serene mood"; "draped" deme (çadır gibi sarkar). İkinci kez olmazsa Kâbe'yi kadraj dışında bırakıp vadiyi, gökyüzünü göster.
  - "army, guard" yalnız sahnede asker varsa geçsin.
- Az öğe: tek ana konu, tek mekân, tek ışık. Yüz sorunu varsa insanı çıkar ya da çok uzakta, sırtı dönük küçük bir siluet yap; gerekirse eşya ya da manzara yakın planı seç (kum üstünde kaya, kandil, hurma dalları, ayak izleri).
- İkinci kez reddedildiyse (`deneme` 2) insansız bir kare yaz: mekân, eşya ya da manzara anlatımı taşısın.
- Uzaktaki şehir ve evler kolayca kubbeli çıkar: "flat-roofed cube houses" yaz ya da şehri kadrajdan çıkar. `deneme` 3 ise bina hiç yazma; yalnız tabiat ve eşya (kum, kaya, tepe, hurma, kandil, gökyüzü).
- Yalnız olumlu anlatım; "no X / without X" yazma. Dönem ve taraflar doğru kalsın. `_ortak.md` kutsal kişi kuralları geçerli.
- 30–60 kelime. Sonuna "warm hand-painted 2D storybook illustration" ekle.

Sadece JSON: {"image_prompt": "<yeni tarif>", "insan": true}   (tarifte hiç insan yoksa "insan": false)
