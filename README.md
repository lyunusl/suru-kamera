# Sürü Kamera

Sürü Kamera, ahırın ya da kümesin kapısına bakan bir kameradan hayvanların giriş ve çıkışını sayar: sığır, koyun/keçi, at ve tavuk. Sınıf başına kaç hayvanın girdiğini, çıktığını ve içeride kaldığını canlı gösterir; kapanış saatinde eksik hayvan varsa, izin verilmeyen saatte hayvan çıkarsa ya da kapıda yığılma olursa uyarı verir. Görüntü işleme bilgisayarınızdaki **AugeLab Studio**'da, Studio penceresi açılmadan (arayüzsüz) yapılır.

**Bu bir prototiptir.** Sayım yapay tespit dizileriyle ve yapay zekâ ile üretilmiş iki örnek klipte denendi; gerçek bir çiftlik kamerasıyla henüz denenmedi. Sonuçlar ve bilinen sınırlar aşağıda, [Ölçülen sonuçlar](#ölçülen-sonuçlar) ve [Sınırlar](#sınırlar) bölümlerinde. Elle yapılan sayımın yerini tutmaz.

## Neler yapabilirsiniz?

- **Kamera veya video ekleyin.** IP kamera, kayıt cihazı (RTSP ya da ONVIF), HTTP akışı veya video dosyasıyla çalışın.
- **Sayım çizgisini çizin.** Kapının eşiğine bir çizgi çizip içeri tarafını işaretleyin. Bir kamerada birden çok kapı olabilir.
- **Profil seçin.** **Ahır** yandan bakan kamera içindir (sığır, koyun/keçi, at; hayvanın ayaklarına bakılır). **Kümes** tepeden ya da açılı bakan kamera içindir (tavuk; hayvanın ortasına bakılır).
- **Sayıları izleyin.** İşaretli görüntünün sağ üstünde büyük **GİREN** ve **ÇIKAN** sayaçları durur. Kontrol Odası'ndaki her kamera karosunun altında sınıf başına giren, çıkan ve içeride sayısı canlı yenilenir. İçeride = başlangıç sayısı + giren − çıkan.
- **Başlangıç sayısını ayarlayın.** "Başlangıç sayısını ayarla / sıfırla" ile sayımı istediğiniz sayıdan yeniden başlatın; isterseniz her gün belli bir saatte giren ve çıkan sıfırlansın (içerideki sayı korunur).
- **Uyarıları inceleyin.** Her uyarı işaretli karesi ve klibiyle gelir. Kişiler kaydedilen karelerde ve kliplerde bulanıklaştırılır.
- **Geçmişe ve rapora bakın.** Sayım geçmişi saat saat giren ve çıkanı sınıf başına gösterir; Excel raporunda kamera başına ve saatlik sayım sayfaları vardır.
- **Çıkışları yapılandırın.** Uyarıları Modbus TCP, OPC UA, MQTT, webhook, Slack / Teams ve e-posta ile iletin; webhook, MQTT ve Modbus'a sayılar da 30 saniyede bir gidebilir.

## Nasıl sayar?

1. **Tespit.** Model (COCO veri kümesiyle eğitilmiş Ultralytics YOLO11s) her analiz karesinde sığır, koyun, at, kuş (tavuk), köpek ve kişi arar. İki profil de saniyede en çok 12 kare analiz eder.
2. **İzleme.** Hayvanlar kareler boyunca izlenir. Eşleştirme ByteTrack tarzında iki aşamalıdır: önce güveni yüksek tespitler, sonra güveni düşenler; hayvan bir an bulanıklaşıp güveni düşse de izi kopmaz. Her izin sınıfı, gördüğü karelerin çoğunluk oyudur.
3. **Tespit kaçınca optik akış.** Model bir hayvanı birkaç karede hiç bulamazsa iz, önceki kareden bu kareye Lucas-Kanade optik akışıyla (iz kutusundaki noktaların ileri-geri tutarlı hareketi) en çok 1 saniye taşınır. Böylece kapıdan geçerken gözden kaçan hayvanın izi çizginin öbür yanında yeni bir iz olarak doğmaz ve geçiş sayılır.
4. **Sayım çizgisi ve içeri tarafı.** Kapı, bir çizgi ve çizginin içeri (ahır/kümes) tarafındaki bir noktayla tanımlanır. İzin bakılan noktası (Ahır'da kutunun alt ortası, Kümes'te ortası) çizgiyi içeri yönde geçerse **giren**, dışarı yönde geçerse **çıkan** sayılır.
5. **Histerezis bandı.** Çizginin iki yanında kararsız bir şerit vardır (varsayılan: karenin uzun kenarının %3'ü). Geçiş, şeridin bir yanındaki dışarıdan öbür yanındaki dışarıya varınca olur; çizginin üstünde duran ya da oynayan hayvan sayılmaz. Geçiş, hayvan yeni yanda ikinci kez görülünce kesinleşir; kapıdan geçip hemen gözden çıkan hayvan da sayılır. Geri dönen hayvan ters yönde de sayılır: giren ve çıkan birlikte artar, içerideki sayı doğru kalır.
6. **Sınıf düzeltmesi.** Geçiş anında sınıf karışmışsa (koyun bir an sığır sanıldıysa) iz bittiğinde sayım son çoğunluk sınıfına taşınır.
7. Köpek algılanır ve gösterilir, hiçbir zaman sayılmaz. Kişi yalnızca bulanıklaştırmak için algılanır.

## Uyarılar

| Uyarı | Düzey | Ne zaman |
|---|---|---|
| Eksik hayvan | Yüksek | Kapanış saati geldiğinde sınıf başına içerideki sayı beklenen sayıdan az (günde bir kez; eksik sayısı açıklamada yazar) |
| İzin dışı saatte çıkış | Kritik | Çıkışa izin verilen saatlerin dışında kapıdan dışarı hayvan geçti (art arda çıkışlar tek uyarıda toplanır) |
| Kapıda yığılma | Yüksek | Kapı çizgisinin yakınında en az N hayvan en az T saniye bekliyor (Ahır 5 hayvan / 20 sn, Kümes 15 hayvan / 20 sn; kamera başına değişir) |

Beklenen sayı, kapanış saati ve çıkış saatleri girilmemişse ilgili uyarı çalışmaz. Sayılar ayrıca 30 saniyede bir panelin veritabanına ve isteğe bağlı olarak çıkışlara gider.

## Özelliklerin durumu

| Özellik | Durum | Not |
|---|---|---|
| İzleme | deneysel | Yapay dizilerle ve iki yapay zekâ klibiyle denendi; gerçek kamerada iz kopması ve karışması ölçülmedi. |
| Sayım | deneysel | Gerçek kapıda doğruluk ölçülmedi. |
| Ahır profili | deneysel | Koyun ile keçi ayrılmaz; sığır, koyun ve at karışabilir. |
| Kümes profili | sınırlı | Yoğun, üst üste binen ve tepeden görülen tavukların çoğu bulunamıyor. |
| Kişi gizleme | deneysel | Kişi kutuları bulanıklaştırılır; modelin kaçırdığı kişi bulanıklaşmaz. |

Panelin **Kurallar** ekranı da bu durumları gösterir.

## Ölçülen sonuçlar

Sayım, `ornekler/videolar/` içindeki iki örnek klipte gerçek, arayüzsüz bir AugeLab Studio koşusuyla (panelin **Örnek analizi çalıştır** düğmesinin yaptığı koşu) denendi. Klipler gerçek kamera kaydı değildir; yapay zekâ ile üretildi (bkz. [Örnek videolar](#örnek-videolar)).

| Klip | Sürü Kamera'nın sayımı | Elle sayım |
|---|---|---|
| Kümes (tavuklar küçük kümes kapısından çıkıyor, 10 sn) | **18 çıkan / 0 giren** | yaklaşık 20–24 çıkan |
| Ahır (inekler avludan ahıra giriyor, 10 sn) | **34 giren / 7 çıkan** | elle sayılmadı; gözle kaba tahmin 25–35 giren |

- Kümes klibinde sayım elle sayımın altında kaldı: kalabalıkta bazı tavuklar ya hiç bulunmadı ya da izleri karıştı.
- Ahır klibi elle sayılmadığı için bu sayımın doğruluğu bilinmiyor; 7 çıkan sayımının ne kadarının gerçek geri dönüş, ne kadarının iz karışması olduğu ölçülmedi.
- Hazır COCO modeli kalabalıkta çok hayvan kaçırır: kümes klibinin son karesinde yaklaşık 38 tavuk var, 0,25 güven eşiğinde bunların yalnızca birkaçı bulunuyor.
- Analiz hızı (optik akış eklenmeden önce, bir geliştirme bilgisayarında, Intel i9-13900HX işlemcide, AugeLab Studio'nun Python'unda ölçüldü): 1280×720 videoda tam analiz Ahır profilinde (640) kare başına yaklaşık 34 ms, Kümes profilinde (960) yaklaşık 61 ms. Daha yavaş bilgisayarda analiz hızı düşer; her kamera ayrı bir Studio süreci açar.

## Sınırlar

- **Gerçek bir çiftlik kamerasıyla denenmedi.** Gerçek kapıda doğruluğu ölçmek için birkaç gün elle sayımla karşılaştırın.
- **Model genel bir COCO modelidir.** Koyun ile keçiyi ayırmaz ("koyun/keçi" tek sınıftır); sığır, koyun ve at birbirine karışabilir (sınıf çoğunluk oyuyla düzeltilir ama yanılabilir). Buzağı, kuzu, civciv gibi küçük hayvanlar ve gece kızılötesi görüntü denenmedi.
- **Yoğun sürü bilinen bir sınırdır.** COCO'nun "bird" sınıfı üst üste binen, tepeden görülen tavuk sürülerinde çok kaçırır ve birleştirir. Kümes profili tek sıra geçen (rampa, dar kapı) tavuklar için daha uygundur; yoğun kümeste sayım için özel eğitilmiş bir model gerekir.
- **Örtüşme.** Kapıda üst üste binen hayvanlarda iz karışabilir. Yapay dizilerde yan yana ve karşılıklı geçen iki hayvan doğru sayıldı; sıkışık sürüde doğruluk ölçülmedi.
- **Çizgi yeri önemlidir.** Çizgiyi hayvanın iki yanda da tam göründüğü yere, hareket yönüne dik çizin. Şeridin içinde kaybolan (çizginin üstündeyken görüş dışına çıkan) hayvan sayılmaz.
- Gerçek IP kamera, ONVIF cihazı ve kayıt cihazıyla uçtan uca test yapılmadı; bağlantı kodu yerel test cihazlarıyla sınandı.
- Bildirim ve kontrol çıkışları ikaz ve kayıt içindir; emniyet durdurması olarak kullanılmaz.

## Kurulum (kaynak koddan)

Gerekenler: Windows x64, Python 3.12, kurulu **AugeLab Studio 4** ve arayüzsüz kullanıma izin veren etkin bir AugeLab Studio lisansı. Panel Studio'yu arayüzsüz çalıştırır (`python -m studio run`). Bu depoda kurulum dosyası (exe) yoktur.

**1. Python ortamı**

```powershell
py -3.12 -m venv .venv
.venv\Scripts\python -m pip install -r requirements.txt
.venv\Scripts\python -m pip install --target motor\deps --no-deps onnxruntime==1.31.1
```

`motor\deps` içindeki onnxruntime, Studio'nun kendi onnxruntime'ı yoksa kullanılan yedektir.

**2. Model**

`motor\modeller\suru-yolo11s.onnx` depoda yoktur (yaklaşık 37 MB). Ultralytics'in COCO ile eğitilmiş YOLO11s ağırlıklarından (`yolo11s.pt`) üretilir:

1. `yolo11s.pt` dosyasını Ultralytics'in yayımladığı yerden indirin: [ultralytics/assets sürümleri](https://github.com/ultralytics/assets/releases) (ör. `v8.3.0` sürümündeki `yolo11s.pt`).
2. Ultralytics ve torch'u bu projenin ortamına değil, ayrı bir Python ortamına kurun:

   ```powershell
   py -3.12 -m venv C:\yol\ultralytics-ortami
   C:\yol\ultralytics-ortami\Scripts\python -m pip install ultralytics onnx
   ```

3. Modeli ONNX'e çevirin (opset 17, dinamik girdi boyutu, sadeleştirme yok):

   ```powershell
   C:\yol\ultralytics-ortami\Scripts\python egitim\model_disari.py yolo11s.pt motor\modeller\suru-yolo11s.onnx
   ```

Betik çevrimdışı çalışır (`YOLO_OFFLINE=true`, `YOLO_AUTOINSTALL=false`): ağırlık dosyasını kendisi indirmez, eksik paket kurmaya kalkmaz.

**3. Hazır sahne**

Arayüzsüz koşunun çalıştırdığı Studio sahnesi (`kurulum\sahne\suru-kamera.augerun`) depoda yoktur; Studio sahneleri kendi biçiminde yazdığı için bir kez, açık Studio'da üretilir:

1. AugeLab Studio'yu açın (Studio'nun MCP sunucusu `127.0.0.1:8765` adresinde açık olmalı).
2. `.venv\Scripts\python kurulum\sablon.py` çalıştırın: Sürü bloklarını Studio'ya kaydeder, sahneyi kurar (Sürü Video → Sürü Algılama → Sürü Sayım) ve Studio'nun arayüzsüz dışa aktarmasıyla `.augerun` olarak yazar.
3. Studio'yu kapatın; sekmeyi kaydetmeniz gerekmez.

Blok tanımları (`studio_blok.py`) değişince sahneyi yeniden üretmek gerekmez; panel blok dosyalarını her çalıştırmada günceller. Yalnızca blokların giriş/çıkış sayısı ya da sırası değişirse yeniden üretin.

**4. Panel**

```powershell
.venv\Scripts\python studio.py dene                    # Studio arayüzsüz açılıyor ve modeli yüklüyor mu?
.venv\Scripts\python uygulama.py                       # paneli başlatır ve tarayıcıda açar
.venv\Scripts\python uygulama.py --tarayici-yok --port 8810
```

Panel `http://127.0.0.1:8810` adresinde açılır. Kaynak koddan çalışırken veriler proje içindeki `veri\` klasöründedir (`SURU_KAMERA_VERI` ortam değişkeniyle değişir). Panel Studio penceresini açmaz; her kamera için Studio'yu arka planda ayrı bir süreç olarak çalıştırır.

## Örnek videolar

`ornekler\videolar\kumes.mp4` ve `ornekler\videolar\ahir.mp4` 10 saniyelik, 854×480 kliplerdir. **Gerçek kamera kaydı değildir:** Higgsfield üzerinde Seedance 2.5 modeliyle yapay zekâ ile üretildi ve güvenlik kamerası görünümüne getirilmek üzere işlendi. Dosyalardaki üst veriler silindi.

Panelde **Ayarlar → Örnek analizi çalıştır** iki klibi işler. Kamera ayarları ve sayım çizgileri `ornekler\ayar\` klasöründedir.

## Sınamalar

`egitim` klasöründedir ve Studio olmadan, projenin ortamında çalışır (`requirements-gelistirme.txt` gerekir):

```powershell
$env:PYTHONIOENCODING = "utf-8"
.venv\Scripts\python egitim\dene_sayim.py          # izleyici, sayım çizgisi, uyarılar (yapay tespit dizileri)
.venv\Scripts\python egitim\dene_akis.py           # tespit kaçınca optik akışla izleme
.venv\Scripts\python egitim\dene_panel_sayim.py    # panelin sayım uçları, geçmiş, rapor, Excel, çıkışlar
```

Yayından önceki son koşuda üçü de geçti: `dene_sayim.py` 39/39, `dene_akis.py` 2/2, `dene_panel_sayim.py` 17/17 denetim.

`dene_sayim.py` sonucu `motor\suru_motor\sinama.py` dosyasına yazar; panel bunu **Kurallar** ekranında gösterir. Çıkışlar, ONVIF, çoklu izleme, arayüzsüz koşu ve kurulum yardımcıları için de sınamalar vardır (`egitim\dene_*.py`).

Ölçüm araçları (model dosyası gerekir):

```powershell
.venv\Scripts\python egitim\olc_klip.py ornekler\videolar\kumes.mp4 ornekler\ayar\kumes.json --video kumes-olcum.mp4   # Studio'suz sayım ve işaretli video
"%LOCALAPPDATA%\Programs\AugeLab Studio\Python\python.exe" egitim\olc_hiz.py <video.mp4>                              # işlemcide hız
```

`olc_klip.py` motorun aynı algılayıcı, izleyici ve sayacını kullanır, ama kareleri Studio'nun bloklarından değil OpenCV'den okur; sonucu arayüzsüz Studio koşusundan biraz farklı olabilir.

## Kamera ve veri

Analiz bilgisayarınızda yapılır; görüntü internete gönderilmez. Olay kareleri ve klipleri bu bilgisayarda saklanır; kişiler bulanıklaştırılır (kamera ayarından kapatılabilir; modelin kaçırdığı kişi bulanıklaşmaz). Çıkışlara yalnızca metin bilgileri ve sayılar gider, görüntü gitmez.

**Ne kaydedilir, ne kaydedilmez:**

- **Kaydedilir:** kamera ayarı (`veri\ayar\<kod>.json`): kamera türü, IP adresi ya da akış adresi, kullanıcı adı, sayım çizgileri ve sayım ayarları. Webhook, Slack ve Teams adresleri yazıldığı gibi `veri\genel.json` dosyasına kaydedilir; bu adresler gizli bir anahtar içerebilir. Ağ erişimi açılırsa panelin ürettiği erişim anahtarı da aynı dosyadadır. `veri\` klasörünü paylaşmayın.
- **Kaydedilmez:** kamera şifresi. Ayrı şifre alanı silinir; adresin kullanıcı kısmındaki şifrenin ve adresin sorgusundaki şifre/anahtar parametrelerinin (`password`, `pwd`, `pass`, `passwd`, `token`, `auth`, `key` …) yerine `{sifre}` yazılır. Şifre çalışırken panelin şifre kutusundan (ya da `sifre_degiskeni` alanında adı verilen ortam değişkeninden) alınır; tam adres yalnızca bellekte ve o koşunun Studio sürecine verilen ortam değişkeninde bulunur, günlüklerde ve ekranda maskelenir. Adres başına yalnızca bir gizli değer desteklenir: adreste farklı değerli birden çok şifre/anahtar varsa (ör. `password` ile ayrı bir erişim jetonu) panel ayarı kaydetmez; şifreyi şifre kutusuna yazın, fazladan anahtarı adresten çıkarın. MQTT, OPC UA ve e-posta çıkışlarının şifreleri de kaydedilmez, ortam değişkeninden okunur.

## Lisans ve kaynaklar

Sürü Kamera'nın kodu GNU AGPL-3.0 lisanslıdır (aynı lisanslı Yangın Kamera'dan çatallandı; değişiklik bildirimi [Atıflar](ATIFLAR.md) dosyasında). [Lisans](LICENSE) · [Atıflar](ATIFLAR.md)

- **Model:** Ultralytics YOLO11s (COCO) AGPL-3.0 lisanslıdır. AGPL-3.0 ticari kullanımı yasaklamaz; koşulu, modeli ya da onu kullanan yazılımı dağıttığınızda veya ağ üzerinden kullanıcılara sunduğunuzda kaynak kodunu (değişiklikleriyle) aynı lisansla erişilebilir kılmanızdır. Bu yükümlülükler olmadan, örneğin kapalı kaynak bir üründe kullanmak için Ultralytics'in Enterprise lisansı gerekir. Aynı koşullar Sürü Kamera'nın kodu için de geçerlidir.
- **AugeLab Studio** ayrı lisanslı bir üründür ve bu depoya dahil değildir.
