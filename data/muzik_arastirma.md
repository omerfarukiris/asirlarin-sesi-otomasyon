# Müzik araştırması — 8 Aralık 2026

Kullanıcı isteği: "müziğe önem ver, rakipleri incele, hangi müzikler beğenilir, benim şarkılarımı incele".

## Yöntem
- Rakipler: 9 hesabın son ~60 Reels'i Graph API (business_discovery) ile çekildi.
  - 20 video seçildi: en çok izlenen hikâye videoları ve karşılaştırma için en az izlenen 4 video.
  - Müzik, Gemini 3.5 Flash ile dinlenip analiz edildi (çalgı, makam, tempo, ses seviyesi, değişim).
- Kullanıcının 17 şarkısı ve Instagram API kataloğundan 56 parça aynı yöntemle dinlendi.
- Maliyet yaklaşık 0,6 $.
- Ham sonuçlar kalıcı değil: scratchpad/muzik/.

## Rakiplerde ortak kalıp (1–3,7 milyon izlenen videolar)
- **Çalgılar:** neredeyse hepsinde ney + yaylı grup (keman/çello) + koro ya da zikir mırıltısı + yumuşak synth pad. Bazılarında kanun, ud, duduk, kudüm/bendir.
- **Makam:** çoğunlukla Kürdi ve Hicaz, bazen Nihavend/Uşşak (minör, dramatik).
- **Tempo:** yavaş–orta. Hüzünlü kıssalarda yavaş, savaş/fetih anlatımında orta tempo ve epik vurmalılar.
- **Ses seviyesi:** konuşmanın 12–15 dB altında. Müzik hiç öne çıkmıyor ama hep var.
- **Dinamik:** başta sakin ney/pad. Hikâyenin dönüm noktasında yaylılar ve vurmalılar yükseliyor. Dua ve kapanış anında müzik sadeleşiyor, ney öne çıkıyor.
- **Tanınan eser:** Neredeyse hiçbirinde bilinen bir eser tespit edilmedi; çoğu "dizi müziği tarzı" sinematik fon.
  - Mehter yalnızca bir videoda var.
  - Sözlü şarkı neredeyse yok.
- **Önemli:** En az izlenen videolarda da aynı tarz müzik var. Yani müzik izlenmeyi tek başına belirlemiyor. Asıl fark konu ve ilk saniyeler. Müzik "doğru tarzda olmalı", ama tek başına viral yapmıyor.

## Kullanıcının zevki (17 şarkı)
- **Tarz:** Doğu ağırlıklı, epik/iddialı dizi müzikleri (Diriliş Ertuğrul, Kuruluş Osman, Payitaht tarzı).
- **Makam ve tempo:** çoğunlukla Hicaz/Nihavend, orta tempo (~90–118 BPM).
- **Çalgılar ve vokal:** ud, ney, kanun, yaylılar, koro mırıltısı. Söz istemiyor.
- **Kullanıcının beğenmedikleri:**
  - Mehter
  - Batı tarzı epik/EDM
  - İngilizce sözlü şarkılar
  - "Dervish – Mike Block" (8 Ara: "kötü")

## Instagram API kataloğu
- Katalog, uluslararası bir hazır müzik kütüphanesi. Türk dizi müzikleri (Ertuğrul, Kuruluş, Payitaht) YOK.
- Kullanıcının tarzına en yakın sanatçılar:
  - Mike Block: Osmanlı eserleri (peşrev, longa, sirto, türkü düzenlemeleri)
  - Loga Ramin Torkian
  - Azam Ali
  - Jim Santi Owen / Yair Dalal (taksimler)
  - Symphonic Planet
- Yalnızca bu katalogdaki parçalar API ile "ayrı katman" olarak eklenebilir (`tools/audio_search.py` ile aranır). Ekleme henüz canlıda test edilmedi.
- **Gemini puanları ayırt edici değil.** Neredeyse her doğu parçasına 8–9 veriyor; Dervish de yüksek puan aldı. Son karar kullanıcının kulağı.
- **Kullanıcıya dinletilen yeni adaylar (8 Ara):**
  - Ince Giyerim Ince, Maghreb, Inner Light, Istanbul Sunset (Sinan Cem Eroğlu)
  - Laconia, Cathedrals Of Light, Battle Of Jagrane, Great Victory Will Be Ours
  - The Last Pharaoh, Warrior, Divine Victory, Aurora, Cencen Kizi
- **Elenen (Batı tarzı):** Ritual, Epica, Battle (Sam Marshall), Seraphim, Ummeed.

## Uygulanabilecek kurallar (kullanıcı onayı bekliyor)
1. **Seviye:** Müzik konuşmanın 12–15 dB altında olsun. Bugünkü -30 LUFS yaklaşık bu seviye.
2. **Dinamik:** Dönüm noktası sahnesinde müzik +3 dB yükselsin. Dua ve son cümlede ney kalsın ya da müzik sadeleşsin.
3. **Duygu ve makam:**
   - Hüzünlü kıssa: Kürdi/Hicaz, yavaş, ney ağırlıklı.
   - Savaş ve fetih: orta tempo, vurmalılar ve koro.
4. **Ne kullanılmasın:** sözlü şarkı, mehter, Batı EDM/epik.
