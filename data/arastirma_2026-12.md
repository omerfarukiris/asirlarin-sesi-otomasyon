# Anlatım araştırması — 6 Aralık 2026

Yöntem:
- Hesaplar Instagram'da arandı.
- Takipçi ve izlenme sayıları Instagram Graph API (business_discovery) ile 6 Aralık 2026'da alındı.
- Her video Gemini 3.5 Flash'a izletilip dinletildi. Kelimesi kelimesine metin ve yapı analizi çıkarıldı.
- Ham analizler: `scratchpad/arastirma/analiz_*.json`. Kalıcı değil; özet bu dosyada.

## İncelenen hesaplar (yapay zekâ görselli kıssa ve tarih anlatımı)
| Hesap | Takipçi | Not |
|---|---|---|
| [@islamkahramanlari](https://www.instagram.com/islamkahramanlari/) | 101.282 | 2D animasyon, insan sesi |
| [@sohbetiklimi](https://www.instagram.com/sohbetiklimi/) | 66.012 | 2D animasyon, kıssa ve siyer testleri |
| [@birkissabirayet](https://www.instagram.com/birkissabirayet/) | 44.490 | Kıssa ve testler, uygulama tanıtımı |
| [@kissadananimasyon](https://www.instagram.com/kissadananimasyon/) | 42.867 | "Kıssadan Hisse", yapay zekâ sesi (kullanıcı referansı) |
| [@kissa.app](https://www.instagram.com/kissa.app/) | 30.306 | Kıssa ve testler, yapay zekâ sesi |
| [@ayetleanla](https://www.instagram.com/ayetleanla/) | 23.494 | Ayet ve kıssa |
| [@bir_kissa](https://www.instagram.com/bir_kissa/) | 172.312 | Çoğu dua ve öğüt videosu; kıssa videoları uzun (2–3 dk) |
| [@tesaduf.yoktur](https://www.instagram.com/tesaduf.yoktur/) | 121.199 | Kullanıcı referansı. Ayetlerin hareketli yazıyla anlatımı, hikâye değil. Videoları API'den indirilemedi, sadece izlendi |

Elenenler:
- @sahabe_mektebi (226 bin): yerinde çekim, konuşmacılı. Bizim tarzımız değil.
- @osmanlitarihi_ (216 bin) ve @osmanli.rehberi (75 bin): neredeyse hiç Reels yok.
- 100 bin üstünde bize benzeyen yalnızca 3 hesap bulundu (@islamkahramanlari, @bir_kissa, @tesaduf.yoktur). Kullanıcı 20 bin üstünü de kabul etti.

## En öğretici Reels'ler (izlenme, süre)
**Yüksek izlenenler:**
- @kissadananimasyon:
  - [Hz. Yunus](https://www.instagram.com/reel/DgX8C1no3OY/): 3,64 milyon, 91 sn
  - [Halid bin Velid](https://www.instagram.com/reel/Dfzl8ZBq71U/): 1,96 milyon, 69 sn
  - [Talha / Uhud](https://www.instagram.com/reel/Dfjpb0_III_/): 1,26 milyon, 80 sn
  - [Selahaddin](https://www.instagram.com/reel/DgNIB8vI975/): 1,09 milyon, 87 sn
- @sohbetiklimi:
  - [Mağaradaki üç kişi](https://www.instagram.com/reel/DfzxxTJoSp9/): 1,29 milyon, 117 sn
  - [Ebu Dücane](https://www.instagram.com/reel/DfxKZKuo532/): 786 bin, 87 sn
- @ayetleanla: [Mus'ab](https://www.instagram.com/reel/DeexMkatieP/): 1,81 milyon, 110 sn
- @birkissabirayet: [Yunus, gemi](https://www.instagram.com/reel/DgCsQauxLAG/): 697 bin, 88 sn
- @kissa.app: [Talha / Uhud](https://www.instagram.com/reel/Dfocp66xzAK/): 615 bin, 106 sn
- @islamkahramanlari:
  - [Zahir](https://www.instagram.com/reel/Dfzx-8nxUxN/): 434 bin, 46 sn
  - [Mus'ab](https://www.instagram.com/reel/Dfw7joXxZ_L/): 338 bin, 52 sn

**Düşük izlenenler (karşılaştırma):**
- @kissa.app [Hz. Yunus](https://www.instagram.com/reel/DgiE8iBoPhY/): 14 bin. Açılışı @kissadananimasyon'un 3,6 milyonluk videosuyla neredeyse aynı ("Hz. Yûnus öyle bir peygamberdi ki").
- @kissa.app [Şeytan ve abid](https://www.instagram.com/reel/DgZvQU5oaos/): 15 bin
- @islamkahramanlari [Bilal'in nöbeti](https://www.instagram.com/reel/DgnDK_9xQeu/): 18 bin. Açılışı soru-cevap: "kaza namazı kılmış mıdır? Evet".
- @kissadananimasyon [Hz. Nuh](https://www.instagram.com/reel/DghjFjiq7iq/): 8 bin. 2 günlük, dolayısıyla tarih etkisi var.
- @birkissabirayet [Talut](https://www.instagram.com/reel/DgmkT35tD8j/): 8 bin. Bugün paylaşıldı.

**Dikkat:**
- Aynı hikâye ve aynı açılış bir hesapta 3,6 milyon, ötekinde 14 bin izlendi. İzlenme farkı yalnızca anlatıma bağlanamaz. Hesabın kitlesi, paylaşım tarihi ve konu (peygamber kıssası > sahabe > sultan) büyük rol oynuyor.
- Çok izlenen videolar arasında test ve "A'dan Z'ye" soru formatları da var. Bunlar hikâye değil; ders çıkarmada sayılmadı.

## Bulgular (8 soru)
1. **İlk cümle ve ilk 5–10 sn:** Üç kalıp var. Ortak noktaları: ilk 5 sn'de somut bir durum ve ne tehlikede olduğu belli.
   - **(a) Somut an:** "Uhud. Yedi yüz Müslüman, karşılarında üç bin kişilik ordu… Peygamber Efendimiz bir çukura düşüyor." / "Üç arkadaş bir mağaraya sığınıyor."
   - **(b) Portre kancası:** "Selahaddin öyle bir komutandı ki…" / "Mekke'nin en şık gencini tanır mısın?"
   - **(c) Sonu önden kısa kesitler, sonra başa dönüş:** "Dolu bir gemi. Kura çekildi. Denize atıldı. Bir balık onu yuttu." → "Hz. Yunus kavmini…"
2. **Tanıtım sırası:** Önce yer ve tehlike (0–5 sn), sonra ana kişi (en geç 10–15 sn). Yan kişiler ihtiyaç anında, tek cümleyle girer.
3. **Geçmiş bilgi:** Kancadan hemen sonra 2–3 sade cümle. Ders kitabı gibi değil, olayı anlamaya yetecek kadar. Örnek (Selahaddin): "O zamanlar savaşı kaybeden serbest kalmak için para öderdi. Parası olmayan köle olurdu." Kuralı açıklayan bu iki cümle sayesinde sonraki eylem (fakirlerin parasını ödemesi) anlam kazanıyor.
4. **Bağlantı:** Her cümle bir öncekinin sonucu. Zincir: tehlike → kararı veren kişi → eylem → karşılık → sonuç.
   - Neden "çünkü" ya da bir önceki cümlede verilen bilgiyle kuruluyor.
   - Bağlaç az, tekrar ritmi çok: "Oklar geliyor, önüne geçiyor. Kılıç geliyor, önüne geçiyor."
   - Hikâye boyunca tek bir kahraman var.
5. **Anlatıcı:**
   - Erkek ses, ~110–140 kelime/dk.
   - Cümleler 4–12 kelime; dramatik yerlerde tek kelimelik cümle ("Uhud.").
   - Vurucu cümleden önce belirgin durak.
   - Çok izlenenlerin bir kısmı yapay zekâ sesi; bu, izlenmeyi düşürmüyor.
6. **2. bölüm açılışı:**
   - İncelenen hesaplarda "Geçen bölümde" diyen hiç yok.
   - Seri bölümü doğrudan yeni sahneye giriyor. Gereken hatırlatma, sahnenin içinde bir yan cümle olarak veriliyor.
   - @kissa.app bölümü açık bir soruyla bitiriyor ("Peki bunu duyan ordu ne yaptı?"); sonraki video o soruyla açılıyor.
7. **Bölüm sonu:**
   - Ana olay tamamlanıyor: Talha kurtuldu, Yunus sahile çıktı.
   - Sonra ya başlangıca dönen bir karşıtlık ("Kudüs'ü aldı… ama kendine bir ev bile almadı."), ya da açık kalan tek bir soru geliyor.
   - Genel nasihat bazılarında var, ama en güçlü kapanışlar hikâyenin kendi sonucu.
8. **Ekranla eşleşme:**
   - Her cümle ya da her eylem kendi görüntüsünü alıyor (2D animasyon, eylemle birebir).
   - Sayılar ve önemli kelimeler ekranda yazıyla çıkıyor.

**Süre:** En çok izlenen tarih ve kıssa hikâyeleri 70–110 sn. Bizim 35–65 sn sınırımız hikâyeyi sıkıştırıyordu.

## Bizim videoların teşhisi
### Kutuz 1 (76 sn)
- **0–19 sn, biyografi listesi:** Köle pazarı → şehzade rivayeti → esir → elden ele → Kahire → Memlük → yükseldi → taht. 19 sn'de 8 olay var; hiçbiri sahne değil.
- **19.0 "Yıllar sonra Mısır tahtına oturdu.":** Nasıl oturduğu yok (1259'da genç sultanı tahttan indirdi) → "nasıl geldik" hissi.
- **26.7 "Ama onu asıl büyük yapan bu taht değildi.":** Dolgu cümle.
- **35.6 elçilerin idamı:** Neden yaptığı yok (geri dönüşü olmayan bir meydan okuma, teslimiyetin reddi).
- **43.8–56.1 savaş:** "Saflar sarsıldı… Ordu toparlandı… Moğollar yenildi." Dönüm noktası tek cümleyle geçiyor.
- **65.1 "kendi ordusunun içinden bir tehlike":** Baybars 1. bölümde hiç tanıtılmıyor. 2. bölümün katili bu yüzden birden ortaya çıkıyor.
- **73.3 "Devamı profilimizde, 2." / "bölümde":** Rakam yüzünden cümle bölünüyor.

### Kutuz 2 (69 sn)
- **0.1–8.7:** "Geçen bölümde … söylemiştik. Şimdi o yolda ne olduğuna bakalım." Yapay özet; eski senarist talimatı bunu istiyordu.
- **26.5 "Komutanlarından Baybars…":** Baybars'ın kim olduğu ve neden öldürdüğü yok.
  - Kaynaklara göre iki etken var: eski kin (1254'te Kutuz'un da katıldığı Faris ed-Din Aktay'ın öldürülmesi) ve Halep valiliği talebinin reddedilmesi. İkincisi rivayet.
- **43.6 çadır sahnesi:** "Onu kim öldürdü?" diye soran Aktay'ın kim olduğu belirsiz. Bu, 1254'te öldürülen Aktay'dan farklı bir emîr.
- **64.3–66.8 zorunlu nasihat:** "Dünya zaferi işte bu kadar kısa. Kalıcı olan, Allah için yapılan."

### Hz. Ömer 1 (64 sn)
- **0–10 açılış iyi** (somut an).
- **3.1 "Şehir, anahtarları sadece halifeye verecek.":** Neden yok (Ebu Ubeyde'nin kuşatması; patriğin teslimi halifenin bizzat gelmesine bağlaması).
- **18.1 / 21.0:** "Hz." ses motorunda ayrı cümle gibi okunuyor, "(r.a.)" seslendiriliyor.
- **58 "Şeref kılıkta değil, imanda.":** Zorunlu ders.
- **59.2 "Sıradaki bölüm: patrik onu kilisede namaza çağırıyor…":** Sonraki bölümün olayını önceden söylüyor.

### Hz. Ömer 2 (59 sn)
- **0–6 açılış iyi:** Hatırlatma sahnenin içinde ("devesinin yularını çekerek Kudüs'e giriyor").
- **35.9:** 12 saniyelik tek uzun alıntı cümlesi.
- **56.5 "Fetih yıkmak değil, korumaktır.":** Zorunlu ders.

### Kök sebep
`prompts/senarist.md` bunları açıkça istiyordu:
- "tek sahne → tek söz → tek ders" kalıbı ve tek cümlelik ders
- 2. bölüm için "Geçen bölümde… söylemiştik" örneği
- cümleleri "Tam o sırada / Ama" ile bağlama
- 60–120 kelime (35–65 sn) tavanı

## Kaynaklar (Kutuz–Baybars)
- [TDV İslâm Ansiklopedisi: Kutuz](https://islamansiklopedisi.org.tr/kutuz), [Baybars I](https://islamansiklopedisi.org.tr/baybars-i)
  - Baybars'ın Aktay meselesi yüzünden kin beslediği; Kutuz'un av sırasında öldürüldüğü (22/23 Ekim 1260).
- [Ankara Üniv. açık ders](https://acikders.ankara.edu.tr/mod/resource/view.php?id=70998)
  - Halep naipliği talebi ve reddi.
- [Wikipedia: Qutuz](https://en.wikipedia.org/wiki/Qutuz), [Baybars](https://en.wikipedia.org/wiki/Baybars)
  - Halep gerekçesi "söylenti" olarak geçiyor.
  - İlk darbeyi kimin vurduğu tartışmalı.

## Müzik
- İncelenen 9 çok izlenen Reels'in 8'inde ses "Orijinal ses": müzik videonun içine gömülü, Instagram'da parça adı yok.
  - Bunların hepsi sözsüz: ney, duduk, ud ve yaylılar, konuşmanın altında kısık. Bazılarında ilahi mırıltısı var.
- Etiketli tek parça: @kissadananimasyon Halid bin Velid videosunda Instagram kütüphanesinden "Gnossienne No. 1 – Lavinia Meijer" (piyano). Bizim kanal ruhuna uymuyor.
- **Shazam erişimi yok.** Gemini'nin parça adı tahminleri genel ("İslami ney fon müziği"); hiçbiri doğrulanmış bir parça adı değil, kullanılmadı.
