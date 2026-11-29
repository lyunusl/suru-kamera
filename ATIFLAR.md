# Atıflar ve üçüncü taraf bileşenler

Sürü Kamera'nın kodu GNU AGPL-3.0 lisanslıdır. [Lisans](LICENSE) Kod, aynı lisanslı Yangın Kamera'dan çatallanmıştır.

## Değişiklik bildirimi (AGPL-3.0, madde 5)

Sürü Kamera, Yangın Kamera'nın (GNU AGPL-3.0) değiştirilmiş bir sürümüdür; Kasım 2026'da değiştirildi (son değişiklik 30 Kasım 2026). Yangın/duman tespiti ve korumalı model paketi çıkarıldı; yerine COCO YOLO11s ile hayvan tespiti, izleme (optik akış dahil), sayım çizgisiyle giriş-çıkış sayımı, sayıma özgü uyarılar ve panel ekranları eklendi. Windows kurulum dosyası ve exe derleme dosyaları bu depoya alınmadı.

## Model

- Hayvan, köpek ve kişi tespiti: Ultralytics YOLO11s, COCO veri kümesiyle eğitilmiş ağırlıklar (`yolo11s.pt`). Model dosyası bu depoda yoktur; kullanıcı ağırlıkları Ultralytics'ten indirip `egitim/model_disari.py` ile ONNX'e çevirir. Ultralytics modelleri ve kodu **AGPL-3.0** lisanslıdır. AGPL-3.0 ticari kullanıma izin verir; koşulu, dağıtımda ve ağ üzerinden sunumda kaynak kodunun (değişiklikleriyle) aynı lisansla erişilebilir olmasıdır. Bu yükümlülükler olmadan (kapalı kaynak) kullanım için Ultralytics'in Enterprise lisansı gerekir. [Ultralytics](https://github.com/ultralytics/ultralytics) · [Lisans](https://github.com/ultralytics/ultralytics/blob/main/LICENSE)
- COCO veri kümesi: [cocodataset.org](https://cocodataset.org) (ek açıklamalar CC BY 4.0; görüntülerin lisansları Flickr kullanım koşullarına bağlıdır).

## Çalışma ortamı

- **AugeLab Studio** (ayrı lisanslı ürün, bu depoya dahil değildir): analiz Studio'nun kendi Python'unda, arayüzsüz çalışır. Studio'nun onnxruntime, OpenCV, NumPy ve (varsa) SciPy paketleri kullanılır; Studio'nun ortamına paket kurulmaz. [augelab.com](https://www.augelab.com)
- **ONNX Runtime** 1.31.1 (MIT): modelin çalıştırılması; kullanıcının kurduğu `motor/deps` içinde yedek olarak. [onnxruntime](https://github.com/microsoft/onnxruntime) · [Lisans](https://github.com/microsoft/onnxruntime/blob/main/LICENSE)
- **OpenCV** (Apache-2.0): görüntü okuma, çizim, optik akış (Lucas-Kanade) ve kişi bulanıklaştırma. Panel tarafında `opencv-python`, motor tarafında Studio'nun OpenCV'si kullanılır. [opencv.org](https://opencv.org) · [Lisans](https://github.com/opencv/opencv/blob/4.x/LICENSE)
- **NumPy** (BSD-3-Clause): izleyici ve sayım hesapları.
- **FFmpeg** (GPLv3), `imageio-ffmpeg` üzerinden ayrı bir işlem olarak klipleri tarayıcıda oynayan H.264'e çevirir.
- Panelin diğer Python bağımlılıkları (`openpyxl`, `pillow`, `mcp`, `asyncua`, `certifi`) `requirements.txt` dosyasında sürümleriyle listelidir; her biri kendi lisansıyla dağıtılır.

## Örnek videolar

- `ornekler/videolar/kumes.mp4` ve `ornekler/videolar/ahir.mp4` **yapay zekâ ile üretilmiş** kliplerdir (Higgsfield üzerinde Seedance 2.5 modeli); gerçek bir çiftlikte çekilmemiştir. Güvenlik kamerası görünümüne getirilmek üzere işlenmiş, üst verileri silinmiştir. Görüntüye gömülü kamera yazıları gerçek bir kameraya ait değildir. Yalnızca uygulamanın denenmesi içindir; modelin gerçek kamerada doğruluğunu göstermez.
