"""Hayvan, köpek ve kişi tespiti (COCO YOLO11s, ONNX): yalnızca numpy, OpenCV ve onnxruntime kullanır.

AugeLab Studio'nun içinde (Sürü Algılama bloğu) ve Studio dışındaki sınamalarda aynı kod çalışır.

Model: girdi `images` float32 [1, 3, Y, G] (RGB, 0-1; Y ve G 32'nin katı, dinamik), çıktı [1, 84, N] = cx, cy, w, h (girdi
pikseli) ve 80 COCO sınıf puanı. Kare oranı korunarak küçültülür; uzun kenarı `imgsz`, kısa kenarı 32'nin katına
yuvarlanır ve gri dolguyla tamamlanır (16:9 kamerada 640 için 640×384: kare girdiye göre yaklaşık %40 daha az iş).

Yalnızca katalog.COCO'daki sınıflar alınır. Önce sınıf başına NMS (IoU 0,5), sonra hayvan sınıfları arasında sınıf
gözetmeyen NMS (IoU 0,7) yapılır: model aynı hayvanı hem koyun hem sığır diye bildirebiliyor; ikisi kalsaydı iki iz ve
çift sayım olurdu. Daha güvenli olan kalır; hangi sınıf olduğu izde çoğunluk oyuyla belirlenir.
"""
from __future__ import annotations

import math
import os

import cv2
import numpy as np

from . import katalog

SINIF_NO = sorted(katalog.COCO)                     # modeldeki sınıf numaraları
SINIF_AD = [katalog.COCO[i] for i in SINIF_NO]
NMS_IOU = 0.5
HAYVAN_NMS_IOU = 0.7
EN_AZ_KENAR = 4.0  # piksel (kare ölçüsünde)
DOLGU = 114


def saglayicilar() -> list[str]:
    """Varsa ekran kartı (DirectML ya da CUDA), yoksa işlemci."""
    import onnxruntime as ort

    var = ort.get_available_providers()
    return [p for p in ("DmlExecutionProvider", "CUDAExecutionProvider") if p in var] + ["CPUExecutionProvider"]


def on_isle(bgr: np.ndarray, imgsz: int) -> tuple[np.ndarray, float, float, float]:
    """Kare → (model girdisi, ölçek, sol dolgu, üst dolgu)."""
    H, W = bgr.shape[:2]
    r = imgsz / max(H, W)
    nw, nh = max(1, round(W * r)), max(1, round(H * r))
    pw, ph = int(math.ceil(nw / 32) * 32), int(math.ceil(nh / 32) * 32)
    kucuk = cv2.resize(bgr, (nw, nh), interpolation=cv2.INTER_LINEAR) if (nw, nh) != (W, H) else bgr
    sol, ust = (pw - nw) // 2, (ph - nh) // 2
    tuval = np.full((ph, pw, 3), DOLGU, np.uint8)
    tuval[ust:ust + nh, sol:sol + nw] = kucuk
    girdi = np.ascontiguousarray(tuval[:, :, ::-1].transpose(2, 0, 1)[None], dtype=np.float32) / 255.0
    return girdi, r, float(sol), float(ust)


def son_isle(y: np.ndarray, W: int, H: int, r: float, sol: float, ust: float, esik: dict) -> list[dict]:
    """Model çıktısı [84, N] → [{"s": sınıf, "b": [x1, y1, x2, y2], "p": güven}] (kare pikseli), güveni yüksek olan önce.

    esik: {"dusuk": hayvanlar için en düşük güven, "insan": kişi için}. İzleyici yüksek ve düşük güvenli tespitleri
    kendisi ayırır."""
    if y.ndim == 3:
        y = y[0]
    puan = y[4:][SINIF_NO].T                      # (N, sınıf)
    sinif = puan.argmax(1)
    p = puan[np.arange(len(sinif)), sinif]
    dusuk, insan = float(esik.get("dusuk", katalog.DUSUK_ESIK)), float(esik.get("insan", katalog.INSAN_ESIK))
    alt = np.array([insan if ad == "insan" else dusuk for ad in SINIF_AD], np.float32)
    sec = p >= alt[sinif]
    if not sec.any():
        return []
    kutu = y[:4].T[sec]
    sinif, p = sinif[sec], p[sec]
    x1 = (kutu[:, 0] - kutu[:, 2] / 2 - sol) / r
    y1 = (kutu[:, 1] - kutu[:, 3] / 2 - ust) / r
    x2 = (kutu[:, 0] + kutu[:, 2] / 2 - sol) / r
    y2 = (kutu[:, 1] + kutu[:, 3] / 2 - ust) / r
    x1, x2 = np.clip(x1, 0, W), np.clip(x2, 0, W)
    y1, y2 = np.clip(y1, 0, H), np.clip(y2, 0, H)
    buyuk = ((x2 - x1) >= EN_AZ_KENAR) & ((y2 - y1) >= EN_AZ_KENAR)
    adaylar = []
    for i, ad in enumerate(SINIF_AD):
        m = np.where(buyuk & (sinif == i))[0]
        if not len(m):
            continue
        xywh = np.stack((x1[m], y1[m], x2[m] - x1[m], y2[m] - y1[m]), 1)
        kalan = cv2.dnn.NMSBoxes(xywh.tolist(), p[m].tolist(), float(alt[i]), NMS_IOU)
        for j in np.array(kalan).reshape(-1):
            k = m[j]
            adaylar.append({"s": ad, "b": [round(float(x1[k]), 1), round(float(y1[k]), 1), round(float(x2[k]), 1), round(float(y2[k]), 1)],
                            "p": round(float(p[k]), 3)})
    adaylar.sort(key=lambda d: -d["p"])
    # hayvanlar arasında sınıf gözetmeyen NMS: aynı hayvanın ikinci sınıftaki kopyası atılır
    out, hayvan = [], []
    for d in adaylar:
        if d["s"] in katalog.HAYVANLAR:
            if any(iou(d["b"], h["b"]) >= HAYVAN_NMS_IOU for h in hayvan):
                continue
            hayvan.append(d)
        out.append(d)
    return out


def iou(a, b) -> float:
    ix = max(0.0, min(a[2], b[2]) - max(a[0], b[0]))
    iy = max(0.0, min(a[3], b[3]) - max(a[1], b[1]))
    k = ix * iy
    if k <= 0:
        return 0.0
    return k / ((a[2] - a[0]) * (a[3] - a[1]) + (b[2] - b[0]) * (b[3] - b[1]) - k)


class Algilayici:
    """Modeli yükler ve kareleri çalıştırır."""

    def __init__(self, yol: str):
        import onnxruntime as ort

        if not katalog.model_var(yol):
            raise RuntimeError(f"model dosyası yok: {os.path.basename(yol)}")
        self.ad = os.path.basename(yol)
        secenek = ort.SessionOptions()
        secenek.log_severity_level = 3
        secenek.add_session_config_entry("session.intra_op.allow_spinning", "0")  # boştayken işlemciyi meşgul etmesin
        try:
            self.oturum = ort.InferenceSession(yol, sess_options=secenek, providers=saglayicilar())
        except Exception:
            self.oturum = ort.InferenceSession(yol, sess_options=secenek, providers=["CPUExecutionProvider"])
        self.saglayici = self.oturum.get_providers()[0]
        self.girdi = self.oturum.get_inputs()[0].name

    def calistir(self, bgr: np.ndarray, esik: dict | None = None) -> list[dict]:
        """Dönüş: [{"s": sınıf, "b": [x1, y1, x2, y2], "p": güven}] (kare pikseli), güveni yüksek olan önce."""
        esik = esik or {}
        H, W = bgr.shape[:2]
        girdi, r, sol, ust = on_isle(bgr, int(esik.get("imgsz", 640)))
        y = self.oturum.run(None, {self.girdi: girdi})[0]
        return son_isle(y, W, H, r, sol, ust, esik)

    def ozet(self) -> str:
        return f"{self.ad} ({self.saglayici.replace('ExecutionProvider', '')})"
