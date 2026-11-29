"""Bir video klipte sayımı Studio'suz ölçer: motorun kendi Algılayıcı + İzleyici + Sayaç sınıflarıyla, profilin analiz hızında.
İsterse uygulamanın kendi işaretli görüntüsüyle (sayım çizgisi, izler, büyük GİREN / ÇIKAN sayaçları) bir video yazar.

  python egitim/olc_klip.py <video> <kamera_ayarı.json> [--cizgi x1,y1,x2,y2 --ic x,y] [--video çıktı.mp4] [--hiz 8]

Arayüzsüz Studio koşusuyla aynı motor kodudur; yalnızca kare okuma ve zamanlama Studio'nun bloklarından değil OpenCV'den gelir.
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import sys
from pathlib import Path

import cv2
import numpy as np

kok = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(kok / "motor"))
from suru_motor import katalog  # noqa: E402
from suru_motor.algila import Algilayici  # noqa: E402
from suru_motor.kayit import ciz  # noqa: E402
from suru_motor.kural import Motor  # noqa: E402

AKIS_YOK = "--akis-yok" in sys.argv
if AKIS_YOK:
    sys.argv.remove("--akis-yok")


def olc(video: str, ayar: dict, cikti: str | None = None, hiz: float | None = None) -> dict:
    """Studio'daki Sürü Algılama + Sürü Sayım bloklarının yaptığını yapar: analiz karesinde tespit, her karede motorun adımı
    ve uygulamanın kendi çizimi (kayit.ciz: sayım çizgisi, izler, büyük GİREN / ÇIKAN sayaçları, kişi gizleme)."""
    p = katalog.profil(ayar)
    esik = katalog.esikler(ayar)
    aralik = 1.0 / (hiz or p["analiz_hizi"])
    alg = Algilayici(str(kok / "motor" / "modeller" / katalog.MODEL_DOSYASI))
    cap = cv2.VideoCapture(video)
    fps = cap.get(cv2.CAP_PROP_FPS) or 24.0
    W, H = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH)), int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT))
    bas = dt.datetime.now().replace(microsecond=0)
    if (ayar.get("kamera") or {}).get("baslangic"):
        bas = dt.datetime.fromisoformat(ayar["kamera"]["baslangic"])
    motor = Motor(ayar, W, H, bas, kare_araligi=1.0 / fps)
    if AKIS_YOK:
        motor.izleyici.akis = False
    yaz = cv2.VideoWriter(cikti, cv2.VideoWriter_fourcc(*"mp4v"), fps, (W, H)) if cikti else None
    n, son_t, gorulen, analiz, tes = 0, None, set(), 0, []
    while True:
        ok, fr = cap.read()
        if not ok:
            break
        t = n / fps
        n += 1
        yeni = son_t is None or t - son_t >= aralik - 1e-6
        if yeni:
            son_t = t
            analiz += 1
            tes = alg.calistir(fr, esik)
        sonuc = motor.adim(t, tes, yeni, fr if yeni else None)
        if yeni:
            gorulen.update(i.kimlik for i in motor.izleyici.gorunen() if i.sinif() in p["siniflar"])
        if yaz is not None:
            ust = " · ".join(dict.fromkeys(o["k"]["ad"] for o in sonuc["acik"]))
            alt = f"{ayar.get('ad', '')} · {motor.an(t).strftime('%d.%m.%Y %H:%M:%S')}"
            yaz.write(ciz(fr.copy(), sonuc, motor.sayilan, ust, alt, bool(ayar.get("kisi_gizle", True))))
    motor.kapat()
    cap.release()
    if yaz is not None:
        yaz.release()
    ozet = motor.sayac.durum_ozeti()
    return {"analiz": analiz, "sure_sn": round(n / fps, 2), "giren": ozet["giren"], "cikan": ozet["cikan"],
            "farkli_iz": len(gorulen)}


def main() -> None:
    a = argparse.ArgumentParser()
    a.add_argument("video")
    a.add_argument("ayar")
    a.add_argument("--cizgi")
    a.add_argument("--ic")
    a.add_argument("--video", dest="cikti")
    a.add_argument("--hiz", type=float)
    a.add_argument("--bant", type=float)
    a.add_argument("--esik", type=float, help="profilin yüksek güven eşiğini değiştirir (deneme)")
    a.add_argument("--imgsz", type=int, help="profilin model girdi boyunu değiştirir (deneme)")
    g = a.parse_args()
    ayar = json.loads(Path(g.ayar).read_text(encoding="utf-8"))
    pr = katalog.PROFILLER[ayar.get("profil") or katalog.VARSAYILAN_PROFIL]
    if g.esik is not None:
        pr["esik"] = g.esik
    if g.imgsz is not None:
        pr["imgsz"] = g.imgsz
    if g.cizgi:
        x1, y1, x2, y2 = (float(v) for v in g.cizgi.split(","))
        ayar["kapilar"] = [{"ad": "Kapı", "cizgi": [[x1, y1], [x2, y2]], "ic": [float(v) for v in g.ic.split(",")]}]
    if g.bant is not None:
        ayar["bant"] = g.bant
    print(json.dumps(olc(g.video, ayar, g.cikti, g.hiz), ensure_ascii=False))


if __name__ == "__main__":
    main()
