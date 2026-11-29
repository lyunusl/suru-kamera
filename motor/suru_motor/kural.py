"""Sürü motoru: analiz edilen her karenin tespitlerini izler, sayım çizgilerinden geçişleri sayar ve uyarıları üretir.

Uyarılar (katalog.KURALLAR):
  eksik_hayvan     kapanış saati geldiğinde sınıf başına içeride < beklenen → eksik sayılarıyla bir uyarı (günde bir kez)
  izin_disi_cikis  çıkışa izin verilen saatlerin dışında bir hayvan dışarı çıktı (art arda çıkışlar tek uyarıda toplanır)
  kapida_yigilma   kapı çizgisinin yakınında en az N hayvan en az T saniye boyunca bekliyor

Sayılar (giren / çıkan / içeride, sınıf başına) motorda tutulur ve `durum_dosyasi`na yazılır (panel canlı sayıları
buradan okur, canlı kamerada Studio yeniden başlasa da sayım bu dosyadan sürer). Panel "başlangıç sayısını ayarla /
sıfırla" dediğinde kamera ayarındaki "sayim.sifirlama" damgası değişir; motor o zaman yeni başlangıç sayısıyla baştan sayar.
İsteğe bağlı günlük sıfırlama saatinde giren ve çıkan sıfırlanır, içerideki sayı aynen yeni başlangıç olur.

Yalnızca numpy ve OpenCV kullanır; AugeLab Studio'nun içinde (Sürü Sayım bloğu) çalışır.
"""
from __future__ import annotations

import datetime as dt
import json
import os
import uuid

from . import katalog
from .izleyici import Izleyici
from .sayac import Sayac, capa

TUTMA_SN = 5.0            # uyarının koşulu bu kadar süre sağlanmazsa olay kapanır
YIGILMA_ARA_SN = 2.0      # yığılmada sayının kısa süre eşiğin altına düşmesi süreyi bozmaz
VARSAYILAN_YIGILMA_BANT = 0.10  # kapı çizgisine bu kadar yakın (karenin uzun kenarının oranı) hayvanlar "kapıda" sayılır
DURUM_YAZMA_SN = 1.0      # sayım dosyası en çok bu sıklıkla yazılır


class Motor:
    """Bir kameranın motoru. `adim()` her görüntü karesi için çağrılır."""

    def __init__(self, ayar: dict, W: int, H: int, bas_zaman: dt.datetime, kare_araligi: float = 0.2,
                 durum_dosyasi: str | None = None, onceki: dict | None = None):
        self.ayar, self.W, self.H = ayar, W, H
        self.bas_zaman = bas_zaman
        self.aralik = kare_araligi
        self.profil = katalog.profil(ayar)
        self.sayilan = tuple(self.profil["siniflar"])
        self.kurallar = {k["kod"]: k for k in katalog.coz(ayar)}
        self.izleyici = Izleyici(yuksek=self.profil["esik"], dusuk=min(katalog.DUSUK_ESIK, self.profil["esik"]),
                                 siniflar=katalog.HAYVANLAR)
        sayim = ayar.get("sayim") or {}
        self.sifirlama_damgasi = str(sayim.get("sifirlama") or "")
        self.sayac = Sayac(ayar.get("kapilar") or [], W, H, katalog.bant(ayar), self.sayilan, self.profil["capa"],
                           {s: v for s, v in (sayim.get("baslangic") or {}).items()})
        self.durum_dosyasi = durum_dosyasi
        self.gun_sifirlama = ""          # günlük sıfırlamanın en son yapıldığı gün (YYYY-AA-GG)
        if onceki and str(onceki.get("ayar_sifirlama") or "") == self.sifirlama_damgasi:
            self.sayac.yukle(onceki)
            self.gun_sifirlama = str(onceki.get("gun_sifirlama") or "")
        self.beklenen = {s: int(v) for s, v in (sayim.get("beklenen") or {}).items() if s in self.sayilan and str(v).strip() not in ("", "None")}
        self.kapanis = katalog.saat_dk(sayim.get("kapanis_saati"))
        self.gunluk_sifirlama = katalog.saat_dk(sayim.get("sifirlama_saati"))
        self.cikis_saatleri = [a for a in (sayim.get("cikis_saatleri") or []) if katalog.saat_dk(a.get("bas")) is not None
                               and katalog.saat_dk(a.get("bit")) is not None]
        yig = ayar.get("yigilma") or {}
        try:
            self.yig_sayi = max(1, int(yig.get("sayi", self.profil["yigilma_sayi"])))
            self.yig_sn = max(1.0, float(yig.get("sn", self.profil["yigilma_sn"])))
            self.yig_bant = max(0.01, min(0.5, float(yig.get("bant", VARSAYILAN_YIGILMA_BANT)))) * max(W, H)
        except (TypeError, ValueError):
            self.yig_sayi, self.yig_sn, self.yig_bant = self.profil["yigilma_sayi"], self.profil["yigilma_sn"], VARSAYILAN_YIGILMA_BANT * max(W, H)
        self._yig = {"bas": None, "son_dolu": None, "sayi": 0}
        self.acik: dict[str, dict] = {}      # kural kodu → süren olay
        self.sira: dict[str, int] = {}
        self.son_an: dt.datetime | None = None
        self.son_t: float | None = None
        self.son = {"izler": [], "kisiler": []}
        self.son_gecisler: list[dict] = []   # son birkaç saniyenin geçişleri (çizimde kısa süre parlar)
        self._son_yazma = -1e9
        self._degisti = True
        self._sifirla_olcum()

    # ---------------------------------------------------------------- zaman
    def an(self, t: float) -> dt.datetime:
        return self.bas_zaman + dt.timedelta(seconds=t)

    @staticmethod
    def _gecti(once: dt.datetime | None, simdi: dt.datetime, dk: int | None) -> bool:
        """`once` ile `simdi` arasında günün `dk` dakikası geçildi mi (gece yarısını aşan aralık da)."""
        if dk is None or once is None or simdi <= once:
            return False
        gun = simdi.replace(hour=dk // 60, minute=dk % 60, second=0, microsecond=0)
        for aday in (gun, gun - dt.timedelta(days=1)):
            if once < aday <= simdi:
                return True
        return False

    # ---------------------------------------------------------------- ölçüm (30 sn'lik dilimler)
    def _sifirla_olcum(self) -> None:
        self.o_bas = None
        self.o_son = None
        self.o_analiz = 0
        self.o_giren = {s: 0 for s in self.sayilan}
        self.o_cikan = {s: 0 for s in self.sayilan}
        self.o_gorulen = {s: 0 for s in katalog.HAYVANLAR}
        self.o_sayim = self.sayac.durum_ozeti()

    def olcum(self) -> dict | None:
        """Son çağrıdan bu yana biriken sayılar: dilimdeki giren/çıkan (sınıf başına), dilim sonundaki içeride, aynı anda en
        çok görülen hayvan sayısı. Sayaçlar sıfırlanır. Giren/çıkan, sayaç toplamlarının farkıdır: iz bitince sınıfı
        düzeltilen geçişler de doğru dilime yansır."""
        if self.o_bas is None or not self.o_analiz:
            return None
        simdi = self.sayac.durum_ozeti()
        once = self.o_sayim
        giren = {s: simdi["giren"][s] - once["giren"].get(s, 0) for s in self.sayilan}
        cikan = {s: simdi["cikan"][s] - once["cikan"].get(s, 0) for s in self.sayilan}
        if once["baslangic"] != simdi["baslangic"]:   # dilim içinde sıfırlama oldu: dilim sıfırlamadan sonrasını sayar
            giren, cikan = dict(simdi["giren"]), dict(simdi["cikan"])
        out = {
            "bas": self.an(self.o_bas).replace(microsecond=0).isoformat(),
            "sure_sn": round(self.o_son - self.o_bas + self.aralik, 2), "analiz": self.o_analiz,
            "profil": self.profil["kod"], "siniflar": list(self.sayilan),
            "giren": giren, "cikan": cikan, "iceride": simdi["iceride"], "baslangic": simdi["baslangic"],
            "toplam_giren": simdi["giren"], "toplam_cikan": simdi["cikan"],
            "gorulen": {s: n for s, n in self.o_gorulen.items() if n},
            "kapilar": [{"ad": k.ad, **self.sayac.kapi_sayim[k.no]} for k in self.sayac.kapilar],
        }
        self._sifirla_olcum()
        self.o_sayim = simdi
        return out

    # ---------------------------------------------------------------- sayım dosyası
    def sayim_durumu(self, t: float | None = None) -> dict:
        an = self.an(t if t is not None else (self.son_t or 0.0))
        return {"ayar_sifirlama": self.sifirlama_damgasi, "gun_sifirlama": self.gun_sifirlama, "guncelleme": an.replace(microsecond=0).isoformat(),
                "profil": self.profil["kod"], "siniflar": list(self.sayilan), **self.sayac.durum_ozeti(),
                "kapilar": [{"ad": k.ad, **self.sayac.kapi_sayim[k.no]} for k in self.sayac.kapilar],
                "gorunen": {s: sum(1 for iz in self.son["izler"] if iz["s"] == s) for s in katalog.HAYVANLAR},
                "beklenen": self.beklenen, "duzeltme": self.sayac.duzeltme}

    def durumu_yaz(self, t: float, zorla: bool = False) -> None:
        if not self.durum_dosyasi or not (zorla or (self._degisti and t - self._son_yazma >= DURUM_YAZMA_SN) or t - self._son_yazma >= 10.0):
            return
        self._son_yazma, self._degisti = t, False
        try:
            os.makedirs(os.path.dirname(self.durum_dosyasi), exist_ok=True)
            gecici = self.durum_dosyasi + ".tmp"
            with open(gecici, "w", encoding="utf-8") as f:
                json.dump(self.sayim_durumu(t), f, ensure_ascii=False)
            os.replace(gecici, self.durum_dosyasi)
        except OSError:  # panel dosyayı o anda okuyor olabilir: bir sonraki karede yeniden denenir
            self._degisti = True

    # ---------------------------------------------------------------- olaylar
    def _ac(self, kod: str, t: float, bilgi: dict, baslayan: list) -> dict | None:
        k = self.kurallar.get(kod)
        if k is None:
            return None
        o = self.acik.get(kod)
        if o is None:
            self.sira[kod] = self.sira.get(kod, 0) + 1
            o = self.acik[kod] = {"kimlik": uuid.uuid4().hex, "k": k, "kural": kod, "bas": t, "son": t, "m": bilgi.get("m") or (0.5, 0.5),
                                  "bolge": bilgi.get("bolge"), "metin": "", "sira": self.sira[kod], "ek": {}}
            baslayan.append(o)
        o["son"] = t
        if bilgi.get("m"):
            o["m"] = bilgi["m"]
        if bilgi.get("metin"):
            o["metin"] = bilgi["metin"]
        o["ek"].update(bilgi.get("ek") or {})
        return o

    def _kayit(self, o: dict, t: float, bitti: bool = False) -> dict:
        """Olayın panele giden kaydı."""
        k = o["k"]
        sure = max(0.0, t - o["bas"])
        olas = katalog.olasilik(sure, k.get("taban", 3))
        return {
            "kimlik": o["kimlik"], "bitti": bitti, "kural": k["kod"], "kural_ad": k["ad"], "kategori": k["kategori"], "duzey": k["duzey"],
            "bolge": o["bolge"], "onem": int(k["onem"]), "olasilik": olas, "puan": katalog.risk(k["onem"], olas), "ciddi": int(bool(k.get("ciddi"))),
            "zaman": self.an(o["bas"]).replace(microsecond=0).isoformat(), "bas": round(o["bas"], 2),
            "sure_sn": round(sure, 1), "x": round(float(o["m"][0]), 4), "y": round(float(o["m"][1]), 4),
            "aciklama": o["metin"] or k["aciklama"], "ek": o["ek"],
        }

    def _metin_sayilar(self, d: dict) -> str:
        return ", ".join(f"{n} {katalog.KISA_ADLAR[s]}" for s, n in d.items() if n)

    def _eksik(self, t: float, an: dt.datetime, baslayan: list) -> None:
        if "eksik_hayvan" not in self.kurallar or not self.beklenen or not self._gecti(self.son_an, an, self.kapanis):
            return
        ic = self.sayac.iceride()
        eksik = {s: b - ic.get(s, 0) for s, b in self.beklenen.items() if ic.get(s, 0) < b}
        if not eksik:
            return
        parca = [f"{katalog.KISA_ADLAR[s]}: içeride {ic.get(s, 0)}, beklenen {self.beklenen[s]} ({n} eksik)" for s, n in eksik.items()]
        self._ac("eksik_hayvan", t, {"metin": f"Kapanış saatinde ({an:%H:%M}) eksik hayvan var. " + "; ".join(parca) + ".",
                                     "ek": {"eksik": eksik, "iceride": ic, "beklenen": self.beklenen}}, baslayan)

    def _cikislar(self, t: float, an: dt.datetime, gecisler: list, baslayan: list) -> None:
        if "izin_disi_cikis" not in self.kurallar or not self.cikis_saatleri:
            return
        dk = an.hour * 60 + an.minute
        cik = [g for g in gecisler if g["yon"] == "cikan" and g["sayildi"]]
        if not cik or katalog.aralikta(dk, self.cikis_saatleri):
            return
        o = self.acik.get("izin_disi_cikis")
        sayilar = dict((o or {}).get("ek", {}).get("cikan") or {})
        for g in cik:
            sayilar[g["sinif"]] = sayilar.get(g["sinif"], 0) + 1
        izinli = ", ".join(f"{a['bas']}-{a['bit']}" for a in self.cikis_saatleri)
        m = (cik[-1]["xy"][0] / self.W, cik[-1]["xy"][1] / self.H)
        self._ac("izin_disi_cikis", t, {"m": m, "bolge": cik[-1]["kapi"], "ek": {"cikan": sayilar},
                                        "metin": f"İzin dışı saatte ({an:%H:%M}) kapıdan dışarı çıktı: {self._metin_sayilar(sayilar)}. "
                                                 f"Çıkışa izin verilen saatler: {izinli}."}, baslayan)

    def _yigilma(self, t: float, baslayan: list) -> None:
        if "kapida_yigilma" not in self.kurallar or not self.sayac.kapilar:
            return
        en_cok, yer, kapi_ad = 0, None, None
        for kapi in self.sayac.kapilar:
            yakin = [capa(iz.olcum, self.profil["capa"]) for iz in self.izleyici.gorunen() if iz.sinif() in self.sayilan]
            yakin = [p for p in yakin if kapi.uzaklik(p) <= self.yig_bant and kapi.uzerinde(p, 0.25)]
            if len(yakin) > en_cok:
                en_cok, kapi_ad = len(yakin), kapi.ad
                yer = (sum(p[0] for p in yakin) / len(yakin) / self.W, sum(p[1] for p in yakin) / len(yakin) / self.H)
        y = self._yig
        if en_cok >= self.yig_sayi:
            if y["bas"] is None or (y["son_dolu"] is not None and t - y["son_dolu"] > YIGILMA_ARA_SN):
                y["bas"] = t
            y["son_dolu"], y["sayi"] = t, max(y["sayi"], en_cok)
            if t - y["bas"] >= self.yig_sn:
                self._ac("kapida_yigilma", t, {"m": yer, "bolge": kapi_ad, "ek": {"en_cok": y["sayi"]},
                                               "metin": f"{kapi_ad}: kapının yakınında {self.yig_sn:g} saniyeden uzun süredir en az {self.yig_sayi} "
                                                        f"hayvan bekliyor (en çok {y['sayi']})."}, baslayan)
        elif y["son_dolu"] is None or t - y["son_dolu"] > YIGILMA_ARA_SN:
            y["bas"], y["sayi"] = None, 0

    def _gunluk(self, an: dt.datetime) -> None:
        if self.gunluk_sifirlama is None or not self._gecti(self.son_an, an, self.gunluk_sifirlama):
            return
        gun = an.date().isoformat()
        if self.gun_sifirlama == gun:
            return
        self.sayac.sifirla()
        self.gun_sifirlama = gun
        self._degisti = True

    # ---------------------------------------------------------------- kare
    def adim(self, t: float, tespitler: list[dict], yeni: bool = True, kare=None) -> dict:
        """`yeni`: bu karenin tespitleri yeni bir analizden mi geliyor (değilse yalnızca zaman ilerler).
        `kare`: tespitlerin geldiği görüntü (verilirse izleyici tespiti kaçan hayvanı optik akışla izlemeyi sürdürür).
        Dönüş: {"izler", "kisiler" (çizilecekler), "gecisler" (bu karede kesinleşen geçişler), "baslayan",
                "biten", "suren" (kayıtlar), "acik" (süren olaylar), "sayim" (sınıf başına sayılar)}."""
        an = self.an(t)
        baslayan, biten, gecisler = [], [], []
        if yeni:
            self._gunluk(an)
            sonuc = self.izleyici.adim(t, tespitler, kare)
            gecisler = self.sayac.adim(t, sonuc)
            if gecisler or sonuc["biten"]:
                self._degisti = True
            if self.o_bas is None:
                self.o_bas = t
            self.o_son = t
            self.o_analiz += 1
            gorunen = self.izleyici.gorunen()
            for s in katalog.HAYVANLAR:
                self.o_gorulen[s] = max(self.o_gorulen[s], sum(1 for iz in gorunen if iz.sinif() == s))
            self.son = {
                "izler": [{"kimlik": iz.kimlik, "s": iz.sinif(), "b": [float(v) for v in iz.olcum], "p": iz.guven,
                           "sayilan": iz.sinif() in self.sayilan, "capa": capa(iz.olcum, self.profil["capa"])} for iz in gorunen],
                "kisiler": [d["b"] for d in tespitler if d.get("s") == "insan"],
            }
            self.son_gecisler = [g for g in self.son_gecisler if t - g["t"] <= 2.0] + gecisler
            self._eksik(t, an, baslayan)
            self._cikislar(t, an, gecisler, baslayan)
            self._yigilma(t, baslayan)
            for kod, o in list(self.acik.items()):
                if t - o["son"] > TUTMA_SN:
                    biten.append(self._kayit(self.acik.pop(kod), o["son"], bitti=True))
            self.son_an = an
            self.son_t = t
        elif self.son_an is None:
            self.son_an = an
        self.durumu_yaz(t)
        acik = list(self.acik.values())
        return {**self.son, "gecisler": gecisler, "son_gecisler": self.son_gecisler, "baslayan": [self._kayit(o, t) for o in baslayan],
                "biten": biten, "suren": [self._kayit(o, t) for o in acik], "acik": acik, "sayim": self.sayac.durum_ozeti(),
                "kapilar": self.sayac.kapilar}

    def kapat(self) -> list[dict]:
        """Akış bitti: bekleyen geçişler sayılır, açık olaylar kapanır, sayım dosyası yazılır."""
        t = self.son_t or 0.0
        if self.sayac.kapat(list(self.izleyici.izler)):
            self._degisti = True
        self.izleyici.izler = []
        biten = [self._kayit(o, o["son"], bitti=True) for o in self.acik.values()]
        self.acik = {}
        self.durumu_yaz(t, zorla=True)
        return biten
