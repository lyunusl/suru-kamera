"""İşlemcide hız ölçümü: her profil için kare başına tespit süresi ve tam analiz süresi (tespit + izleme + sayım + çizim).

AugeLab Studio'nun kendi Python'uyla çalıştırın (motor orada bu kütüphanelerle koşar):

  "%LOCALAPPDATA%\\Programs\\AugeLab Studio\\Python\\python.exe" egitim\\olc_hiz.py <video.mp4> [kare_sayisi]

Videodaki hayvan sayısı tespit süresini pek etkilemez (süre girdinin boyutuna bağlıdır); izleme ve çizim süresi hayvan
sayısıyla biraz artar. Sonuç: profil başına ortalama ve en kötü %95 süre, ulaşılabilir analiz hızı (kare/sn).
"""
import datetime as dt
import statistics
import sys
import time
from pathlib import Path

import cv2

kok = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(kok / "motor"))
sys.stdout.reconfigure(encoding="utf-8")

from suru_motor import katalog  # noqa: E402
from suru_motor.algila import Algilayici  # noqa: E402
from suru_motor.kayit import ciz  # noqa: E402
from suru_motor.kural import Motor  # noqa: E402

video = sys.argv[1]
n_kare = int(sys.argv[2]) if len(sys.argv) > 2 else 60
model = Algilayici(str(kok / "motor" / "modeller" / katalog.MODEL_DOSYASI))
print(f"model: {model.ozet()} · onnxruntime + {sys.version.split()[0]}")
for kod in ("ahir", "kumes"):
    ayar = {"profil": kod, "kapilar": [{"ad": "Kapı", "cizgi": [[0.1, 0.6], [0.9, 0.6]], "ic": [0.5, 0.2]}]}
    esik = katalog.esikler(ayar)
    cap = cv2.VideoCapture(video)
    ok, fr = cap.read()
    H, W = fr.shape[:2]
    motor = Motor(ayar, W, H, dt.datetime.now())
    for _ in range(3):  # ısınma
        model.calistir(fr, esik)
    tes_ms, tam_ms, n_tespit = [], [], 0
    t = 0.0
    for i in range(n_kare):
        ok, fr = cap.read()
        if not ok:
            cap.set(cv2.CAP_PROP_POS_FRAMES, 0)
            ok, fr = cap.read()
        a = time.perf_counter()
        tespitler = model.calistir(fr, esik)
        b = time.perf_counter()
        sonuc = motor.adim(t, tespitler, True)
        ciz(fr.copy(), sonuc, motor.sayilan, "", "ölçüm")
        c = time.perf_counter()
        t += 1.0 / katalog.PROFILLER[kod]["analiz_hizi"]
        tes_ms.append(1000 * (b - a))
        tam_ms.append(1000 * (c - a))
        n_tespit += len(tespitler)
    cap.release()
    p95 = sorted(tam_ms)[int(0.95 * len(tam_ms)) - 1]
    print(f"{kod:6s} imgsz {esik['imgsz']:4d} · {W}x{H} · tespit ort {statistics.mean(tes_ms):5.1f} ms · tam analiz ort {statistics.mean(tam_ms):5.1f} ms "
          f"(%95 {p95:5.1f} ms) · en çok ≈{1000 / statistics.mean(tam_ms):4.1f} analiz/sn · "
          f"profil hedefi {katalog.PROFILLER[kod]['analiz_hizi']:g}/sn · kare başına ort {n_tespit / n_kare:.1f} tespit")
