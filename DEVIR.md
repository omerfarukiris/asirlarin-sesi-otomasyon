# Devir notu — yeni sohbet için (21 Aralık 2026 gecesi)

Kalıcı kurallar `CLAUDE.md` dosyasında; bu dosya güncel durum ve açık işler. Kullanıcıyla **her zaman Türkçe** konuş.
Kanal: @asirlarin.sesi (Instagram) + YouTube Shorts + Facebook. Sistem GitHub Actions'ta otomatik çalışır.
Otomatik onay 15 Ocak 2027'ye kadar Claude'da (`oto_onay`). 15 Ocak 20:30'da aylık rapor Telegram'a gider.

## 20 Aralık'ta değişenler (hepsi depoda, buluta gitti)
- **Gemini tamamen bırakıldı**, bakiye yüklenmeyecek.
  - Resimler ücretsiz: `media/serbest_resim.py`. Sıra: Cloudflare FLUX.1 schnell (kullanıcının seçimi), Cloudflare FLUX.2 klein 4B, HF Space, yerel stable-diffusion.cpp (Mac'te 2,5 dk/resim; bulutta 49 dk, son çare).
  - Cloudflare hesabı kullanıcının. Anahtar Secrets'ta ve `~/.config/huzur-notlar/cloudflare.env` dosyasında. Kota günde 10.000 nöron, 03:00 TR'de sıfırlanır.
  - Pahalı Leonardo ve FLUX.2 dev modellerini kullanma.
- **Her sahne kendi resmini alır** (`SERBEST_RESIM_HAKKI = 12`). Eski `reuse` sahnelerine `tekrarlari_ac()` Claude ile tarif yazar; aynı adım sancakları da düzeltir (`prompts/resim_tarifci.md`).
- **FLUX'a kural metni verilmez:** ters anlıyor. Yalnız olumlu tarif gider (`FLUX_EDEP`): herkes kendi halkının ve döneminin kıyafetiyle.
  - Claude QA (`gorsel_kontrol`) kutsal kişi kurallarını ve sancakları denetler.
  - 3 kez reddedilen resim kullanılmaz; o sahne yakın çekim olur.
- **Sancaklar:** savaşan iki tarafın o dönemdeki sancağı olmalı. Rastgele ya da modern bayrak (ay-yıldızlı Türkiye bayrağı gibi) asla çizilmez (`senarist.md`, `gorsel_kontrol.md`).
- **Hareket:**
  - Daha güçlü 3B kamera ve kayan gökyüzü (`canli.parallax`).
  - Anlatımdaki kelimeye göre efekt (`huzur.FX_KELIME` / `fx_ekle`): ok, ateş, toz, yağmur, kar.
  - Ok yağmuru 2D'de `render.Arrows` ile çizilir.
- **Blender ok çekimi:** `make_blender_clips` → `media/blender_sahne.py` + `media/blender/ok_yagmuru_v3.py`. Kullanıcı "beğendim, bağla" dedi.
  - Yalnız Mac'te ya da ekran kartlı makinede çalışır (8 sn çekim Mac'te ~14 dk). Bulutta `state.blender_bulut` yok, o yüzden bulut 2D oklarla devam eder.
  - Sancak varsayılan olarak kapalı.
- **İnce sesler** (`sfx.sahne_sesleri`, earshot ile üretildi): sancak, hafif rüzgâr (yalnız geçit/dağ/fırtına sahnesinde), ordu toynağı, ateş, ok yağmuru sesleri, kılıç, gök gürültüsü.
- Kullanıcı yeni görünümü onayladı ("beğendim"); `state.ucretsiz_resim_onayi = true`. Yeni videolar yine otomatik onaylanır.
- Yorum cevapları artık `claude -p` ile yazılıyor.
- Instagram'da ~105 sn sınırı var: uzun video kendiliğinden iki bölüme ayrılır. 3 gün önceden prova yapılır (`ig_prova`), gecikmede alarm verilir.
- Mac'e Blender 5.3.1, MCP for Blender (yalnız Claude Code'a kayıtlı) ve `.claude/skills/` altına arjun988/blender-skills (96 rehber) kuruldu. MCP yeni sohbette etkin olur; Blender'da eklenti açıkken bağlanır.

## AÇIK İŞLER (öncelik sırası)
1. **22 Aralık 2. bölümü (II. Kılıçarslan ve Miryokefalon 2/2) ÜRETİLMEDİ.**
   - 1. bölüm hazır ve onaylı. Seri bölümleri birlikte çıktığı için 2. bölüm yoksa 22 Aralık yayını çıkmaz.
   - `data/uretim.json` → `2026-12-22-1p2` deneme sınırı doldu ve eski bir kilit var.
   - Mac'te elle üret: sohbetteki yöntem, `uretim_baslat`'ı `elle=True` ile sarıp `produce(date(2026,12,22), ("1p2",))` çağırmak. Önce `uretiliyor_at` kilidini kaldır.
   - Senaryoda 10 sahnenin hepsinin tarifi var. Yeni bayrak kuralı bu bölümde ilk kez uygulanacak.
2. **Laptop (MSI Katana 15, RTX 4070 8 GB, 16 GB RAM, Windows 11)**, kullanıcı sürekli açık tutacak.
   - Uzaktan Kontrol iki oturumu birbirine bağlamadı. Kurulum metni laptoptaki Claude'a yapıştırılacak: sürücü, Python, ffmpeg, Blender, ComfyUI, FLUX.1-schnell, LTX-Video, güç ayarları, deneme resmi ve klip.
   - Kullanıcı özeti getirince: laptoptaki bir "işçi" programı depodan işleri çekip sonucu geri yükleyecek.
   - Laptopun işleri: resim, resimden video (LTX-Video, karakter hareketi), Blender çekimleri.
3. **24 Aralık:** izlenme karşılaştırması. Seri düzenine 18 Aralık'ta dönüldü; ölçümü kullanıcıya rapor et.
4. **19 Aralık'tan beri bekleyen:** Instagram görünen adı "Asırların Sesi" yapılmalı (Accounts Center > Profiller > Ad). Bunu kullanıcı ya da Chrome ile Claude yapar.
5. Rafa kaldırılan fikir: TikTok canlı yayında hediyeye özel civciv animasyonu. İsmail Kartal'ın adı, sesi ve görüntüsü kullanılmaz; özgün maskot olacak. Kullanıcı "sonra konuşuruz" dedi.

## Dersler
- zsh'te eşleşmeyen glob (`rm runs/x/*.png`) bütün `&&` zincirini durdurur: `;` kullan ya da önce kontrol et.
- Bulutta pahalı ya da uzun testler (Blender gibi) `concurrency: huzur` sırasını kilitler; kısa tut.
- `git pull --rebase --autostash` sırasında `runs/huzur.log` çakışırsa `git checkout HEAD -- runs/huzur.log`.
- Claude'un 5 saatlik kullanım sınırı dolarsa resim QA'sı çalışmaz ve üretim durur. Bu bilinçli bir tasarım: QA'sız resim kullanılmaz.
- Örnek videolar `runs/ornek/` klasöründe; betik `scratchpad/ornek.py` geçici.
