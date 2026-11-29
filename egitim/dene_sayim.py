"""İzleyiciyi, sayım çizgisini ve uyarıları (motor/suru_motor) yapay tespit dizileriyle sınar; model ve Studio gerekmez.

  python egitim/dene_sayim.py              (scipy varsa Macar eşleştirmesiyle, yoksa açgözlü)
  python egitim/dene_sayim.py --acgozlu    (eşleştirme her durumda açgözlü)

Her durumda hayvanlar kareye göre belirli yollarda yürür; tespitler bu yollardan, küçük bir gürültüyle üretilir (saniyede
altı analiz, Ahır profilindeki gibi). Kapı çizgisi karenin ortasından yataydır; alt yanı "içeri"dir. Sonuç sayıları
motor/suru_motor/sinama.py dosyasına yazılır; panel bunları özelliklerin yanında gösterir.

Bu sınama izleme ve sayım mantığını ölçer, modeli değil: tespitler elle üretilmiştir. Gerçek hayvanlı videoda doğrulanmadan
hiçbir özellik "hazir" sayılmaz.
"""
import datetime as dt
import random
import sys
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8")
kok = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(kok / "motor"))

from suru_motor import izleyici, katalog, kural  # noqa: E402

katalog.eksik_modeller = lambda klasor=None: {}  # kurallar model dosyası olmadan da sınanır
if "--acgozlu" in sys.argv:
    izleyici._macar = None
ESLESTIRME = "Macar (scipy)" if izleyici._macar is not None else "açgözlü"

W, H = 1280, 720
CIZGI_Y = 360                 # kapı çizgisi (piksel); bant = 0,03 × 1280 ≈ 38 px
BAS = dt.datetime(2026, 1, 5, 9, 0, 0)
KAPI = {"ad": "Ana kapı", "cizgi": [[0.2, 0.5], [0.8, 0.5]], "ic": [0.5, 0.85]}
AHIR = {"profil": "ahir", "kapilar": [KAPI]}
sonuc: list[tuple[str, bool]] = []
gruplar: dict[str, list[bool]] = {}
notlar: list[str] = []


def denetle(ad, kosul, grup="sayim"):
    sonuc.append((ad, bool(kosul)))
    gruplar.setdefault(grup, []).append(bool(kosul))
    print(("  geçti  " if kosul else "  KALDI  ") + ad, flush=True)


class Hayvan:
    """Ara noktaları [(t, x, y_alt)] olan bir hayvan: kutunun alt ortası noktalar arasında doğrusal ilerler."""

    def __init__(self, s, yol, w=130, h=95, p=0.8, sinif_fn=None, p_fn=None):
        self.s, self.yol, self.w, self.h, self.p = s, yol, w, h, p
        self.sinif_fn, self.p_fn = sinif_fn, p_fn

    def konum(self, t):
        if t < self.yol[0][0] - 1e-9 or t > self.yol[-1][0] + 1e-9:
            return None
        for (t0, x0, y0), (t1, x1, y1) in zip(self.yol, self.yol[1:]):
            if t0 - 1e-9 <= t <= t1 + 1e-9:
                u = 0.0 if t1 == t0 else (t - t0) / (t1 - t0)
                return x0 + u * (x1 - x0), y0 + u * (y1 - y0)
        return self.yol[-1][1:]

    def tespit(self, t, rng, gurultu=3.0):
        k = self.konum(t)
        if k is None:
            return None
        x, y = k[0] + rng.gauss(0, gurultu), k[1] + rng.gauss(0, gurultu)
        w, h = self.w + rng.gauss(0, gurultu), self.h + rng.gauss(0, gurultu)
        s = self.sinif_fn(t, rng) if self.sinif_fn else self.s
        p = self.p_fn(t) if self.p_fn else self.p
        return {"s": s, "b": [x - w / 2, y - h, x + w / 2, y], "p": p}


def yuru(s, t0, x, y0, y1, hiz=150.0, **kw):
    """t0'da (x, y0)'dan başlayıp `hiz` px/sn ile (x, y1)'e yürüyen hayvan."""
    return Hayvan(s, [(t0, x, y0), (t0 + abs(y1 - y0) / hiz, x, y1)], **kw)


def kos(ayar, hayvanlar, sure, hiz=6.0, bas=BAS, motor=None, kapat=True, tohum=1, ek=None):
    """Dönüş: (motor, başlayan olaylar, biten olaylar, geçişler)."""
    rng = random.Random(tohum)
    motor = motor or kural.Motor(ayar, W, H, bas)
    baslayan, biten, gecisler = [], [], []
    n, adim = 0, 1.0 / hiz
    while n * adim <= sure + 1e-9:
        t = round(n * adim, 4)
        n += 1
        tes = [d for d in (h.tespit(t, rng) for h in hayvanlar) if d is not None] + (ek(t) if ek else [])
        r = motor.adim(t, tes, True)
        baslayan += [{**o, "an": t} for o in r["baslayan"]]
        biten += r["biten"]
        gecisler += r["gecisler"]
    if kapat:
        biten += motor.kapat()
    return motor, baslayan, biten, gecisler


def sayim(motor):
    d = motor.sayac.durum_ozeti()
    return ({s: n for s, n in d["giren"].items() if n}, {s: n for s, n in d["cikan"].items() if n}, d["iceride"])


print(f"Eşleştirme: {ESLESTIRME}")

print("Tek sıra giriş ve çıkış")
m, *_ = kos(AHIR, [yuru("koyun", 1.5 * i, 640 + 40 * (i % 3), 180, 620) for i in range(5)], 14)
g, c, ic = sayim(m)
denetle("tek sıra 5 koyun içeri: giren 5, çıkan 0, içeride 5", g == {"koyun": 5} and c == {} and ic["koyun"] == 5)
m, *_ = kos({**AHIR, "sayim": {"baslangic": {"sigir": 10}}}, [yuru("sigir", 2.0 * i, 600, 640, 150, w=200, h=150) for i in range(3)], 12)
g, c, ic = sayim(m)
denetle("3 sığır dışarı (başlangıç 10): çıkan 3, içeride 7", g == {} and c == {"sigir": 3} and ic["sigir"] == 7)
m, *_ = kos(AHIR, [yuru("koyun", 0.8 * i, 640, 150, 650, hiz=400) for i in range(4)], 6)
g, c, _ = sayim(m)
denetle("hızlı koşan 4 koyun (400 px/sn, analizde 67 px adım): giren 4", g == {"koyun": 4} and c == {})

print("Geri dönme ve titreme")
m, *_ = kos(AHIR, [Hayvan("koyun", [(0, 640, 200), (2.0, 640, 470), (3.0, 640, 470), (5.0, 640, 200)])], 6)
g, c, ic = sayim(m)
denetle("çizgiyi geçip geri dönen koyun: giren 1, çıkan 1, içeride 0", g == {"koyun": 1} and c == {"koyun": 1} and ic["koyun"] == 0)
m, *_ = kos(AHIR, [Hayvan("koyun", [(0, 640, 200), (1.5, 640, 385), (3.0, 640, 385), (4.5, 640, 200)])], 5)
g, c, _ = sayim(m)
denetle("çizgiye gelip bantın içinde dönen koyun: hiç sayılmaz", g == {} and c == {})
titrek = Hayvan("koyun", [(0, 640, 200), (1.0, 640, 360)] + [(1.0 + 0.25 * i, 640, 360 + (25 if i % 2 else -25)) for i in range(1, 41)])
m, *_ = kos(AHIR, [titrek], 11.5)
g, c, _ = sayim(m)
denetle("çizginin üstünde 10 sn ±25 px titreyen koyun: hiç sayılmaz", g == {} and c == {})
titrek2 = Hayvan("koyun", [(0, 640, 200), (1.5, 640, 420)] + [(1.5 + 0.25 * i, 640, 420 + (18 if i % 2 else -18)) for i in range(1, 33)])
m, *_ = kos(AHIR, [titrek2], 10)
g, c, _ = sayim(m)
denetle("geçtikten sonra bant kıyısında titreyen koyun: yalnızca 1 kez sayılır", g == {"koyun": 1} and c == {})

print("Kaybolma ve düşük güven")
m, *_ = kos(AHIR, [Hayvan("koyun", [(0, 640, 200), (1.4, 640, 420)])], 5)
g, c, _ = sayim(m)
denetle("geçip yeni yanda bir kez görülüp kaybolan koyun: sayılır", g == {"koyun": 1})
m, *_ = kos(AHIR, [Hayvan("koyun", [(0, 640, 200), (1.2, 640, 380)])], 5)
g, c, _ = sayim(m)
denetle("bantın içinde kaybolan koyun: sayılmaz (çizgi, hayvanın iki yanda da göründüğü yere çizilmeli)", g == {})
m, *_ = kos(AHIR, [yuru("koyun", 0, 640, 180, 620, p_fn=lambda t: 0.2 if 1.0 <= t <= 2.2 else 0.8)], 5)
g, c, _ = sayim(m)
denetle("çizgiyi geçerken güveni 0,20'ye düşen koyun (ByteTrack 2. aşama): 1 kez sayılır, iz kopmaz",
        g == {"koyun": 1} and m.izleyici.sonraki == 2)
m, *_ = kos(AHIR, [Hayvan("koyun", [(0, 640, 200), (1.0, 640, 300), (1.8, 640, 300 + 0.8 * 150)]),
                   Hayvan("koyun", [(2.4, 640, 300 + 1.4 * 150), (3.5, 640, 620)])], 5)
g, c, _ = sayim(m)
denetle("çizgiyi geçerken 0,5 sn hiç görülmeyen koyun: 1 kez sayılır", g == {"koyun": 1})

print("Örtüşme")
m, *_ = kos(AHIR, [yuru("koyun", 0, 640, 150, 620), yuru("koyun", 0, 640, 620, 150)], 5)
g, c, ic = sayim(m)
ortusme_karsi = (g, c)
denetle("aynı yerden karşılıklı geçen iki koyun (kutular üst üste biner): giren 1, çıkan 1", g == {"koyun": 1} and c == {"koyun": 1})
m, *_ = kos(AHIR, [yuru("koyun", 0, 600, 150, 620), yuru("koyun", 0.3, 680, 150, 620)], 5)
g, c, _ = sayim(m)
ortusme_yan = g
denetle("yan yana, kutuları büyük ölçüde örtüşen iki koyun aynı yöne: giren 2", g == {"koyun": 2} and c == {})
m, *_ = kos(AHIR, [yuru("koyun", 0, 500, 150, 620, hiz=180), Hayvan("koyun", [(0, 800, 150), (1.3, 640, 360), (2.6, 480, 620)])], 4)
g, c, _ = sayim(m)
ortusme_capraz = g
denetle("çizginin üstünde çaprazlaşan iki koyun: giren 2 (iz karışsa da yön aynı)", g == {"koyun": 2} and c == {})
notlar.append(f"örtüşme ({ESLESTIRME}): karşılıklı geçen iki koyun → giren {ortusme_karsi[0]}, çıkan {ortusme_karsi[1]}; "
              f"yan yana iki koyun → giren {ortusme_yan}; çaprazlaşan iki koyun → giren {ortusme_capraz}")

print("Karışık sınıflar")
m, *_ = kos(AHIR, [yuru("sigir", 0, 500, 150, 620, w=200, h=150), yuru("koyun", 1.0, 700, 150, 620), yuru("at", 2.0, 900, 150, 620, w=180, h=170),
                   yuru("kopek", 3.0, 600, 150, 620, w=90, h=70), yuru("kanatli", 3.5, 800, 150, 620, w=40, h=40)], 8)
g, c, ic = sayim(m)
denetle("sığır, koyun, at girer; köpek ve (Ahır'da) kanatlı sayılmaz", g == {"sigir": 1, "koyun": 1, "at": 1} and "kopek" not in ic and "kanatli" not in ic)
m, *_ = kos(AHIR, [yuru("koyun", 0, 640, 150, 620, sinif_fn=lambda t, r: "sigir" if r.random() < 0.3 else "koyun")], 5)
g, c, _ = sayim(m)
denetle("karelerin %30'unda sığır sanılan koyun: koyun olarak sayılır (çoğunluk oyu)", g == {"koyun": 1})
m, *_ = kos(AHIR, [Hayvan("koyun", [(0, 640, 250), (1.5, 640, 470), (6.0, 640, 620)], sinif_fn=lambda t, r: "sigir" if t < 1.6 else "koyun")], 7)
g, c, _ = sayim(m)
denetle("geçerken sığır, sonra hep koyun görülen hayvan: iz bitince koyuna taşınır", g == {"koyun": 1} and m.sayac.duzeltme == 1)
m, *_ = kos(AHIR, [Hayvan("kopek", [(0, 640, 250), (1.5, 640, 470), (6.0, 640, 620)], sinif_fn=lambda t, r: "koyun" if t < 1.6 else "kopek")], 7)
g, c, _ = sayim(m)
denetle("geçerken koyun sanılan köpek: iz bitince sayım geri alınır", g == {} and c == {})
m, *_ = kos({"profil": "kumes", "kapilar": [KAPI]}, [yuru("kanatli", 0.4 * i, 520 + 60 * (i % 5), 200, 560, w=50, h=45, p=0.5) for i in range(10)], 8, hiz=8)
g, c, _ = sayim(m)
denetle("Kümes profili: 10 tavuk rampadan içeri (çapa kutunun ortası): giren 10", g == {"kanatli": 10} and m.profil["capa"] == "merkez")

print("Başlangıç, sürdürme ve sıfırlama")
ayar = {**AHIR, "sayim": {"baslangic": {"koyun": 20}, "sifirlama": "2026-01-05T08:00:00"}}
m, *_ = kos(ayar, [yuru("koyun", 1.5 * i, 640, 180, 620) for i in range(3)] + [yuru("koyun", 6, 640, 620, 150)], 11)
g, c, ic = sayim(m)
denetle("başlangıç 20, 3 giren, 1 çıkan: içeride 22", ic["koyun"] == 22 and g == {"koyun": 3} and c == {"koyun": 1})
kayit = m.sayim_durumu()
m2 = kural.Motor(ayar, W, H, BAS, onceki=kayit)
denetle("aynı sıfırlama damgasıyla yeniden başlayan motor sayımı sürdürür", m2.sayac.iceride()["koyun"] == 22 and m2.sayac.giren["koyun"] == 3)
m3 = kural.Motor({**AHIR, "sayim": {"baslangic": {"koyun": 30}, "sifirlama": "2026-01-05T10:00:00"}}, W, H, BAS, onceki=kayit)
denetle("yeni sıfırlama damgası: yeni başlangıçla baştan (içeride 30, giren 0)", m3.sayac.iceride()["koyun"] == 30 and m3.sayac.giren["koyun"] == 0)
ayar = {**AHIR, "sayim": {"baslangic": {"koyun": 10}, "sifirlama_saati": "06:00"}}
m, *_ = kos(ayar, [yuru("koyun", 0, 640, 180, 620), yuru("koyun", 4, 640, 180, 620), yuru("koyun", 25, 640, 180, 620)], 30,
           bas=dt.datetime(2026, 1, 5, 5, 59, 50))
d = m.sayac.durum_ozeti()
denetle("günlük sıfırlama 06:00: giren ve çıkan sıfırlanır, içerideki sayı korunur (başlangıç 12, giren 1, içeride 13)",
        d["baslangic"]["koyun"] == 12 and d["giren"]["koyun"] == 1 and d["iceride"]["koyun"] == 13 and m.gun_sifirlama == "2026-01-05")

print("Ölçüm")
m, *_ = kos(AHIR, [yuru("koyun", 1.0 * i, 640, 180, 620) for i in range(3)], 8, kapat=False)
o = m.olcum()
denetle("ölçüm: dilimdeki giren, içeride ve görülen sayıları", o["giren"]["koyun"] == 3 and o["iceride"]["koyun"] == 3 and o["gorulen"].get("koyun", 0) >= 2
        and o["kapilar"][0]["giren"] == 3)
o2 = m.olcum()
denetle("ölçüm okununca dilim sıfırlanır", o2 is None)

print("Uyarılar")
EKSIK = {**AHIR, "sayim": {"baslangic": {"koyun": 0}, "beklenen": {"koyun": 5}, "kapanis_saati": "20:00"}}
_, b, bit, _ = kos(EKSIK, [yuru("koyun", 1.0 * i, 640, 180, 620) for i in range(3)], 20, bas=dt.datetime(2026, 1, 5, 19, 59, 50))
o = [x for x in b if x["kural"] == "eksik_hayvan"]
denetle("eksik hayvan: kapanışta içeride 3, beklenen 5 → bir uyarı, 2 eksik", len(o) == 1 and o[0]["ek"]["eksik"] == {"koyun": 2}
        and "2 eksik" in o[0]["aciklama"] and 9.9 <= o[0]["an"] <= 10.4, "eksik_hayvan")
denetle("eksik hayvan uyarısı birkaç saniye sonra kapanır", any(x["kural"] == "eksik_hayvan" and x["bitti"] for x in bit), "eksik_hayvan")
_, b, _, _ = kos(EKSIK, [yuru("koyun", 1.0 * i, 640, 180, 620) for i in range(5)], 20, bas=dt.datetime(2026, 1, 5, 19, 59, 50))
denetle("eksik hayvan: beklenen 5 hayvan içeride → uyarı yok", not [x for x in b if x["kural"] == "eksik_hayvan"], "eksik_hayvan")
_, b, _, _ = kos(EKSIK, [], 20, bas=dt.datetime(2026, 1, 5, 20, 0, 30))
denetle("eksik hayvan: motor kapanış saatinden sonra başlarsa uyarı yok (yalnızca saat geçilirken bakılır)", not b, "eksik_hayvan")
CIKIS = {**AHIR, "sayim": {"baslangic": {"koyun": 10}, "cikis_saatleri": [{"bas": "06:00", "bit": "20:00"}]}}
_, b, _, _ = kos(CIKIS, [yuru("koyun", 1.0 * i, 640, 620, 150) for i in range(2)], 8, bas=dt.datetime(2026, 1, 5, 21, 0, 0))
o = [x for x in b if x["kural"] == "izin_disi_cikis"]
denetle("izin dışı saatte (21:00) 2 koyun çıkıyor → tek uyarı, 2 koyun", len(o) == 1, "izin_disi_cikis")
_, b, bit, _ = kos(CIKIS, [yuru("koyun", 1.0 * i, 640, 620, 150) for i in range(2)], 12, bas=dt.datetime(2026, 1, 5, 21, 0, 0))
son = [x for x in bit if x["kural"] == "izin_disi_cikis"]
denetle("izin dışı çıkış uyarısının kapanış kaydında çıkan sayısı 2", son and son[-1]["ek"]["cikan"] == {"koyun": 2}, "izin_disi_cikis")
_, b, _, _ = kos(CIKIS, [yuru("koyun", 1.0 * i, 640, 620, 150) for i in range(2)], 8, bas=dt.datetime(2026, 1, 5, 12, 0, 0))
denetle("izinli saatte (12:00) çıkış → uyarı yok", not [x for x in b if x["kural"] == "izin_disi_cikis"], "izin_disi_cikis")
_, b, _, _ = kos(CIKIS, [yuru("koyun", 1.0 * i, 640, 180, 620) for i in range(2)], 8, bas=dt.datetime(2026, 1, 5, 23, 0, 0))
denetle("izin dışı saatte içeri giriş → uyarı yok", not [x for x in b if x["kural"] == "izin_disi_cikis"], "izin_disi_cikis")
_, b, _, _ = kos({**CIKIS, "sayim": {"cikis_saatleri": [{"bas": "22:00", "bit": "06:00"}]}}, [yuru("koyun", 0, 640, 620, 150)], 5,
                 bas=dt.datetime(2026, 1, 5, 2, 0, 0))
denetle("gece yarısını aşan izinli aralık (22:00-06:00), 02:00'de çıkış → uyarı yok", not b, "izin_disi_cikis")
YIG = {**AHIR, "yigilma": {"sayi": 5, "sn": 20}}
bekleyen = [Hayvan("koyun", [(0, 380 + 110 * i, 300), (40, 380 + 110 * i + 5, 300)]) for i in range(6)]
_, b, _, _ = kos(YIG, bekleyen, 30)
o = [x for x in b if x["kural"] == "kapida_yigilma"]
denetle("kapı yakınında 6 koyun 30 sn bekliyor (N=5, T=20) → yığılma uyarısı ~20. saniyede", len(o) == 1 and 19.5 <= o[0]["an"] <= 21.0, "kapida_yigilma")
_, b, _, _ = kos(YIG, bekleyen[:4], 30)
denetle("4 koyun bekliyor → uyarı yok", not b, "kapida_yigilma")
_, b, _, _ = kos(YIG, [Hayvan("koyun", [(0, 380 + 110 * i, 300), (12, 380 + 110 * i, 300)]) for i in range(6)], 30)
denetle("6 koyun 12 sn bekleyip gidiyor → uyarı yok", not b, "kapida_yigilma")
_, b, _, _ = kos(YIG, [Hayvan("koyun", [(0, 380 + 110 * i, 120), (30, 380 + 110 * i, 120)]) for i in range(6)], 30)
denetle("kapıdan uzakta bekleyen 6 koyun → uyarı yok", not b, "kapida_yigilma")

print("Kişiler")
m, *_ = kos(AHIR, [yuru("koyun", 0, 640, 180, 620)], 4, ek=lambda t: [{"s": "insan", "b": [100, 100, 200, 400], "p": 0.9}], kapat=False)
denetle("kişi tespiti izlenmez ve sayılmaz, yalnızca bulanıklaştırma için verilir",
        m.son["kisiler"] == [[100, 100, 200, 400]] and all(iz["s"] != "insan" for iz in m.son["izler"]) and sayim(m)[0] == {"koyun": 1})

# ---------------------------------------------------------------- sonuç dosyası
ozet = {g: {"gecen": sum(v), "toplam": len(v)} for g, v in gruplar.items()}
satirlar = [f'    "{k}": {{"gecen": {v["gecen"]}, "toplam": {v["toplam"]}}},' for k, v in ozet.items()]
(kok / "motor" / "suru_motor" / "sinama.py").write_text(
    '"""Sınama sonuçları. Bu dosyayı egitim/dene_sayim.py yazar; elle değiştirmeyin.\n\n'
    "SINAMA: yapay tespit dizileriyle (model çalışmadan) geçen / toplam denetim sayısı.\n"
    "OZELLIKLER: özelliklerin dürüst durumu. Hayvanlı gerçek videoda doğrulanmadan hiçbiri \"hazir\" değildir.\n"
    f'Son koşu: eşleştirme {ESLESTIRME}.\n"""\n'
    "SINAMA = {\n" + "\n".join(satirlar) + "\n}\n\n"
    "OZELLIKLER = {\n"
    '    "izleme": {"durum": "deneysel", "not": "İzleyici yapay dizilerle sınandı; hayvanlı gerçek videoda iz kopması ve karışması ölçülmedi."},\n'
    '    "sayim": {"durum": "deneysel", "not": "Çizgi geçişi yapay dizilerle sınandı; gerçek kapıda doğruluk ölçülmedi."},\n'
    '    "ahir": {"durum": "deneysel", "not": "COCO sınıfları: koyun ile keçi ayrılmaz, sığır/koyun karışabilir."},\n'
    '    "kumes": {"durum": "sinirli", "not": "COCO \\"bird\\" sınıfı yoğun, üst üste ve tepeden görülen tavuklarda zayıftır."},\n'
    '    "kisi_gizleme": {"durum": "deneysel", "not": "Kişi kutuları bulanıklaştırılır; kaçan kişi bulanıklaşmaz."},\n'
    "}\n", encoding="utf-8", newline="\n")

print("\nNotlar:\n  " + "\n  ".join(notlar))
kalan = [ad for ad, ok in sonuc if not ok]
print(f"\n{len(sonuc) - len(kalan)}/{len(sonuc)} denetim geçti ({ESLESTIRME})" + (f" · kalanlar: {kalan}" if kalan else ""))
sys.exit(1 if kalan else 0)
