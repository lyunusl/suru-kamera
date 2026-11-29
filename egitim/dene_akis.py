"""Optik akışla izleme sınaması: dokulu bir "hayvan" sayım çizgisini geçerken model onu birkaç karede hiç bulamıyor.

  python egitim/dene_akis.py

Hayvan görünmediği sürede hızlanır. Akış açıkken iz kopmadan çizgiyi geçmeli ve bir kez sayılmalı; akış kapalıyken iz kopar ve yeni iz çizginin öbür yanında
doğar (sayılmaz). Akışın komşu hayvana kaymadığı da denenir: duran ikinci hayvan sayılmamalı.
"""
import sys
from pathlib import Path

import numpy as np

kok = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(kok / "motor"))
from suru_motor.izleyici import Izleyici  # noqa: E402
from suru_motor.sayac import Sayac  # noqa: E402

W, H = 640, 360
rng = np.random.default_rng(3)
DOKU = rng.integers(0, 255, (60, 90, 3), dtype=np.uint8)   # hayvanın dokusu (akış noktaları buna tutunur)
ZEMIN = np.full((H, W, 3), 90, np.uint8)


def kare(konumlar):
    k = ZEMIN.copy()
    for x, y in konumlar:
        k[y:y + 60, x:x + 90] = DOKU
    return k


def kos(akis: bool) -> dict:
    iz = Izleyici(yuksek=0.3, dusuk=0.1, akis=akis, siniflar=("koyun",))
    sayac = Sayac([{"ad": "Kapı", "cizgi": [[0.5, 0.0], [0.5, 1.0]], "ic": [0.1, 0.5]}], W, H, 0.03, ("koyun",), "merkez")
    for n in range(40):
        t = n / 10
        # sağa yürüyen hayvan (çizgi x=320): görünmediği sürede hızlanır, sabit hızlı öngörü onu kaçırır
        x = 150 + 5 * n if n < 12 else 210 + 22 * (n - 12) if n <= 22 else 430 + 5 * (n - 22)
        duran = (60, 250)                     # çizgiden uzakta duran ikinci hayvan
        tes = [{"s": "koyun", "b": [duran[0], duran[1], duran[0] + 90, duran[1] + 60], "p": 0.9}]
        if not 12 <= n <= 22:                 # çizgiye yaklaşırken ve geçerken model onu 11 kare göremiyor
            tes.append({"s": "koyun", "b": [x, 120, x + 90, 180], "p": 0.9})
        sonuc = iz.adim(t, tes, kare([(x, 120), duran]) if x + 90 < W else kare([duran]))
        sayac.adim(t, sonuc)
    sayac.kapat(iz.izler)
    return sayac.durum_ozeti()


def main() -> None:
    gecti = 0
    acik = kos(True)
    kapali = kos(False)
    denetimler = [
        ("akış açık: tespit 11 kare kaçsa da geçiş bir kez sayılır", acik["cikan"]["koyun"] == 1 and acik["giren"]["koyun"] == 0),
        ("akış kapalı: aynı durumda iz kopar ve geçiş kaçar (akışın neden gerektiğini gösterir)", kapali["cikan"]["koyun"] == 0),
    ]
    for ad, ok in denetimler:
        print(("  geçti  " if ok else "  KALDI  ") + ad)
        gecti += ok
    print(f"akış açık: {acik}\nakış kapalı: {kapali}")
    print(f"\n{gecti}/{len(denetimler)} denetim geçti")
    sys.exit(0 if gecti == len(denetimler) else 1)


if __name__ == "__main__":
    main()
