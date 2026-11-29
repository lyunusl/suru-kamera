"""Sürü Kamera kataloğu: sınıflar, kamera profilleri (Ahır, Kümes) ve uyarı kuralları.

Panel ve AugeLab Studio'daki motor aynı kataloğu kullanır. Model COCO ile eğitilmiş YOLO11s'tir; kullanılan sınıflar:

  bird → kanatli (Kanatlı, tavuk) · sheep → koyun (Koyun/keçi) · cow → sigir (Sığır) · horse → at (At)
  dog → kopek: algılanır ve gösterilir, hiçbir zaman sayılmaz
  person → insan: yalnızca kaydedilen karelerde ve kliplerde kişileri bulanıklaştırmak için; sayılmaz, izlenmez

Kural "durum" alanları:
  "hazir"     hayvanlı gerçek video üzerinde sınandı (bu sürümde hiçbir kural bu durumda değildir)
  "deneysel"  mantık yapay tespit dizileriyle sınandı (egitim/dene_sayim.py), hayvanlı gerçek videoda doğrulanmadı
  "sinirli"   çalışır ama bilinen önemli bir sınırı var
  "yok"       kapalı
"""
from __future__ import annotations

import os
import time

KATEGORILER = {
    "sayim": "Sayım",
    "cikis": "Giriş-çıkış",
    "kapi": "Kapı",
}

# COCO sınıf numarası → Sürü Kamera sınıfı
COCO = {19: "sigir", 18: "koyun", 17: "at", 14: "kanatli", 16: "kopek", 0: "insan"}
SINIF_ADLARI = {"sigir": "Sığır", "koyun": "Koyun/keçi", "at": "At", "kanatli": "Kanatlı (tavuk)", "kopek": "Köpek", "insan": "İnsan"}
KISA_ADLAR = {"sigir": "sığır", "koyun": "koyun/keçi", "at": "at", "kanatli": "kanatlı", "kopek": "köpek", "insan": "kişi"}
SAYILABILIR = ("sigir", "koyun", "at", "kanatli")   # köpek ve insan hiçbir zaman sayılmaz
HAYVANLAR = SAYILABILIR + ("kopek",)                 # izlenen sınıflar (köpek gösterilir ama sayılmaz)

# Kamera profilleri. capa: sayım çizgisini geçtiği bakılan nokta ("alt": kutunun alt ortası, yandan bakan kamerada
# ayakların yeri; "merkez": kutunun ortası, tepeden ya da açılı bakan kamerada). imgsz: modelin girdisinin uzun kenarı.
# esik: izlemenin "yüksek güven" eşiği (ByteTrack'in ilk aşaması). analiz_hizi: saniyede en çok kaç kare analiz edilir.
PROFILLER = {
    "ahir": {"ad": "Ahır (sığır, koyun/keçi, at)", "siniflar": ["sigir", "koyun", "at"], "capa": "alt", "imgsz": 640,
             "esik": 0.20, "analiz_hizi": 12.0, "yigilma_sayi": 5, "yigilma_sn": 20.0},
    "kumes": {"ad": "Kümes (kanatlı)", "siniflar": ["kanatli"], "capa": "merkez", "imgsz": 960,
              "esik": 0.15, "analiz_hizi": 12.0, "yigilma_sayi": 15, "yigilma_sn": 20.0},
}
VARSAYILAN_PROFIL = "ahir"
DUSUK_ESIK = 0.10   # ByteTrack'in ikinci aşaması: bu güvenin üstündeki tespitler yalnızca süren izleri sürdürmek için kullanılır
INSAN_ESIK = 0.25   # kişi bulanıklaştırma (sayılmaz): düşük eşik, kaçırmaktansa fazla bulanıklaştırmak
VARSAYILAN_BANT = 0.03  # sayım çizgisinin iki yanındaki kararsız bant: karenin uzun kenarının oranı

KURALLAR: list[dict] = [
    {"kod": "eksik_hayvan", "ad": "Eksik hayvan", "kategori": "sayim", "duzey": "yuksek", "onem": 4, "taban": 4, "durum": "deneysel",
     "aciklama": "Kapanış saatinde içerideki hayvan sayısı beklenen sayıdan az."},
    {"kod": "izin_disi_cikis", "ad": "İzin dışı saatte çıkış", "kategori": "cikis", "duzey": "kritik", "onem": 5, "taban": 4,
     "durum": "deneysel", "aciklama": "Çıkışa izin verilen saatlerin dışında kapıdan dışarı hayvan çıktı."},
    {"kod": "kapida_yigilma", "ad": "Kapıda yığılma", "kategori": "kapi", "duzey": "yuksek", "onem": 3, "taban": 3, "durum": "deneysel",
     "aciklama": "Kapı çizgisinin yakınında uzun süre çok sayıda hayvan bekliyor."},
]
for _k in KURALLAR:
    _k["ciddi"] = _k["duzey"] == "kritik"

KURAL = {k["kod"]: k for k in KURALLAR}

try:  # sınama sonuçları (egitim/dene_sayim.py yazar): panelde özelliğin yanında gösterilir
    from .sinama import OZELLIKLER, SINAMA
except ImportError:
    SINAMA, OZELLIKLER = {}, {}
for _k in KURALLAR:
    if _k["kod"] in SINAMA:
        _k["sinama"] = SINAMA[_k["kod"]]

MODEL_DOSYASI = "suru-yolo11s.onnx"
MODEL_DOSYALARI = [MODEL_DOSYASI]
MODEL_KLASORU = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "modeller")


def model_var(yol: str) -> bool:
    return os.path.isfile(yol)


_EKSIK = {"t": 0.0, "klasor": None, "v": {}}


def eksik_modeller(klasor: str | None = None) -> dict[str, str]:
    """Model dosyası yerinde değilse çalışamayacak kurallar: {kural kodu: eksik dosyanın adı}. Sonuç beş saniye saklanır."""
    klasor = klasor or MODEL_KLASORU
    simdi = time.monotonic()
    if _EKSIK["klasor"] == klasor and simdi - _EKSIK["t"] < 5.0:
        return _EKSIK["v"]
    out = {} if model_var(os.path.join(klasor, MODEL_DOSYASI)) else {k["kod"]: MODEL_DOSYASI for k in KURALLAR}
    _EKSIK.update(t=simdi, klasor=klasor, v=out)
    return out


def profil(ayar: dict) -> dict:
    """Kameranın profili; ayardaki "siniflar", "esik", "imgsz", "analiz_hizi", "capa" profilin değerlerini değiştirir."""
    kod = ayar.get("profil") if ayar.get("profil") in PROFILLER else VARSAYILAN_PROFIL
    p = {**PROFILLER[kod], "kod": kod}
    siniflar = [s for s in (ayar.get("siniflar") or []) if s in SAYILABILIR]
    if siniflar:
        p["siniflar"] = siniflar
    for alan, en_az, en_cok in (("esik", 0.05, 0.95), ("analiz_hizi", 0.5, 15.0)):
        try:
            if ayar.get(alan) is not None:
                p[alan] = min(en_cok, max(en_az, float(ayar[alan])))
        except (TypeError, ValueError):
            pass
    try:
        if ayar.get("imgsz") is not None:
            p["imgsz"] = int(min(1280, max(320, int(ayar["imgsz"]))) // 32 * 32)
    except (TypeError, ValueError):
        pass
    if ayar.get("capa") in ("alt", "merkez"):
        p["capa"] = ayar["capa"]
    return p


def esikler(ayar: dict) -> dict:
    """Algılayıcının eşikleri: {"yuksek", "dusuk", "insan", "imgsz"}."""
    p = profil(ayar)
    return {"yuksek": p["esik"], "dusuk": min(DUSUK_ESIK, p["esik"]), "insan": INSAN_ESIK, "imgsz": p["imgsz"]}


def bant(ayar: dict) -> float:
    try:
        return min(0.2, max(0.005, float(ayar.get("bant", VARSAYILAN_BANT))))
    except (TypeError, ValueError):
        return VARSAYILAN_BANT


def coz(ayar: dict) -> list[dict]:
    """Kamera ayarındaki "kurallar" listesini katalogla birleştirir. Liste yoksa bütün kurallar (kuralın ayarı eksikse
    motor o kuralı zaten değerlendirmez: beklenen sayı yoksa eksik hayvan, çıkış saati yoksa izin dışı çıkış)."""
    istenen = ayar.get("kurallar")
    eksik = eksik_modeller()
    if istenen is None:
        return [dict(k) for k in KURALLAR if k["durum"] != "yok" and k["kod"] not in eksik]
    out = []
    for i in istenen:
        taban = KURAL.get(i.get("kod", ""))
        if taban is None or taban["durum"] == "yok" or i.get("kapali") or taban["kod"] in eksik:
            continue
        out.append({**taban, **{a: v for a, v in i.items() if a != "kapali"}})
    return out


def olasilik(sure_sn: float, taban: int = 3) -> int:
    """1-5: kuralın taban olasılığı; olay sürdükçe artar (60 sn ve 300 sn'de birer basamak)."""
    return int(min(5, max(1, int(taban) + (sure_sn >= 60) + (sure_sn >= 300))))


def risk(onem: int, olas: int) -> int:
    """Önem puanı = önem × olasılık (1-25)."""
    return int(onem) * int(olas)


def saat_dk(metin) -> int | None:
    """"HH:MM" → günün dakikası; geçersizse None."""
    try:
        s, d = str(metin).strip().split(":")[:2]
        s, d = int(s), int(d)
    except (ValueError, AttributeError):
        return None
    return s * 60 + d if 0 <= s < 24 and 0 <= d < 60 else None


def aralikta(dk: int, araliklar: list[dict]) -> bool:
    """Günün dakikası verilen saat aralıklarından birinin içinde mi (gece yarısını aşan aralık da olur: 22:00-06:00)."""
    for a in araliklar or []:
        b, s = saat_dk(a.get("bas")), saat_dk(a.get("bit"))
        if b is None or s is None:
            continue
        if (b <= dk < s) if b < s else (dk >= b or dk < s):
            return True
    return False
