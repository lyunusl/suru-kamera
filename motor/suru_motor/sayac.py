"""Sayım çizgileri (kapılar): izlerin çizgiyi hangi yönde geçtiğini sayar. Yalnızca numpy kullanır.

Kapı ayarı (kareye göre 0-1):
  {"ad": "Ana kapı", "cizgi": [[x1, y1], [x2, y2]], "ic": [x, y]}     ic: çizginin "içeri" (ahır/kümes) tarafındaki bir nokta

Geçiş kuralları:
  - Bakılan nokta (çapa) profilden gelir: kutunun alt ortası ("alt") ya da ortası ("merkez").
  - Çizginin iki yanında `bant` genişliğinde kararsız bir şerit vardır. Çapa bir yanda şeridin dışındayken öbür yanda
    şeridin dışına geçerse geçiş olur; şeridin içindeki oynama (çizginin üstünde duran hayvan) hiçbir şey saymaz.
  - Geçiş, yeni yanda ikinci kez görülünce kesinleşir (tek karelik sıçrama sayılmaz). İz yeni yanda bir kez görülüp
    kaybolursa (kapıdan geçip gözden çıkan hayvan) geçiş yine sayılır.
  - Çizgi parçasının ucundan dolaşarak yan değiştiren iz sayılmaz (yanı güncellenir).
  - Geri dönen iz ters yönde sayılır: giren ve çıkan birlikte artar, içerideki sayı doğru kalır.
  - İçeri geçiş "giren", dışarı geçiş "çıkan"dır. Sınıf başına: içeride = başlangıç + giren − çıkan.
  - Geçiş, o anki çoğunluk sınıfına yazılır. İz bittiğinde çoğunluk sınıfı değişmişse sayım son sınıfa taşınır; sınıf
    sayılmayan bir sınıfa (köpek) dönerse sayım geri alınır.
"""
from __future__ import annotations

import math

import numpy as np

UC_PAYI = 0.15  # çizgi parçasının uçlarında tolerans (parça uzunluğunun oranı)


class Kapi:
    def __init__(self, i: int, kapi: dict, W: int, H: int, bant_px: float):
        olcek = np.array([W, H], np.float64)
        self.no = i
        self.ad = str(kapi.get("ad") or f"Kapı {i + 1}")
        self.a, self.b = (np.array(p, np.float64) * olcek for p in kapi["cizgi"][:2])
        self.bant = float(bant_px)
        ic = np.array(kapi["ic"], np.float64) * olcek
        isaret = self._isaretli(ic)
        self.yon = 1.0 if isaret >= 0 else -1.0
        self.gecerli = abs(isaret) > 1e-6 and float(np.hypot(*(self.b - self.a))) > 1.0

    def _isaretli(self, p) -> float:
        (ax, ay), (bx, by) = self.a, self.b
        L = math.hypot(bx - ax, by - ay) or 1.0
        return ((bx - ax) * (p[1] - ay) - (by - ay) * (p[0] - ax)) / L

    def taraf(self, p) -> float:
        """İşaretli uzaklık (piksel): içeri tarafı artı."""
        return self._isaretli(p) * self.yon

    def izdusum(self, p) -> float:
        """Noktanın çizgi parçası üzerindeki izdüşümü (0: a ucu, 1: b ucu)."""
        d = self.b - self.a
        L = float(d @ d)
        return float((np.asarray(p, np.float64) - self.a) @ d / L) if L > 1e-9 else -1.0

    def uzerinde(self, p, pay: float = UC_PAYI) -> bool:
        return -pay <= self.izdusum(p) <= 1 + pay

    def uzaklik(self, p) -> float:
        """Noktanın çizgi parçasına uzaklığı (piksel)."""
        u = min(1.0, max(0.0, self.izdusum(p)))
        q = self.a + u * (self.b - self.a)
        return float(np.hypot(*(np.asarray(p, np.float64) - q)))

    def ozet(self) -> dict:
        return {"ad": self.ad, "a": self.a.tolist(), "b": self.b.tolist(), "yon": self.yon}


def capa(kutu, tur: str) -> tuple[float, float]:
    x1, y1, x2, y2 = (float(v) for v in kutu)
    return ((x1 + x2) / 2, y2) if tur == "alt" else ((x1 + x2) / 2, (y1 + y2) / 2)


class Sayac:
    """Bir kameranın sayacı. `adim()` her analiz karesinde izleyicinin sonucuyla çağrılır."""

    def __init__(self, kapilar: list[dict], W: int, H: int, bant: float = 0.03, sayilan=("sigir", "koyun", "at", "kanatli"),
                 capa_turu: str = "alt", baslangic: dict | None = None, onay_kare: int = 2):
        bant_px = max(2.0, bant * max(W, H))
        self.kapilar = [k for k in (Kapi(i, z, W, H, bant_px) for i, z in enumerate(kapilar or [])
                                    if len(z.get("cizgi") or []) >= 2 and z.get("ic") is not None) if k.gecerli]
        self.sayilan = tuple(sayilan)
        self.capa_turu = capa_turu
        self.onay_kare = max(1, int(onay_kare))
        self.baslangic = {s: int(v) for s, v in (baslangic or {}).items() if s in self.sayilan}
        self.giren = {s: 0 for s in self.sayilan}
        self.cikan = {s: 0 for s in self.sayilan}
        self.kapi_sayim = {k.no: {"giren": 0, "cikan": 0} for k in self.kapilar}
        self.durum: dict[int, dict] = {}       # iz kimliği → {kapı no: {"taraf": ±1 | None, "bekleyen": (yan, n) | None}}
        self.gecisler: dict[int, list] = {}    # iz kimliği → [[kapı no, yön (+1 giren / -1 çıkan), t, yazıldığı sınıf | None]]
        self.duzeltme = 0                       # iz bitince sınıfı değiştirilen geçiş sayısı

    # ---------------------------------------------------------------- sayılar
    def iceride(self) -> dict:
        return {s: self.baslangic.get(s, 0) + self.giren[s] - self.cikan[s] for s in self.sayilan}

    def durum_ozeti(self) -> dict:
        return {"baslangic": {s: self.baslangic.get(s, 0) for s in self.sayilan}, "giren": dict(self.giren), "cikan": dict(self.cikan),
                "iceride": self.iceride()}

    def yukle(self, d: dict) -> None:
        """Önceki sayıları sürdürür (aynı sıfırlamaya ait kayıt)."""
        for alan in ("baslangic", "giren", "cikan"):
            for s, v in (d.get(alan) or {}).items():
                if s in self.sayilan:
                    getattr(self, alan)[s] = int(v)

    def sifirla(self, baslangic: dict | None = None) -> None:
        """Giren ve çıkan sıfırlanır; başlangıç verilmezse içerideki sayı yeni başlangıç olur (içeride değişmez)."""
        ic = self.iceride()
        self.baslangic = {s: int((baslangic or ic).get(s, 0)) for s in self.sayilan}
        self.giren = {s: 0 for s in self.sayilan}
        self.cikan = {s: 0 for s in self.sayilan}
        self.kapi_sayim = {k.no: {"giren": 0, "cikan": 0} for k in self.kapilar}

    def _yaz(self, sinif: str | None, yon: int, kapi: int | None, isaret: int = 1) -> None:
        if sinif not in self.sayilan:
            return
        (self.giren if yon > 0 else self.cikan)[sinif] += isaret
        if kapi is not None and kapi in self.kapi_sayim:
            self.kapi_sayim[kapi]["giren" if yon > 0 else "cikan"] += isaret

    # ---------------------------------------------------------------- kare
    def _gecis(self, iz, kapi: Kapi, yan: int, t: float, out: list) -> None:
        d = self.durum[iz.kimlik][kapi.no]
        d["taraf"], d["bekleyen"] = yan, None
        sinif = iz.sinif()
        yazilan = sinif if sinif in self.sayilan else None
        self.gecisler.setdefault(iz.kimlik, []).append([kapi.no, yan, t, yazilan])
        self._yaz(yazilan, yan, kapi.no)
        out.append({"iz": iz.kimlik, "kapi": kapi.ad, "kapi_no": kapi.no, "yon": "giren" if yan > 0 else "cikan", "sinif": sinif,
                    "sayildi": yazilan is not None, "t": t, "xy": capa(iz.olcum, self.capa_turu)})

    def _gozle(self, iz, t: float, out: list) -> None:
        p = capa(iz.olcum, self.capa_turu)
        kd = self.durum.setdefault(iz.kimlik, {})
        for kapi in self.kapilar:
            d = kd.setdefault(kapi.no, {"taraf": None, "bekleyen": None})
            u = kapi.taraf(p)
            if abs(u) < kapi.bant:      # kararsız şerit: hiçbir şey değişmez
                continue
            yan = 1 if u > 0 else -1
            if d["taraf"] is None:
                d["taraf"] = yan
                continue
            if yan == d["taraf"]:
                d["bekleyen"] = None
                continue
            if not kapi.uzerinde(p):    # çizgi parçasının dışından dolaşarak yan değiştirdi: sayılmaz
                d["taraf"], d["bekleyen"] = yan, None
                continue
            n = d["bekleyen"][1] + 1 if d["bekleyen"] and d["bekleyen"][0] == yan else 1
            d["bekleyen"] = (yan, n)
            if n >= self.onay_kare:
                self._gecis(iz, kapi, yan, t, out)

    def _bekleyeni_say(self, iz, t: float, out: list) -> None:
        """İz yeni yanda görülüp kayboldu: bekleyen geçiş sayılır."""
        for kapi in self.kapilar:
            d = (self.durum.get(iz.kimlik) or {}).get(kapi.no)
            if d and d["bekleyen"]:
                self._gecis(iz, kapi, d["bekleyen"][0], t, out)

    def _bitir(self, iz) -> None:
        """İz silindi: geçişleri son çoğunluk sınıfına taşınır."""
        son = iz.sinif()
        son = son if son in self.sayilan else None
        for g in self.gecisler.pop(iz.kimlik, []):
            if g[3] != son:
                self._yaz(g[3], g[1], g[0], -1)
                self._yaz(son, g[1], g[0], +1)
                g[3] = son
                self.duzeltme += 1
        self.durum.pop(iz.kimlik, None)

    def adim(self, t: float, sonuc: dict) -> list[dict]:
        """sonuc: Izleyici.adim()'ın dönüşü. Dönüş: bu karede kesinleşen geçişler."""
        out: list[dict] = []
        if not self.kapilar:
            for iz in sonuc["biten"]:
                self.durum.pop(iz.kimlik, None)
            return out
        for iz in sonuc["guncel"]:
            self._gozle(iz, t, out)
        for iz in sonuc["kaybolan"]:
            self._bekleyeni_say(iz, t, out)
        for iz in sonuc["biten"]:
            if iz.durum != "aday":
                self._bekleyeni_say(iz, t, out)
            self._bitir(iz)
        return out

    def kapat(self, izler) -> list[dict]:
        """Akış bitti: bekleyen geçişler sayılır, izlerin sınıfları kesinleşir."""
        out: list[dict] = []
        for iz in izler:
            if iz.durum != "aday":
                self._bekleyeni_say(iz, iz.son_t, out)
            self._bitir(iz)
        return out
