# Asırların Sesi — otomatik Instagram Reels kanalı

> Yeni sohbete başlarken önce `DEVIR.md` dosyasını oku (güncel durum, bugünkü dersler, açık işler).

Kullanıcı ile **her zaman Türkçe** konuş. Kanal tamamen Claude'a devredildi; kullanıcı sadece Telegram'dan video onaylar.
Para, şifre, doğrulama kodu, ödeme kullanıcıya aittir. Yeni ücretli servis önerme.

## Kanal
- Instagram: **@asirlarin.sesi** (IG user id değişmedi; eski ad @huzur.notlar). Görünen ad şu an BOŞ:
  IG 14 günde 2 ad değişikliği sınırı → **~19 Aralık 2026'da "Asırların Sesi" yap** (Accounts Center > Profiller > Ad).
- Bio (saat yazma, kullanıcı istemedi): "İslam tarihinin unutulmaz hikâyeleri / Fetihler • Sultanlar • Sahabe • Âlimler / Her olay, baştan sona bölüm bölüm".
- Facebook Sayfası "Asırların Sesi" adına değiştirme isteği verildi (Meta incelemesi ≤3 gün). Kategori: Eğitim · Dijital İçerik Üreticisi.
- Telegram onay botu: @huzurnotlar_onay_bot. Anahtarlar: `~/.config/huzur-notlar/*.env` (asla yazdırma).

## Akış
- **Günde 2 seri** (6 Ara 2026, kullanıcı isteği): **16:00**'da bir seri (10 Ara'ya kadar 12:00; rakip analizi: 12–13 ortalamanın altı, 16:00 ve 19–21 en iyi, 17–18 en kötü), 20:00'de başka bir seri; serinin bütün bölümleri o saatte, 1. bölümden başlayarak birlikte yayınlanır. Slotlar: `1`, `1p2`, `1p3` (16:00) ve `2`, `2p2`, `2p3` (20:00); `config.slot_time()`. Plan 4 günlük. Süre 35–65 sn (60–120 kelime).
- Canlı (Omni) sahne günde 1: sadece 20:00 serisinin 1. bölümü (`budget.omni_allowed`). Bakiye ~4,5 video/gün ile Aralık sonuna yakın biter → Telegram'dan yükleme sorulur.
- Kapak (`media/cover.py`): seri adı + "N. BÖLÜM / M" rozeti + bölüm başlığı videonun ilk ~0,75 sn'sine basılır, `thumb_offset=150` ile Instagram kapağı olur (API ayrı kapak yüklemeye izin vermiyor; sayfa izni yok).
- Ekip (`prompts/*.md`, `claude -p` ile): stratejist (haftalık plan) → senarist → **akis_editoru** (akış + merak) → dogrulayici (web ile tarih kontrolü) → görseller (Gemini, gorsel_kontrol QA) → ses (ElevenLabs) → render (`media/render.py`) → Telegram onayı → yayın (Graph API, müzik IG kütüphanesinden).
- Anlatım (6 Ara 2026 akşam, araştırma `data/arastirma_2026-12.md`): her bölüm **bir ana soru + somut açılış (ilk 5–8 sn) + 2–3 cümle bağlam + neden→karar→karşılık→sonuç zinciri**, kendi sonucuyla biter. "Geçen bölümde" yok, zorunlu nasihat yok, sonraki bölüm duyurulmaz (tek açık soru + "Devamı profilde."). 100–170 kelime (~50–90 sn). Senaryo kural sürümü `SCRIPT_RULES`; eski kurallı senaryolar yeniden yazılır. Kullanıcı: mevcut/yayınlanmış videolara dokunma, değişiklik sadece sonrakiler için.
- **Giriş (9 Ara 2026, kullanıcı: "bir anda olaya giriyoruz"):** bölüm olayın ortasından değil, 3–4 sakin cümlelik girişle açılır: zaman-yer (görüntüyle) → o anki durum → kahraman → somut merak cümlesi; sonra olay zinciri. `SCRIPT_RULES = 2026-12-09-derli`. **Derli toplu** (aynı gün): tek iplik (yan olay yok), zaman tek yönde (sonu başta gösterip geri dönme yok), en fazla 3 isimli kişi + 2 yer adı, sahne başına tek fikir, 120–160 kelime (en fazla 170) (ses bankasındaki eski kurallı senaryolar yeniden yazılır; üretilmiş/yayınlanmış videolara dokunulmaz).
- Maliyet: ~5–7 yeni resim + yarısı yakın çekim (`reuse`); canlı Omni sahnesi **sadece serinin 1. bölümünde**. Ortalama ~19 TL/video Google.

## Otomasyon — BULUTTA (6 Ara 2026'dan beri)
- Sistem **GitHub Actions**'ta çalışır: gizli depo `omerfarukiris/asirlarin-sesi-otomasyon`, iş akışı `.github/workflows/otomasyon.yml`. Mac kapalı olabilir; Mac'teki launchd işleri kapatıldı (`~/Library/LaunchAgents/*.bulut-oncesi`).
- Zamanlama (UTC): `0 13,17` (16:00/20:00 TR yayın) ve `20 5-20` (08:20–23:20 TR saatte bir). Her çalıştırma `python huzur.py cloud`: Telegram güncellemelerini işler (`poll_once`), işleri (üretim/redo/banka) aynı süreçte yapar, `tick`, sonra `data/` ve `runs/**/script.json|voice.*` depoya commit edilir. Çalıştırmalar sırayla (`concurrency: huzur`).
- Videolar gitte değil: Instagram kopyası (720p, `*_ig0.mp4`) **release `videolar`** varlığı olarak saklanır (`item.video_asset`), yayından sonra silinir. `local_video(item)` gerekirse indirir.
- Anahtarlar GitHub Secrets'ta (değerler hiç yazdırılmaz). `CLAUDE_CODE_OAUTH_TOKEN` kullanıcının `claude setup-token` çıktısı; yoksa bulut yalnızca yayın + Telegram yapar.
- Elle çalıştırma: `gh workflow run otomasyon.yml -f komut=cloud|selftest|health`. Bir çalıştırma ~1 dk; ayda ~2000 ücretsiz dakika sınırı var (ses bankası bulutta günde 2).
- **Kod değişikliği yapınca depoya push et**; bulut depodaki kodu çalıştırır. Önce `git pull` (bulut her çalıştırmada durum commit eder).
- Komutlar: `plan-week|produce|produce-due DATE…|bank [N]|publish SLOT|analytics|health|redo ID|cloud|selftest`.
- Telegram komutları: /durum /plan /saglik /uret /log /yardim (cevaplar en geç ~1 saat içinde gelir).

## Müzik — videonun İÇİNE gömülür (6 Ara 2026)
- Instagram `audio_configuration`'ı API kataloğunda olmayan parçalar için sessizce yok sayıyor; Ebu Eyyub (ilk bulut yayını) bu yüzden müziksiz çıktı. Rakiplerin hepsi müziği dosyanın içine koyuyor ("Orijinal ses").
- Rakip analizi (milyon izlenenler): **sözsüz ilahi/koro mırıltısı + ney + yaylılar**, bazen ud/kanun; yavaş, konuşmanın ~15 dB altında. Kullanıcı ilk listedeki ney/ud/ilahi tarzını beğendi, sinematik/mehteri beğenmedi.
- Kütüphane: `data/music/embed.json` (IG lisanslı katalogdan 12 parça, Gemini ile elendi). Dosyalar release `muzik` varlığı, önbellek `data/music/cache/`.
- `media/mix.py`: `reel_voice.mp4` (sadece anlatım) + parça → `reel.mp4` (müzik -30 LUFS, fade). `produce_one` otomatik yapar; bulutta `{id}_voice.mp4` de saklanır.
- Telegram "Müziği değiştir": `apply_music` yeniden karıştırır, yeni önizleme gönderir (düğmeler yeni mesaja geçer). Yayında `audio_id` gönderilmez (`music.embedded`).

## Müzik telifi (6 Ara 2026, kullanıcı onayı)
- Kullanıcının şarkıları (`shorts/music` klasörü → `tools/muzik_ekle.py`, launchd `com.huzurnotlar.muzik` otomatik içeri alır) her ~3 videodan 1'inde (`mix.OWN_SHARE`); kalanında lisanslı katalog. Seri içinde aynı şarkı devam eder.
- `copyright_watch()` (tick): yayınlanan her videonun `copyright_check_information` sonucunu okur; eşleşme varsa şarkı `approved: false` yapılır ve Telegram'a uyarı gider. Gömülü telifli müzik sessize alınırsa seslendirme de gider; hesap tekrar eden ihlallerde kısıtlanabilir.

## Instagram yükleme (publish/instagram.py) — 6 Ara 2026'da çözüldü
- **Asıl sebep:** Meta'nın yükleme sunucusu (rupload) dosyayı ~30 sn içinde işleyemezse düşürüyor. 400 ProcessingFailedError dönüyor, `video_status.uploading_phase` = error / 0 bayt / FILE_NOT_FOUND, container sonsuza kadar IN_PROGRESS kalıyor. 1080p 10 MB bile düştü; **720p ~1,2 Mbps** (88 sn → 9,6 MB) 22–28 sn'de geçti.
- `start_container`: 720p kopya (`*_ig0.mp4`) tek istekte yüklenir, sonra `video_status` ile gerçekten ulaştığı doğrulanır; ulaşmadıysa daha hafif kopyayla (`*_ig1.mp4`, 800k) bir kez daha denenir. `status()` ulaşmamış yüklemeyi hemen ERROR sayar.
- Parça parça yükleme ve localhost.run tüneli işe yaramadı; kullanılmıyor.
- `_publish_slot`: `pending_container` tutulur, aynı video iki kez yüklenmez; IN_PROGRESS ise 10 dk sonra tekrar bakılır. Yayın `data/.publish.lock` ile kilitli.
- Durum sorgularını seyrek tut; çok sorgu "(#4) Application request limit reached" verir.

## Bütçe
- Gemini ön ödemeli 1500 TL (~$29.5, 5 Ara 2026), otomatik yükleme yok; `media/budget.py` 5 Ocak'a kadar yayar.
- ElevenLabs Creator 129.817 kredi, yenilenme 5 Oca 2027.
- **Ocak başı:** Gemini bakiyesi bitecek; ses bankasındaki Ocak bölümlerinin resimleri için kullanıcıya Telegram'dan yükleme kararı sorulacak.
- Meta erişim anahtarı 5 Mart 2027'ye kadar yenilenmeli.

## Kuyruk kimlikleri
- Kimlik `TARİH-SLOT`; aynı kimlik başka tarih/slotta varsa sonuna `b` eklenir (6 Ara'da Kutuz 1 kaydı bu yüzden ezilmişti, geri kuruldu: `2026-12-05-1`).

## YouTube Shorts (8 Ara 2026, kullanıcı: "Huzur Notları kanalına bağla")
- **Kullanılan kanal:** Huzur Notları Google hesabındaki eski "Huzur Notları" kanalı (UCPu3uFZBsY1gCwrn4kXntrQ, @HuzurNotlari).
  - 8 Ara'da adı "Asırların Sesi", profil resmi `assets/profil/profil_final.png` yapıldı.
  - Diğer hesaptaki boş "Asırların Sesi" kanalı (UCLfr_a-jBDqQcb9ogcKh8WA, @asirlarinsesitr) KULLANILMIYOR.
- **Google Cloud:**
  - Proje "asirlarin-sesi-youtube" (neon-griffin-517110-d5), huzurnotlari hesabında. YouTube Data API v3 açık.
  - OAuth: External, **In production** (yenileme anahtarı 7 günde düşmez).
  - Ana sayfa ve gizlilik sayfası: https://omerfarukiris.github.io/asirlarin-sesi/ (herkese açık depo omerfarukiris/asirlarin-sesi).
- **Anahtarlar:** `~/.config/huzur-notlar/youtube_client.json` + `youtube_token.json` (yenileme anahtarı; ASLA yazdırma). Yeniden izin: `python tools/youtube_yetki.py`, Huzur Notları hesabı seçilir.
- **Denetim 9 Ara 2026 14:55'te onaylandı** (günde 100 yükleme). Belgeler `docs/youtube_denetim/`.
- **Otomasyona bağlı (9 Ara 2026, kullanıcı isteği):** `huzur.youtube_sync()` her tick'te çalışır; Instagram'da yayınlanan her video (published_at ≥ `YT_BASLANGIC`) aynı sırayla YouTube'a **herkese açık** Short olarak yüklenir. Başlık `{title} #Shorts`, açıklama caption ("profilde" → "kanalda").
  - Kayıt `data/youtube.json` (eşitlemede video_id'li kayıt kazanır → çift yükleme yok); yüklemeden önce kayıt diğer tarafa itilir, 2 saatlik kilit, en fazla 5 deneme, 30 dk arayla.
  - YouTube açıkken Instagram yayınından sonra video asset'i silinmez; YouTube yüklemesinden sonra silinir.
  - Bulutta anahtarlar `YOUTUBE_CLIENT_JSON` / `YOUTUBE_REFRESH_TOKEN` secret'larında. Elle: `python huzur.py youtube [N]`.
  - İlk yüklemeler: Fatih ve Karadan Yürüyen Gemiler 1/2 ve 2/2.
  - **Eski videolar (kullanıcı isteği, 9 Ara):** `YT_BASLANGIC` öncesi yayınlar en eskiden başlayarak **günde 2 seri** (`YT_ESKI_GUNLUK`) yüklenir; dosya Instagram'dan (`instagram.download`, media_url) indirilir, yüklemeden sonra silinir. 9 Ara'da Ebu Eyyub ve Ayn Calut yüklendi.
- Telifli müzik (Saad Bagdade, Can Atilla…) YouTube'da Content ID'ye takılır: para kazanmaya geçince telifsiz/lisanslı müzik gerekir.

## Bütçe (7 Ara 2026)
- Gemini bakiyesi 31 Aralık'a kadar yetmeli: ucuz model (flash-lite) + `render.sharp_upscale` + `budget.max_new_images()` (video başı yeni resim hakkı, şu an ~3).
- `tools/veri_esitle.py` asla `reset --soft` yapmaz (eski kodlu bulut kopyası yeni kodu geri almıştı).

## Kodla çizilen sahneler (7 Ara 2026, kullanıcı onayı)
- Senarist uygun bölümde 1 sahneye `kod` yazar: **harita** (2–5 nokta, rota sırayla çizilir) ya da **sayı kartı** (sayı sayarak büyür). Bölüm başına en fazla 1+1, 1. sahnede asla; doğrulayıcı koordinat/yıl/sayıyı kontrol eder.
- `media/kod_sahne.py` + `media/kodsahne/sahne.mjs` (hyperframes 0.10.20, Apache-2.0; harita verisi world-atlas/Natural Earth). Gemini harcamaz.
- Akış: `prepare_kod` (sahne `reuse` yakın çekime bağlanır = yedek) → ses zamanlanır → `make_kod_clips` sahne süresinde klip üretir → `render` klibi gerçek zamanlı oynatır (`ClipReader`). Hata olursa sahne yakın çekimle devam eder.
- Bulutta Node 24; paketler ve hyperframes'in Chrome'u sadece kod sahnesi gerektiğinde kurulur (`kod_sahne.install`).
- Mevcut senaryolar yeniden yazılmadı (`SCRIPT_RULES` aynı); yalnızca yeni yazılan senaryolar kullanır.

## Tekrar üretim YASAK (8 Ara 2026, kullanıcı: "bir daha kesinlikle istemiyorum")
- Yavuz bölümleri bulutta 3 kez üretilip Telegram'a gönderildi (kuyruk kaydı yazılamayınca "eksik" sanıldı).
- Koruma kodda: video başına en fazla 2 üretim denemesi, sonra tek Telegram uyarısı; kimlik başına üretim kilidi (bulut/Mac aynı anda üretmez); video asset'i varsa yeniden üretme, kaydı asset'ten onar; ikinci önizleme yalnız kullanıcı "yeniden üret/müziği değiştir" derse.
- Bu korumaları gevşetme; üretim akışını değiştirince zorla hata denemesiyle döngü olmadığını doğrula.
- Kodun yeri:
  - `huzur.py` → `uretim_baslat` / `uretim_bitti` / `uretim_engeli` / `kayit_onar` / `kayit_sakla`.
  - Sayaç ve kilit `data/uretim.json` dosyasında. Birleştirmede sayaç asla düşmez.
  - Kayıt yedeği `{id}_kayit.json` asset'i.
- Yedekten onarılan kayıt onaylı ya da yayınlanmışsa `held` olur; çift yayın olmasın diye elle kontrol edilir.
- Elle `redo` sayaca takılmaz, ama kilide uyar.
- Kullanıcının Telegram onayı kaybolmuş olabilir: `tg_offset` commit'lerine bak. Onayı sohbette verirse kuyruğa işle.

## Kutsal kişi tasviri (9 Ara 2026, kullanıcı kararı; sadece bundan sonraki videolar)
- Peygamberler ve melekler: yalnızca nur (`light_column`); beden, siluet, el, gölge yok. Hz. Muhammed (s.a.v.) için eski kural sürer: yalnızca sembol.
- Erkek sahabe: saygın stilize figür olabilir, **yüzü asla görünmez** (arkadan, uzak siluet, gölge, el/nesne yakın planı).
- Kadın sahabe, ehl-i beyt kadınları, Hz. Meryem, peygamber hanımları/kızları: yalnızca amber ışık.
- Kodun yeri: `config.SACRED_RULES`, `prompts/_ortak.md`, `gorsel_kontrol.md`, `dogrulayici.md`. Yayınlanmış videolara dokunulmaz.

## Müzik içerik kuralı (9 Ara 2026, kullanıcı: "kesinlikle koyma")
- İslami hikâyenin altında **Hristiyan/kilise havası** (Latince koro, hymn, org, Amen/Ave) ya da **yabancı dilde (Türkçe dışı, İslami olmayan) sözlü** parça kullanılmaz. Sözsüz mırıltı/vokaliz serbest; Türkçe ve Arapça İslami sözler serbest.
- 9 Ara'da bütün onaylı parçalar Gemini'ye dinletildi (`soz_tarama` alanı): Roots And Wings, Vefa Sultan Zikir (Latince "Gloriosa, Benedictus, Amen"), Maghreb, Cathedrals Of Light, Battle Of Jagrane, Great Victory Will Be Ours engellendi; Aurora (elektro gitar/synth) kullanıcı beğenmedi, engellendi.
- Yeni şarkılar `tools/muzik_ekle.py` analizinde aynı kontrolden geçer (`soz_yasak`), uymayan `approved: false` girer.
- **Tarz (9 Ara 2026 gece, kullanıcı: "yabancı müzik kullanma, Noel müziği gibi olmasın; ilahi melodisi, ney gibi müzikler kullan"):** sadece ney/ud/kanun/ilahi/tasavvuf/makam tınısı. Piyano, Batı orkestrası, sinematik-epik, gitar, synth, pop çıkarıldı (`tarz_tarama` alanı; Divine Victory, The Last Pharaoh, Empire, Miracle, Gamzedeyim (gitar), Yedi Güzel Adam, Elif Dedim, Maula, الناس للناس, Taqsim Nahawand). Kalan 20 parçanın hepsi `priority: true`.
- Müzik seviyesi `mix.BED_LUFS = -26` (önceden -30; kullanıcı "birazcık artır").
- Ebu Hanife (10 Ara 12:00) müziği kullanıcı onayıyla Roots And Wings → Demedim Mi (ney/ud) yapıldı.

## Tempo (9 Ara 2026, kullanıcı: "çok hızlı, bir anda her şey değişiyor")
- Sahne her 8–10 sn'de bir (90 sn → ~10), sahne başına 2–3 cümle, 3–5 olay halkası. `render.py`: geçişler sadece yumuşak dissolve (`XF=0.45`), sahne içi kadraj değişimi 5,5 sn (`SHOT`). `SCRIPT_RULES = 2026-12-09-tempo`.

## Görsel ve ses iyileştirmeleri (10 Ara 2026, kullanıcı onayı: "diğerleri güzel olmuş, bu şekilde ayarlayalım")
- **Kelime kelime altyazı:** söylenen kelime sarı (`render.KARAOKE`, storyboard `karaoke`, varsayılan açık).
- **Canlı başlık:** başlık %135'ten küçülüp hafif sekerek gelir (`canli_baslik`, varsayılan açık). Başlığın 2. satırı Türkçe I/İ düzeltmesiyle doğru kelimede çıkar.
- **Ses efektleri** (`media/sfx.py`, dosyalar `assets/sfx/*.mp3`; earshot ile üretildi, telifsiz):
  - başlık çıkarken kısa "vuuş";
  - son başlığın 2. satırında derin davul vuruşu (doruk);
  - hikâyeye göre çok hafif ortam sesi (nehir / deniz / ateş / çöl rüzgârı).
  - **Sahne geçişlerinde ses YOK** (kullanıcı kaldırttı).
  - Olaylar `item["sfx"]` içinde saklanır; "Müziği değiştir" yeniden karıştırırken de kullanılır.
- earshot Mac'te `~/.local/share/earshot-venv` (yeni efekt üretmek için); otomasyon sadece hazır mp3'leri kullanır.

## Depo HERKESE AÇIK (10 Ara 2026, kullanıcı onayı) — medya şifreli
- Sebep: gizli depoda aylık 2000 dk Actions sınırı birkaç günde doluyordu; herkese açık depoda dakika sınırsız.
- Release dosyaları (`videolar`, `muzik`) **şifreli** yüklenir: `kasa.py` (Fernet), anahtar `MEDYA_KEY` secret'ı / Mac'te `~/.config/huzur-notlar/medya.key` (asla yazdırma). `huzur._gh` upload'da şifreler, download'da çözer; `mix.track_file` ve `muzik_ekle.upload` da öyle. Anahtar yoksa yükleme yapılmaz.
- Depoya şifresiz medya, anahtar, kişisel e-posta, adres koyma. Actions kayıtları da herkese açık.

## Canlı resim (10 Ara 2026, kullanıcı: "B'den devam et") — çizim tarzı aynı
- `media/derinlik.py`: her yeni resme derinlik haritası (`s*_depth.png`, Depth Anything V2 Small, Apache-2.0, CPU). Bulutta CPU torch + transformers, model `~/.cache/huggingface` önbelleğinde.
- `media/canli.py` (render.Scene'e takılır, storyboard `canli` bloğu):
  - derinlik hareketi (ön plan arka plandan çok kayar, OpenCV remap);
  - kuş sürüsü (gökyüzü varsa, geniş planda), ışık huzmesi (dış mekân), ~~suda parıltı~~ (14 Ara 2026 kapatıldı: düzenli çizgi deseni yapıyordu, kıyafete bile taşıyordu);
  - kodla çizilen yelkenli (kervan 14 Ara 2026 kapatıldı: sokak sahnesinde ev duvarında yürüyordu): her resmin ilk geniş planında bir tane; yerini Gemini flash söyler (`canli_yer.json`, resim başı ~kuruş).
- `produce_one` render'dan önce hazırlar; hata olursa video canlı efektsiz devam eder. Yerel deneme: 81 sn video ~8 dk.
- Actions `timeout-minutes: 300` (render uzadı; depo herkese açık, dakika sınırı yok).

## Zamanında yayın: bekçi çalıştırması (10 Ara 2026, kullanıcı: "bu saatlerde kesin yayınlanmış olsun")
- Sorun: GitHub zamanlanmış tetikleyicilerin çoğunu çalıştırmıyor (günde 2–3 rastgele çalıştırma), Instagram yükleme sunucusu da sık düşürüyor → yayınlar saatlerce gecikiyordu.
- Çözüm `huzur.bekle` (`komut=bekle arg=TARİH-BLOK`): her bulut çalıştırması sonunda `bekci_kur()` 4 saat içindeki yayın için bekçi başlatır (state `bekci-…` tek sefer). Bekçi ayrı concurrency grubunda bekler, yayından **50 dk önce videoyu yükler** (`on_yukle`, pending_container), **dakikasında yayınlar**, olmazsa 90 dk boyunca dener, sonra sıradaki yayının bekçisini kurar (16:00 → 20:00).
- Kilit `data/uretim.json` → `yayin-TARİH-BLOK` (15 dk nabız, 40 dk geçerli): bekçi yaşarken diğer çalıştırmalar o yayına dokunmaz (`yayin_baskasinda`). Bekçi ölürse 40 dk sonra normal akış yayınlar.
- Elle konmuş `retry_after` (bekletme) bekçi tarafından silinmez; sadece Instagram'ın 30 dk tekrar beklemesi atlanır.
- 12:00–15:40 arası ek cron (`*/20 9-12` UTC): 16:00 bekçisini kurma şansı. Mac'teki `com.huzurnotlar.bulutyedek` da yedek tetikleyici.
- **Sözlü parça YOK (10 Ara 2026, kullanıcı: "sözlü olmasın"):** dil fark etmez (Türkçe, Arapça salavat/zikir dahil). Hamza ve Crescent Moon çıkarıldı. İstisna: kullanıcı "Saad Bagdade" ve "Seyyid Ahmed Rifai" zikirlerini tutmak istedi (`soz_izin: true`, kontrol atlanır). `muzik_ekle.soz_yasak` sözlü parçayı almaz; `mix.soz_var` her videoda çalınacak kısmı Gemini'ye dinletir (`data/music/soz_kontrol.json` önbellek), sözlüyse başka parça seçilir.

## Instagram hikâyesi (10 Ara 2026, kullanıcı: "otomatik yap")
- `hikaye_sync()` (tick, YouTube'dan önce): 10 Ara 14:30'dan sonra yayınlanan her serinin 1. bölümü ve tek bölümlük videolar hikâyeye de konur. API sınırı 60 sn → `hikaye_kes` son cümle sonunda (≤59 sn) keser, son ~4 sn "TAMAMI PROFİLDE" yazısı. Tıklanabilir bağlantı etiketi API'de yok.
- Kayıt `data/hikaye.json` (media_id olan kazanır, çift paylaşım yok), en fazla 3 deneme. `publish/instagram.start_story`.
- **Zincir (11 Ara 2026):** GitHub ek cron'ları da çalıştırmadı; 10 Ara 20:00 Kanuni (Mac'e bırakılmıştı) hiç çıkmadı. Artık bekçi bir sonraki en yakın yayının bekçisini 26 saat öncesine kadar kurar; uzaktaysa ~5 saat uyur ve kendini yeni çalıştırmaya devreder (`BEKCI_ZINCIR_SAAT`). Aynı anda tek bekçi. Cron sadece zincir koparsa yedek.

## GÜNDE TEK SERİ, 19:00 (11 Ara 2026, kullanıcı)
- "Günde 1 seri paylaş; hiç bilinmedik sahabeler yapınca kimse izlemiyor, bilindik kişiler yap; Alparslan'da iyi etkileşim aldık, Türk komutanlarını, Osmanlı padişahlarını yükle; saatini de iyi seç."
- Bölüm başı ortalama izlenme (11 Ara): Alparslan 6.200, Tarık 1.800, Yavuz 1.600, Regaip 1.300, az bilinen sahabeler 700–1.100, Ebu Hanife 32 (!).
- `config.SLOTS["1"] = "19:00"` (rakip analizi: en güçlü ve tutarlı saat 19:00), `ANA_BLOK = "1"`, `AKTIF_BLOKLAR = ("1",)`. Blok "2" (20:00) sadece eski kayıtlar için duruyor; yeni plan oraya konmaz. Canlı Omni sahnesi artık blok 1'in 1. bölümünde.
- Stratejist: ~%70 Türk komutanları/hükümdarları ve Osmanlı padişahları, ~%30 herkesin bildiği büyük isimler (dört halife, Hz. Hamza, Halid bin Velid, Selahaddin…); az bilinen sahabe/kahraman yok.
- 12–15 Ara yeniden düzenlendi: 12 Barbaros ve Preveze, 13 II. Murad, 14 Kosova, 15 Hz. Osman ve Rume Kuyusu. Biruni, Talas, Nesibe Hatun, Uluğ Bey serileri `iptal` (az bilinen). Run klasörleri ve kuyruk kayıtları (kimlikler aynı) taşındı.
- **İş süresi sınırı (11 Ara 2026):** GitHub bir işi 6 saatte öldürür (bizim timeout 350 dk). `bekle` ve `zamanli` 5 sa 10 dk dolunca kendini aynı argümanla yeni çalıştırmaya devreder (`IS_SURESI`, `_devret`). 11 Ara'da 14:53'te başlayan Kanuni zamanlayıcısı 20:43'te ölecekti; yedek çalıştırma kuyruğa alındı.
- **Yayın saati kendini ayarlar (11 Ara 2026):** her pazartesi `saat_analizi()` Instagram "online_followers" (takipçilerin saat saat çevrimiçi olması) verisine bakar; 12–22 arası en yoğun saatin 1 saat öncesi, mevcut saati %15+ geçiyorsa `state.yayin_saati` olur (Telegram'a haber). `config.slot_time` ana blok için bunu okur. Instagram bu veriyi henüz vermiyor (takipçi az) → 19:00 (rakip analizi) geçerli.


## TEK VİDEO = TEK OLAY denemesi (14 Ara 2026, kullanıcı; 17–23 Aralık)
- Kullanıcı: "tek videolu haftayı deneyelim ama bazı şeyleri atlamayalım, olay olay ilerleyelim" (örneği: Hz. Ömer'in Müslüman oluşu, bütün halkalarıyla).
- Her gün 19:00'da tek, kendi içinde biten video (`parts: 1`); olayın hiçbir halkası atlanmaz: 160–220 kelime, 80–115 sn, en fazla 12 sahne, 4 isim. `auto_checks` üst sınırı 125 sn. Kurallar `prompts/stratejist.md` (başta), `senarist.md`, `akis_editoru.md`, `dogrulayici.md`.
- Sebep: 29 videonun 11'i 350 izlenmeyi geçemedi, hepsi çok bölümlü serilerden. **24 Aralık'ta karşılaştır:** ortalama izleme süresi 35 sn'yi, izlenme 2.000'i geçiyor mu? Geçmiyorsa serilere dönmeyi kullanıcıya sor.
- `budget.json` `videos_per_day` 4.5 → 2 (günde 1 video + pay); video başı yeni resim 5.
- 15 ve 16 Aralık serileri (Kosova, Hz. Osman) olduğu gibi kaldı.

## Anlatım ölçüsü Barbaros + rüzgâr sesi yok (14 Ara 2026, kullanıcı)
- Hz. Ömer videosu beğenilmedi (anlatım sıkışık, müzik Huseyni Nakis kötü, "bir anda anlamsız rüzgâr sesi"). Ölçü: "Barbaros ve Preveze" serisi. Kurallar `senarist.md` → "Ölçü: Barbaros…".
- `media/sfx.py`: varsayılan çöl rüzgârı ve başlıktaki "vuuş" kaldırıldı. Nehir/deniz/ateş sadece hikâyede geçiyorsa; doruk davulu kaldı.
- `auto_checks` üst sınırı 135 sn.

## YouTube düzeni (15 Ara 2026, kullanıcı: "bazıları birbirinin aynısı, bazıları yarım kalmış; her gün 1 seri at; ileride para kazanmak istiyorum")
- Sebep: kayıtlar kuyruk kimliğine bağlıydı; 11 Ara'daki yeniden düzenlemede kimlikler değişince Ayn Calut 1/2 ve Hz. Ömer Kudüs'te 2/2 ikişer kez yüklendi. 12 Ara'dan sonra video asset'i silindiği için yüklemeler düştü; 6 seri hiç gitmedi.
- Şimdi `youtube_sync`: **günde 1 seri** (`YT_GUNLUK_SERI`), saat 18'den sonra, en eski eksik seriden başlayarak ve bütün bölümleriyle. Kayıt Instagram media id'sine bağlı (`m:<media_id>`). Her yüklemeden önce kanalın kendi listesine bakılır (`youtube.uploads()`); aynı başlık varsa yüklenmez. Kopya yoksa video Instagram'dan indirilir.
- Kanaldaki fazla kopyalar (aCZ0drC1V84 Ayn Calut 1/2, TS0u9dW-XPU Hz. Ömer 2/2) silinmeli. API anahtarında silme izni yok, bu yüzden kullanıcı Studio'dan siler.
- Para kazanma: IG kataloğundaki müzik YouTube için lisanslı değil, Content ID'ye takılır. YPP için YouTube sürümüne telifsiz müzik gerekecek.
- **Telifsiz müzik yalnız YouTube'da (15 Ara 2026, kullanıcı):** `yt_surumu` yeni bir karışım yapar: `{id}_voice.mp4` (anlatım) + `data/music/youtube.json`'dan bir Pixabay parçası + aynı ses efektleri. Seçim ruha göre yapılır ve serinin her bölümünde aynı parça çalar. Açıklamaya "Müzik: … (Pixabay)" eklenir. Instagram'a dokunulmaz.
  - Parçalar ney/ud/kanun tınılı ve sözsüz olmalı, Content ID kaydı bulunmamalı; Gemini ile dinlenip seçildi. Release `muzik` içinde şifreli `yt-pixabay-*.mp3` olarak duruyor; asıl dosyalar `~/Claude/shorts/music_youtube`.
  - Telifsiz sürüm yapılamazsa YouTube'a yükleme yapılmaz, Instagram müzikli kopyayla da gönderilmez.
- **Aylık rapor:** `aylik_rapor()` başlangıç rakamlarını kaydeder (`data/aylik_rapor.json`). Rapor 15 Ocak 2027 20:30'da Telegram'a gider ve şunları içerir: Instagram/YouTube takipçi ve izlenme farkı, en iyi 5 video, Facebook, yorum cevapları.

## 1 ay tam otomatik, onay Claude'da (15 Ara 2026 – 15 Oca 2027, kullanıcı)
- Kullanıcının sözü: "30 gün boyunca ben PC'yi açmasam da her gün bir seri gelsin; onaylama işini sana veriyorum; 1 ayın sonunda bildirim yolla." Uzun videoya, belli bir abone sayısına ulaşınca geçilecek; şimdilik yok.
- `oto_onay` (`OTO_ONAY_BITIS = 2027-01-15T23:59`): `auto_checks` sorun bulmadıysa ve videonun günü geçmediyse yeni video kendiliğinden `approved` olur. Telegram önizlemesine "🤖 Otomatik onaylandı" yazılır; kullanıcı yayından önce ❌ ile iptal edebilir (`oto_onay` alanı). Sorun bulunan video `sent` kalır ve uyarı yazılır. Tarihi geçmiş eski kayıtlar (II. Murad) kendiliğinden onaylanmaz.
- Bütçe: `budget.json` `horizon_end = 2027-01-16`, `videos_per_day = 1.5`. Bu ayarla video başına ~4 yeni resim düşer. Canlı sahne yalnızca ay sonuna kadarki bütün resimlerin parası ayrıldıktan sonra açılır; şu an kapalı.
- 15 Ocak 20:30'da `aylik_rapor` Telegram'a gider. Sonra otomatik onay biter ve onay yeniden kullanıcıya döner.
- **Bir ay sorunsuz (15 Ara 2026, kullanıcı: "1 aylık süreçte kesinlikle sorun istemiyorum"):**
  - Videolar yayından **2 gün önce** üretilir (tick 3. adım: bugün + 2 gün). Bir üretim aksarsa düzeltmek için bir gün kalır.
  - Sağlık raporu bunları kontrol eder ve sorunu Telegram'a bildirir: bulutta `claude -p` gerçekten çalışıyor mu, YouTube bağlı mı, plan en az 2 gün ileriye uzanıyor mu.
  - İş akışı claude-code'u `--allow-scripts` ile kurar. Yeni npm, paketin kurulum betiğini bu izin olmadan engelliyor.
  - Kodla çizilen "Osman Gazi'nin Rüyası" denemesi yayınlanmadı; kullanıcı senaryoyu beğenmedi. Dosyalar `~/Claude/shorts/deneme_kod/` klasöründe.
- **ElevenLabs kredisi 5 Ocak'tan önce harcanır (15 Ara 2026, kullanıcı: "ay sonu 0 olsun, ileride yayınlanacak videoları da düşün"):**
  - Ses bankası bulutta günde 4 ses kaydeder (`CLOUD_BANK_PER_DAY`). Ses başına ~1.700 kredi sayılır (`VOICE_CREDITS`); yedek olarak 2.500 kredi kalır.
  - Banka, yenilemeye kadar sesi olmayan bütün bölümlerin kredisini ayırdıktan sonra kalanı yenilemeden sonraki bölümlere harcar. Planı gerektikçe kendisi uzatır (`plan_week quiet`). Böylece Ocak'ın büyük kısmının sesi önceden hazır olur.
  - Resimler yine yayından 2 gün önce yapılır.
- **YouTube/Facebook müziği de ilahi kuralına bağlı:** yalnızca sözsüz ney/ud/kanun/tasavvuf tınısı. Gitar, piyano, synth, pop/lofi ritim ve mırıltılı şarkı olmaz. Her parça Gemini'ye dinletilerek seçilir.
- **Sünni ilahiler serbest (15 Ara 2026, kullanıcı: "Saad gibi beğenilen ilahiler olsun, Şii propagandası olmasın, hak mezhepten olsun"):**
  - `muzik_ekle.soz_yasak` sözlü parçayı yalnız şu şartlarla kabul eder: sözler İslami, mezhep `sunni`, Şii unsur ve siyasi söz yok, dil Türkçe/Arapça. Kabul edilen parça `soz_izin` + `ilahi` alır; altta 2 dB daha kısık çalar.
  - Şii unsur sayılanlar: ya Hüseyin/Kerbela matemi, latmiye, noha, mersiye, "Ali madad", Ya Ali merkezli yakarış, sahabeye olumsuz söz, imamet övgüsü. Hz. Ali ve Ehl-i Beyt sevgisi Sünni çizgide sayılır, reddedilmez.
  - Mevcut iki sözlü parça (Saad Bagdade, Seyyid Ahmed Rifai zikri) dinletildi: ikisi de Rifai methiyesi, Sünni, sorun yok.
  - **Telifli ilahi eklenmez (15 Ara 2026 gece, kullanıcı: "telifli şarkıları ekleme, Shorts videolarına telifsiz ilahiler olsun"):** YouTube'dan ilahi indirme listesi iptal edildi (`~/Codex/mp3download/baglantilar.ilahi-iptal.txt`, eski liste geri kondu).
  - Bunun yerine `data/music/youtube.json`'a Pixabay'den 6 telifsiz parça eklendi (71 aday Gemini'ye dinletildi; Content ID kayıtlılar, gitar/synth/pop, İngilizce/Urduca, Hristiyan havası ve Şii unsurlu olanlar elendi): Rüzgarların Dansı, Turkish Drama Epic 01, Turkish Maqam Soundscape (huzun), Rumi – The Trance Within (huzur), Background Nasheed 60, Allahu Akbar – Takbeer (destan; sözlü tek parça, `ilahi: true`, 2 dB kısık). Kütüphane 12 parça; asıl dosyalar `~/Claude/shorts/music_youtube/`.

## Instagram 105 sn sınırı (17 Ara 2026)
- 17 Ara 19:00 videosu (Hz. Ömer'in Müslüman Oluşu, 125 sn) hiçbir yolla yüklenemedi: Meta API'si ~105 sn üstü Reels'i ~30 sn içinde işleyemeyip düşürüyor (bulut, Mac, 3,6 MB hafif kopya, Facebook'tan bağlantı, GitHub bağlantısı denendi). 60–105 sn geçiyor.
- Kullanıcı onayıyla o video 57. sn'den ikiye bölünüp 1/2, 2/2 olarak ~20:45'te yayınlandı (kayıtta `ig_parcalar`).
- Kod: `_publish_item` → 110 sn üstü doğrudan, 95–110 sn normal yükleme düşerse `_parcali_yayin` (ortaya en yakın cümle sonundan keser, 2. bölüme "2. BÖLÜM / 2" kapağı, açıklamalar 1/2 – 2/2). Yayınlanmış parça tekrar gönderilmez. YouTube/Facebook bütün videoyu alır.
- **Prova (kullanıcı: "bir daha böyle hata çıkmasın"):** `ig_prova()` (tick 1c) önümüzdeki 3 günün her videosunu Instagram'a bir kez deneme yükler (kap oluşur, yayınlanmaz). Tek parça olmazsa ve video 95 sn'den uzunsa iki bölüm hâli denenir ve `ig_bol` işaretlenir; yayın saatinde doğrudan bölünür. Kısa video bile reddedilirse Telegram'a günler önceden uyarı gider (6 saatte bir yeniden dener). Tick 1d: saatinden 40 dk sonra hâlâ çıkmayan videoda tek 🚨 alarm. Yarım kalan bölünmede 2. bölüm 5 dk sonra yeniden denenir.
- Senaryolar artık 150–190 kelime, ~75–100 sn. Kapakta Türkçe büyük harf düzeltildi (`cover._tr_ust`: ÖMER'İN).
- **18 Ara 2026 (kullanıcı: "bölünce yarım kalıyor"):** sığmayan hikâye baştan 2 bölüm yazılır (`parts: 2`); tek video ≤165 kelime (~90 sn). Zorunlu bölmede kesim sahne + cümle sonundan yapılır (`_kesim_noktasi`).
- **18 Ara 2026 (kullanıcı: "eskisi gibi olsun"):** 2–4 bölümlük seri düzeni geri geldi, tek video denemesi bitti. Her bölüm 120–165 kelime; bölümler 19:00'da birlikte çıkar.

## Ücretsiz resim (20 Ara 2026, kullanıcı: "tamamen ücretsiz olsun")
- Gemini ön ödemeli bakiye 20 Ara'da bitti (iç hesap yalnız resimleri sayıyordu; gerçek harcama ~6 katıydı). Gemini resim API'sinin ücretsiz katmanı yok. **Gemini artık hiçbir işte kullanılmıyor**, bakiye yüklenmeyecek.
- `media/serbest_resim.py` → `image()` sırayla dener:
  1. **Cloudflare Workers AI**, FLUX.2 [klein] 4B (Apache-2.0): 768x1344 doğrudan, 2–3 sn, ~103 nöron/resim → ücretsiz planda günde ~95 resim (00:00 UTC sıfırlanır). Yedeği aynı yerde FLUX.1 schnell (kare, kırpılır). Hesap kullanıcının e-postasıyla açıldı; anahtar yalnız Workers AI yetkili. Secrets: `CF_ACCOUNT_ID`, `CF_API_TOKEN`; Mac'te `~/.config/huzur-notlar/cloudflare.env`.
  2. Hugging Face FLUX.1-schnell Space (gradio_client): hesapsız günde ~3 çalıştırma; `HF_TOKEN` yok.
  3. stable-diffusion.cpp + FLUX.1-schnell Q4 GGUF (~10 GB, bulutta `/mnt/sdcpp`): hesapsız ama bulut işlemcisinde resim başına ~49 dk (Mac'te 2,5 dk). Son çare.
- FLUX kural metnini ters anlıyor (SACRED_RULES verilince ışık sütunu ve açık giyimli kadın çizdi). FLUX'a yalnız olumlu tarif gider (`huzur.FLUX_EDEP`); Claude'un `gorsel_kontrol` QA'sı kuralları denetler. 3 kez reddedilen resim **asla kullanılmaz**: sahne önceki onaylı resmin yakın çekimi olur. Düzeltme ipuçları (fix_hint) FLUX'a eklenmez, yalnız tohum değişir.
- Video başı yeni resim `SERBEST_RESIM_HAKKI = 12`. Canlı (Omni/Veo) sahne kapalı. Yorum cevapları `claude -p` ile. `canli_yer` (yelkenli yeri) ve `mix.soz_var` Gemini olmadan sessizce atlanır.
- Deneme: `gh workflow run otomasyon.yml -f komut=resim-dene -f arg=image|cloudflare|hf|sdcpp` (resim şifreli asset `resim_dene_*.png`).

## Kaynak seçimi ve hareket (20 Ara 2026 öğleden sonra, kullanıcı)
- Aynı bölümden (22 Ara Kılıçarslan 2/2) her kaynakla örnek video yapıldı (`runs/ornek/`). Kullanıcı **2 (Cloudflare FLUX.1 schnell) ve 3'ü (Mac'te yerel FLUX.1 schnell)** beğendi: "iki kaynakta kullanabiliriz". `serbest_resim.cloudflare` önce schnell'i (kare, 9:16 kırpılır), olmazsa klein 4B'yi dener; sonra HF, sonra yerel sd.cpp. Hepsi aynı model ailesi, görünüm tutarlı.
- Cloudflare kotası günde 10.000 nöron (03:00 TR sıfırlanır). Leonardo Lucid Origin (~2.750/resim), Phoenix (~2.300), FLUX.2 dev (~3.000+) günlük kullanıma yetmez; denemede 20 Ara kotasını bitirdiler. Bunları kullanma.
- **"Sabit resimlerle ilerlemeyelim, profesyonel görünsün":**
  - Her sahne kendi resmini alır. Senarist kuralı değişti; eski senaryolardaki `reuse` sahnelerine `tekrarlari_ac()` Claude ile (`prompts/resim_tarifci.md`) tarif yazar.
  - `canli.parallax`: daha güçlü 3B kamera (amp 36), çekim boyunca yavaş dolly, uzak gökyüzü yatay kayar.
  - `render.Arrows`: ok yağmuru, yukarıdan eğik iki dalga, 28–40 ok.
  - `huzur.FX_KELIME` / `fx_ekle`: anlatımdaki kelimeye göre efekt kendiliğinden açılır: ok → arrows, ateş/yangın → embers, hücum/atlı → dust, yağmur, kar.
- Yeni resimli videolar, kullanıcı görünümü onaylayana kadar otomatik onaylanmaz (`oto_onay` → `state.ucretsiz_resim_onayi` true olunca açılır).
- **İnce ses ayrıntıları (20 Ara 2026 akşam, kullanıcı: "bayrak sesi, rüzgâr sesi gibi ince ayrıntılar eklensin"):** `sfx.sahne_sesleri`. Her ses o sahnenin anlatımına, resim tarifine ya da efektine bağlı; sahneyle başlayıp biter, yumuşak girer çıkar.
  - Sahne boyu yataklar: ordu toynağı (atlı/hücum), sancak hışırtısı (banner), çok hafif rüzgâr (geçit/dağ/fırtına), ateş.
  - Tek sesler: kılıç çekme, gök gürültüsü, kanat, at kişnemesi.
  - `arrows` efektli sahnede ok yağmuru sesi: yay → vızıltı → saplanma.
  - Sesler earshot ile üretildi (MIT, `assets/sfx/`). Eski "rastgele rüzgâr yok" kuralı korunur: rüzgâr yalnız görünen/anlatılan yerde.
- **Laptop (MSI Katana 15, RTX 4070 8 GB, 16 GB RAM, Win 11):** kullanıcı sürekli açık tutacak. Plan: ComfyUI + FLUX.1-schnell + LTX-Video (resimden video), sonra bulutun işlerini çeken bir işçi. Kurulumu laptoptaki Claude Code oturumu yapar.
- **Blender ok çekimleri (20 Ara 2026, kullanıcı: "beğendim, bağla"):** `make_blender_clips` (produce_one, render'dan önce): `arrows` efektli sahne kendi resmi + derinlik haritasıyla Blender'da 3B çekim olur ve klip olarak oynar (`media/blender_sahne.py`, `media/blender/ok_yagmuru_v3.py`, `boya.py`).
  - Film düzeninde gerçek oranlı oklar: Poly Haven CC0 ahşap, iki-üç dalga, kameraya yakın geçen oklar. Bölüm başına en çok 2 çekim.
  - Sancak varsayılan olarak kapalı (`OK_SANCAK=bizans` yalnız Bizans hikâyesinde).
  - Çekim olmazsa sahne 2D oklarla devam eder.
  - Mac'te 8 sn çekim ~14 dk sürer. Bulutta ekran kartı yok: `blender-dene` 30+ dk sürdü ve iptal edildi. `state.blender_bulut` yok, yani bulutta Blender atlanır, 2D oklar kullanılır. Laptop (RTX 4070) bağlanınca çekimler orada yapılacak.
  - MCP for Blender (ahujasid, GPL) ve arjun988/blender-skills (MIT, `.claude/skills/`) Mac'e kuruldu; MCP yeni sohbette etkin olur.
- **Laptop işçisi (21 Ara 2026):** `media/laptop.py`. Laptopta `tools/laptop_kur.ps1` (programlar, FLUX) ve `tools/laptop_isci_kur.ps1` (işçi, Başlangıç klasöründen açılır) çalıştırılır. Çekim işleri `isler` release'inden gider gelir; laptopun kendi anahtar çiftiyle şifrelidir, `MEDYA_KEY` laptopa verilmez.
  - `make_blender_clips` önce laptopu dener. Laptop 4 dk içinde işi almazsa Mac'te yerel Blender, bulutta 2D oklar kullanılır.
  - Laptoptaki kod kendiliğinden güncellenmez; ikinci betik yeniden çalıştırılınca güncellenir.

## 23 Ara 2026 değişiklikleri
- **Bölümler arayla (kullanıcı kararı Claude'a bıraktı):** 26 Ara'dan itibaren ilk bölüm 19:00, son bölüm 21:00; aradakiler eşit aralıkla (`huzur.bolum_zamani`, `ARALIKLI_BASLANGIC`, `ARALIK_DK`). Sebep: 72 saatlik verisi olan 14 iki bölümlük serinin 8'inde bir bölüm neredeyse hiç izlenmedi. Bekçi tek çalıştırmada bütün bölümleri kendi saatinde yayınlar. **2 Ocak'ta karşılaştır;** bir bölüm yine düşük kalıyorsa ertesi gün düzenine geç.
- **Kutsal yer ve eşya (kullanıcı: "dini objelere gereğinden fazla önem ver, Kâbe gibi"):** `_ortak.md` 2b. Kâbe'nin örtüsü yere kadar bütün, küp düzgün; küçük kusur bile ret. Şüphede kadraj dışında bırak.
- **Reddedilen resim:** iki retten sonra tarif sadeleştirilir (`prompts/resim_yeniden.md`, `tarif_yenile`); ilk sahnede 8, diğerlerinde 6 deneme.
- **Resim kotası:** kota boşken deneme hakkı yanmaz (`ResimYok`, `uretim_kota`). Mac'ten elle resim denemesi aynı günlük kotayı harcar; bulut üretimi sürerken yapma.
- FLUX'a palet adı değil renkler gider (`renkler`): ad resme yazı olarak çıkıyordu.
- Komutlar: `uret-elle TARİH` (hiç üretilmemiş videolar), `resim-yenile KİMLİK` (aynı senaryo ve sesle, tekrar eden sahnelere yeni resim). 185 kelimeden uzun eski senaryolar yeniden yazılır (`UZUN_KELIME`).
- **Kamera (kullanıcı: "video kasıyor, figürler ikiye bölünüyor"):** 20 Ara'daki `canli.parallax` (gökyüzü kayması, amp 36) figür kenarını iki kez çiziyordu; `depth_ready` + küçük amp ile düzeldi. Bir resim = tek kesintisiz kamera hareketi (`render.glide`); sahne içi sert kadraj değişimi ve "vuruş" kalktı. Yeni bir kamera/efekt eklenince kareleri büyük boyda incele ve art arda kare farkını ölç.
- `yeniden-kur KİMLİK,KİMLİK`: aynı senaryo, ses ve resimle yeniden render (render düzeltmesinden sonra).
