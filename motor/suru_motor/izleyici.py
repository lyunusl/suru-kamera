"""Hayvan izleyici: ByteTrack tarzı iki aşamalı eşleştirme, sabit hızlı öngörü. Yalnızca numpy kullanır.

Her analiz karesinde:
  1. Süren izlerin kutusu, son görüldükleri andan bu yana sabit hızla ilerletilir (öngörü; en çok 1 sn ileri).
  2. Yüksek güvenli tespitler (p >= yuksek) bütün izlerle (görülen ve kısa süredir kayıp olanlar) eşleştirilir.
  3. Eşleşmeyen görülen izler, düşük güvenli tespitlerle (dusuk <= p < yuksek) eşleştirilir: hayvan bir an kısmen
     örtülünce ya da bulanıklaşınca güveni düşer; iz kopmasın diye bu tespitler yalnızca süren izi sürdürmek için kullanılır.
  4. Aday izler (henüz bir kez görülmüş) kalan yüksek güvenli tespitlerle eşleştirilir; eşleşmeyen aday silinir.
  5. Kalan yüksek güvenli tespitlerden yeni aday izler açılır. İz iki kez görülünce "izleniyor" olur.
  6. `kayip_sn` saniyedir görülmeyen iz silinir.

Benzerlik, öngörülen kutuyla tespitin IoU'sudur; düşük kare hızında hızlı hayvanın kutuları hiç örtüşmeyebileceği için
merkezler yakınsa (izin kutusunun boyutuna göre) IoU yerine en çok YAKINLIK değerinde bir yakınlık puanı da kabul edilir.
Eşleştirme, scipy varsa Macar yöntemiyle, yoksa en benzer çiftten başlayarak açgözlü yapılır (AugeLab Studio'nun
Python'unda scipy bulunuyor; sınamalar ikisiyle de çalıştırılır).

Her izin sınıfı, eşleştiği tespitlerin güveniyle ağırlıklı çoğunluk oyudur (koyun/sığır karışması tek karede izin sınıfını
değiştirmez).
"""
from __future__ import annotations

from collections import deque

import numpy as np

try:
    from scipy.optimize import linear_sum_assignment as _macar
except Exception:  # scipy yoksa açgözlü eşleştirme
    _macar = None

AKIS_EN_COK_SN = 1.0  # tespit kaçınca iz en çok bu kadar süre yalnızca görüntü akışıyla (optik akış) taşınır
AKIS_IZGARA = 5       # akış için izin kutusuna yerleştirilen nokta ızgarası (5x5)
AKIS_EN_AZ_NOKTA = 6  # akışın güvenilir sayılması için ileri-geri tutarlı en az nokta
AKIS_GERI_HATA = 1.5  # piksel: ileri-geri akış hatası bundan büyükse nokta atılır
YAKINLIK = 0.5        # merkez yakınlığına verilen en yüksek benzerlik (IoU'su daha yüksek olan eşleşme her zaman öndedir)
ONGORU_EN_COK = 1.0   # saniye: kayıp iz en çok bu kadar ileri öngörülür
ALFA = 0.75           # ölçüme güven (konum)
BETA = 0.35           # hız düzeltmesi
BOYUT_BETA = 0.10     # kutu boyutunun değişim hızı daha yavaş düzeltilir


def iou_matris(a: np.ndarray, b: np.ndarray) -> np.ndarray:
    """a: (n, 4), b: (m, 4) [x1, y1, x2, y2] → (n, m)."""
    if not len(a) or not len(b):
        return np.zeros((len(a), len(b)), np.float32)
    x1 = np.maximum(a[:, None, 0], b[None, :, 0])
    y1 = np.maximum(a[:, None, 1], b[None, :, 1])
    x2 = np.minimum(a[:, None, 2], b[None, :, 2])
    y2 = np.minimum(a[:, None, 3], b[None, :, 3])
    k = np.clip(x2 - x1, 0, None) * np.clip(y2 - y1, 0, None)
    aa = (a[:, 2] - a[:, 0]) * (a[:, 3] - a[:, 1])
    bb = (b[:, 2] - b[:, 0]) * (b[:, 3] - b[:, 1])
    return k / np.maximum(aa[:, None] + bb[None, :] - k, 1e-9)


def benzerlik(izler: np.ndarray, tespitler: np.ndarray) -> np.ndarray:
    """IoU ya da (daha yüksekse) merkez yakınlığı: yakınlık = YAKINLIK × (1 − uzaklık / izin büyük kenarı)."""
    s = iou_matris(izler, tespitler)
    if not s.size:
        return s
    mi = (izler[:, :2] + izler[:, 2:]) / 2
    mt = (tespitler[:, :2] + tespitler[:, 2:]) / 2
    d = np.hypot(mi[:, None, 0] - mt[None, :, 0], mi[:, None, 1] - mt[None, :, 1])
    r = np.maximum(izler[:, 2] - izler[:, 0], izler[:, 3] - izler[:, 1])[:, None]
    yakin = YAKINLIK * np.clip(1.0 - d / np.maximum(r, 1.0), 0.0, 1.0)
    return np.maximum(s, yakin)


def eslestir(s: np.ndarray, esik: float) -> tuple[list[tuple[int, int]], list[int], list[int]]:
    """Benzerlik matrisinden eşleşmeler: (çiftler, eşleşmeyen satırlar, eşleşmeyen sütunlar). Benzerliği eşikten düşük çift
    eşleşmez."""
    n, m = s.shape
    if not n or not m:
        return [], list(range(n)), list(range(m))
    ciftler = []
    if _macar is not None:
        maliyet = np.where(s >= esik, 1.0 - s, 1e3)
        for i, j in zip(*_macar(maliyet)):
            if s[i, j] >= esik:
                ciftler.append((int(i), int(j)))
    else:
        sira = np.dstack(np.unravel_index(np.argsort(-s, axis=None), s.shape))[0]
        bos_i, bos_j = set(range(n)), set(range(m))
        for i, j in sira:
            if s[i, j] < esik:
                break
            if i in bos_i and j in bos_j:
                ciftler.append((int(i), int(j)))
                bos_i.discard(i)
                bos_j.discard(j)
    ei, ej = {i for i, _ in ciftler}, {j for _, j in ciftler}
    return ciftler, [i for i in range(n) if i not in ei], [j for j in range(m) if j not in ej]


class Iz:
    """Bir hayvanın izi."""

    def __init__(self, kimlik: int, kutu, sinif: str, p: float, t: float):
        self.kimlik = kimlik
        self.kutu = np.array(kutu, np.float64)
        self.hiz = np.zeros(4)
        self.ilk_t = self.son_t = self.son_tespit_t = t
        self.akis_kutu = None        # bu karede optik akışla taşınmış kutu (öngörü yerine kullanılır)
        self.vurus = 1
        self.durum = "aday"          # aday | izleniyor | kayip
        self.oylar: dict[str, float] = {sinif: p}
        self.guven = p
        self.guncellendi = True     # bu analiz karesinde bir tespitle eşleşti mi
        self.gecmis: deque = deque(maxlen=60)  # (t, kutu) son görülen konumlar

        self.gecmis.append((t, self.kutu.copy()))

    def tahmin(self, t: float) -> np.ndarray:
        if self.akis_kutu is not None:
            return self.akis_kutu.copy()
        dt = min(ONGORU_EN_COK, max(0.0, t - self.son_t))
        k = self.kutu + self.hiz * dt
        # kutu ters dönmesin
        if k[2] - k[0] < 1 or k[3] - k[1] < 1:
            return self.kutu.copy()
        return k

    def guncelle(self, kutu, sinif: str, p: float, t: float) -> None:
        kutu = np.asarray(kutu, np.float64)
        dt = t - self.son_t
        if dt > 1e-6:
            on = self.tahmin(t)
            fark = kutu - on
            self.kutu = on + ALFA * fark
            hf = fark / min(dt, ONGORU_EN_COK)
            # merkezin hızı ve boyutun değişim hızı ayrı düzeltilir (boyut daha yavaş)
            hm = (self.hiz[:2] + self.hiz[2:]) / 2 + BETA * (hf[:2] + hf[2:]) / 2
            hb = (self.hiz[2:] - self.hiz[:2]) + BOYUT_BETA * (hf[2:] - hf[:2])
            self.hiz = np.concatenate((hm - hb / 2, hm + hb / 2))
        else:
            self.kutu = kutu
        self.son_t = self.son_tespit_t = t
        self.vurus += 1
        self.oylar[sinif] = self.oylar.get(sinif, 0.0) + p
        self.guven = p
        self.guncellendi = True
        self.gecmis.append((t, kutu.copy()))

    def akisla_tasi(self, kutu: np.ndarray, t: float) -> None:
        """Tespit kaçtı ama görüntü akışı hayvanın nereye gittiğini gösteriyor: iz akışla taşınır (sınıf oyu eklenmez)."""
        dt = t - self.son_t
        if dt > 1e-6:
            self.hiz = (kutu - self.kutu) / min(dt, ONGORU_EN_COK)
        self.kutu = kutu.copy()
        self.son_t = t
        self.guncellendi = True
        self.gecmis.append((t, kutu.copy()))

    @property
    def olcum(self) -> np.ndarray:
        """Son eşleşen tespitin kutusu (sayım çizgisi süzülmüş kutuya değil gerçekten görülen konuma bakar)."""
        return self.gecmis[-1][1]

    def sinif(self) -> str:
        return max(self.oylar.items(), key=lambda kv: kv[1])[0]


class Izleyici:
    """Bir kameranın izleyicisi. `adim()` her analiz karesinde çağrılır."""

    def __init__(self, yuksek: float = 0.35, dusuk: float = 0.10, kayip_sn: float = 2.0, esik1: float = 0.2, esik2: float = 0.4,
                 esik_aday: float = 0.2, siniflar: tuple | None = None, akis: bool = True):
        self.akis = akis              # kare verilirse tespit kaçan izler optik akışla taşınır
        self.onceki_gri = None
        self.yuksek, self.dusuk, self.kayip_sn = yuksek, dusuk, kayip_sn
        self.esik1, self.esik2, self.esik_aday = esik1, esik2, esik_aday
        self.siniflar = set(siniflar) if siniflar else None   # izlenen sınıflar (verilmezse hepsi)
        self.izler: list[Iz] = []
        self.sonraki = 1
        self.kare = 0

    def _akis(self, gri: np.ndarray, izler: list) -> None:
        """Önceki analiz karesinden bu kareye Lucas-Kanade optik akışı: her izin kutusundaki nokta ızgarasının ileri-geri
        tutarlı noktalarının ortanca kayması izin `akis_kutu`'sunu verir (tespit kaçsa da hayvan izlenmeye devam eder)."""
        import cv2

        onceki = self.onceki_gri
        if onceki is None or onceki.shape != gri.shape or not izler:
            return
        H, W = gri.shape
        noktalar, sahip = [], []
        g = (np.arange(AKIS_IZGARA) + 0.5) / AKIS_IZGARA
        for n, iz in enumerate(izler):
            x1, y1, x2, y2 = iz.kutu
            w, h = x2 - x1, y2 - y1
            if w < 4 or h < 4:
                continue
            # kutunun ortadaki %60'ı: kenardaki komşu hayvan ve zemin noktaları karışmasın
            xs, ys = x1 + w * (0.2 + 0.6 * g), y1 + h * (0.2 + 0.6 * g)
            for yy in ys:
                for xx in xs:
                    noktalar.append((min(max(xx, 0), W - 1), min(max(yy, 0), H - 1)))
                    sahip.append(n)
        if not noktalar:
            return
        p0 = np.array(noktalar, np.float32).reshape(-1, 1, 2)
        lk = dict(winSize=(21, 21), maxLevel=3, criteria=(cv2.TERM_CRITERIA_EPS | cv2.TERM_CRITERIA_COUNT, 20, 0.03))
        p1, st1, _ = cv2.calcOpticalFlowPyrLK(onceki, gri, p0, None, **lk)
        p0g, st2, _ = cv2.calcOpticalFlowPyrLK(gri, onceki, p1, None, **lk)
        hata = np.linalg.norm((p0 - p0g).reshape(-1, 2), axis=1)
        iyi = (st1.reshape(-1) == 1) & (st2.reshape(-1) == 1) & (hata < AKIS_GERI_HATA)
        kayma = (p1 - p0).reshape(-1, 2)
        sahip = np.array(sahip)
        for n, iz in enumerate(izler):
            m = iyi & (sahip == n)
            if int(m.sum()) >= AKIS_EN_AZ_NOKTA:
                dx, dy = np.median(kayma[m], axis=0)
                iz.akis_kutu = iz.kutu + np.array([dx, dy, dx, dy], np.float64)

    def adim(self, t: float, tespitler: list[dict], kare: np.ndarray | None = None) -> dict:
        """tespitler: [{"s", "b", "p"}]. kare: analiz edilen görüntü (verilirse optik akışla izleme açılır).
        Dönüş: {"guncel": bu karede görülen ya da akışla taşınan izler, "kaybolan": bu karede görülmeyen ve az önce
        görülmüş izler, "biten": silinen izler}."""
        self.kare += 1
        gri = None
        if self.akis and kare is not None:
            import cv2

            gri = cv2.cvtColor(kare, cv2.COLOR_BGR2GRAY) if kare.ndim == 3 else kare
            self._akis(gri, [iz for iz in self.izler if iz.durum in ("izleniyor", "kayip")])
        tes = [d for d in tespitler if self.siniflar is None or d.get("s") in self.siniflar]
        yuksek = [d for d in tes if d["p"] >= self.yuksek]
        dusuk = [d for d in tes if self.dusuk <= d["p"] < self.yuksek]
        for iz in self.izler:
            iz.guncellendi = False
        surenler = [iz for iz in self.izler if iz.durum in ("izleniyor", "kayip")]
        adaylar = [iz for iz in self.izler if iz.durum == "aday"]

        def kutular(ds):
            return np.array([d["b"] for d in ds], np.float64).reshape(-1, 4)

        # 1. aşama: yüksek güvenli tespitler ↔ süren izler (görülen ve kayıp)
        ciftler, kalan_i, kalan_y = eslestir(benzerlik(np.array([iz.tahmin(t) for iz in surenler]).reshape(-1, 4), kutular(yuksek)), self.esik1)
        for i, j in ciftler:
            surenler[i].guncelle(yuksek[j]["b"], yuksek[j]["s"], yuksek[j]["p"], t)
            surenler[i].durum = "izleniyor"
        # 2. aşama: düşük güvenli tespitler ↔ eşleşmemiş, az önce görülen izler
        ikinci = [surenler[i] for i in kalan_i if surenler[i].durum == "izleniyor"]
        ciftler2, _, _ = eslestir(benzerlik(np.array([iz.tahmin(t) for iz in ikinci]).reshape(-1, 4), kutular(dusuk)), self.esik2)
        for i, j in ciftler2:
            ikinci[i].guncelle(dusuk[j]["b"], dusuk[j]["s"], dusuk[j]["p"], t)
        # 2b. tespit kaçan ama görüntü akışı güvenilir olan izler akışla taşınır (en çok AKIS_EN_COK_SN boyunca)
        for iz in surenler:
            if not iz.guncellendi and iz.akis_kutu is not None and t - iz.son_tespit_t <= AKIS_EN_COK_SN:
                iz.akisla_tasi(iz.akis_kutu, t)
                iz.durum = "izleniyor"
        # 3. aşama: aday izler ↔ kalan yüksek güvenli tespitler
        kalan = [yuksek[j] for j in kalan_y]
        ciftler3, _, kalan_y3 = eslestir(benzerlik(np.array([iz.tahmin(t) for iz in adaylar]).reshape(-1, 4), kutular(kalan)), self.esik_aday)
        for i, j in ciftler3:
            adaylar[i].guncelle(kalan[j]["b"], kalan[j]["s"], kalan[j]["p"], t)
            adaylar[i].durum = "izleniyor"
        biten, kaybolan = [], []
        for iz in list(self.izler):
            if iz.guncellendi:
                continue
            if iz.durum == "aday":          # bir kez görülüp kaybolan aday: gürültü sayılır
                self.izler.remove(iz)
                biten.append(iz)
            elif t - iz.son_t > self.kayip_sn:
                self.izler.remove(iz)
                biten.append(iz)
            else:
                if iz.durum == "izleniyor":
                    kaybolan.append(iz)
                iz.durum = "kayip"
        # 4. yeni izler
        for j in kalan_y3:
            d = kalan[j]
            iz = Iz(self.sonraki, d["b"], d["s"], d["p"], t)
            self.sonraki += 1
            if self.kare == 1:   # akışın ilk karesindeki hayvanlar beklemeden izlenir
                iz.durum = "izleniyor"
            self.izler.append(iz)
        for iz in self.izler:
            iz.akis_kutu = None
        if gri is not None:
            self.onceki_gri = gri
        return {"guncel": [iz for iz in self.izler if iz.guncellendi], "kaybolan": kaybolan, "biten": biten}

    def gorunen(self) -> list[Iz]:
        """Şu an izlenen ve son karede görülen izler."""
        return [iz for iz in self.izler if iz.durum == "izleniyor" and iz.guncellendi]
