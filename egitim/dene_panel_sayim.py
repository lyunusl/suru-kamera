"""Panelin sayım tarafını sınar: kamera ayarındaki sayım alanlarının denetimi, "başlangıç sayısını ayarla / sıfırla" ucu,
motorun bıraktığı sayım dilimlerinin veritabanına alınması, Kontrol Odası / sayım geçmişi / rapor özetleri, Excel raporu ve
sayıların çıkışlara (webhook) iletilmesi.

  python egitim/dene_panel_sayim.py

Veri klasörü geçicidir; Studio, kamera ya da model gerekmez (motorun kuyruğa bıraktığı kayıtlar elle yazılır).
"""
import json
import os
import sys
import tempfile
import threading
import time
import urllib.request
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8")
kok = Path(__file__).resolve().parent.parent
os.environ["SURU_KAMERA_VERI"] = tempfile.mkdtemp(prefix="suru_panel_sayim_")
sys.path.insert(0, str(kok))

import baglanti  # noqa: E402
import depo  # noqa: E402
import kuyruk  # noqa: E402
import rapor  # noqa: E402
import uygulama  # noqa: E402
import yollar  # noqa: E402

sonuc: list[tuple[str, bool]] = []


def denetle(ad, kosul):
    sonuc.append((ad, bool(kosul)))
    print(("  geçti  " if kosul else "  KALDI  ") + ad, flush=True)


def hata(islev) -> str:
    try:
        islev()
        return ""
    except uygulama.AyarHatasi as e:
        return str(e)


AYAR = {"kod": "ahir1", "ad": "Ahır 1", "kamera": {"tur": "dosya", "yol": "videolar/x.mp4"}, "profil": "ahir",
        "kapilar": [{"ad": "Ana kapı", "cizgi": [[0.1, 0.5], [0.9, 0.5]], "ic": [0.5, 0.9]}],
        "sayim": {"baslangic": {"koyun": "20", "kanatli": 3, "kurt": 1}, "beklenen": {"koyun": 25}, "kapanis_saati": "20:00",
                  "cikis_saatleri": [{"bas": "06:00", "bit": "19:00"}]}}

print("Ayar denetimi")
kod, ayar, _ = uygulama._ayar_hazirla(AYAR)
denetle("sayım alanları düzeltilir: bilinmeyen sınıf atılır, sayılar tamsayı olur, bant ve kişi gizleme varsayılanı yazılır",
        ayar["sayim"]["baslangic"] == {"koyun": 20, "kanatli": 3} and ayar["bant"] == 0.03 and ayar["kisi_gizle"] is True)
denetle("kısa çizgi reddedilir", "çok kısa" in hata(lambda: uygulama._ayar_hazirla({**AYAR, "kapilar": [{"cizgi": [[0.5, 0.5], [0.505, 0.5]], "ic": [0, 0]}]})))
denetle("içeri tarafı işaretlenmemiş çizgi reddedilir", "içeri" in hata(lambda: uygulama._ayar_hazirla({**AYAR, "kapilar": [{"cizgi": [[0.1, 0.5], [0.9, 0.5]]}]})))
denetle("geçersiz saat reddedilir", "SS:DD" in hata(lambda: uygulama._ayar_hazirla({**AYAR, "sayim": {"kapanis_saati": "25:00"}})))
denetle("geçersiz çıkış aralığı reddedilir", "06:00-19:00" in hata(lambda: uygulama._ayar_hazirla({**AYAR, "sayim": {"cikis_saatleri": [{"bas": "6", "bit": ""}]}})))
yollar.AYAR.mkdir(parents=True, exist_ok=True)
uygulama.ayar_yolu(kod).write_text(json.dumps(ayar, ensure_ascii=False), encoding="utf-8")
k = rapor.kameralar()[0]
denetle("motor henüz çalışmadıysa karo ayardaki başlangıç sayısını gösterir",
        k["siniflar"] == ["sigir", "koyun", "at"] and k["sayim"]["iceride"] == {"sigir": 0, "koyun": 20, "at": 0} and k["kapi"] == 1)

print("Başlangıç sayısını ayarla / sıfırla (yerel sunucu)")
sunucu = uygulama.Sunucu(("127.0.0.1", 0), uygulama.Istek)
port = sunucu.server_address[1]
threading.Thread(target=sunucu.serve_forever, daemon=True).start()


def gonder(yol, govde):
    istek = urllib.request.Request(f"http://127.0.0.1:{port}{yol}", data=json.dumps(govde).encode("utf-8"), headers={"Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(istek, timeout=10) as r:
            return r.status, json.loads(r.read().decode("utf-8"))
    except urllib.error.HTTPError as e:
        with e:
            return e.code, json.loads(e.read().decode("utf-8"))


durum, y = gonder("/api/sayim/sifirla", {"kod": "ahir1", "baslangic": {"koyun": 30, "sigir": "4", "kopek": 2}})
a = json.loads(uygulama.ayar_yolu("ahir1").read_text(encoding="utf-8"))
denetle("başlangıç ve yeni sıfırlama damgası ayara yazılır (köpek sayılmaz)", durum == 200 and a["sayim"]["baslangic"] == {"koyun": 30, "sigir": 4}
        and a["sayim"]["sifirlama"] == y["sifirlama"] and a["sayim"]["beklenen"] == {"koyun": 25})
durum, y = gonder("/api/sayim/sifirla", {"kod": "yok1", "baslangic": {}})
denetle("olmayan kamera 404 döner", durum == 404)
(yollar.VERI / "sayim").mkdir(exist_ok=True)
(yollar.VERI / "sayim" / "ahir1.json").write_text(json.dumps({"ayar_sifirlama": "eski", "iceride": {"koyun": 99}}), encoding="utf-8")
denetle("eski sıfırlamaya ait canlı sayım dosyası gösterilmez", rapor.kameralar()[0]["sayim"]["iceride"]["koyun"] == 30)
(yollar.VERI / "sayim" / "ahir1.json").write_text(json.dumps({"ayar_sifirlama": a["sayim"]["sifirlama"], "baslangic": {"koyun": 30},
                                                               "giren": {"koyun": 5}, "cikan": {"koyun": 2}, "iceride": {"koyun": 33}}), encoding="utf-8")
denetle("güncel canlı sayım dosyası karoda görünür", rapor.kameralar()[0]["sayim"]["iceride"]["koyun"] == 33)

print("Sayım dilimleri ve çıkışlar")
gelen = []


class H(BaseHTTPRequestHandler):
    def do_POST(self):
        gelen.append(json.loads(self.rfile.read(int(self.headers["Content-Length"]))))
        self.send_response(204)
        self.end_headers()

    def log_message(self, *a):
        pass


s = HTTPServer(("127.0.0.1", 0), H)
threading.Thread(target=s.serve_forever, daemon=True).start()
depo.genel_yaz({"baglantilar": [{"ad": "w", "tur": "webhook", "adres": f"http://127.0.0.1:{s.server_address[1]}/s", "acik": True, "sayim": True},
                                {"ad": "w2", "tur": "webhook", "adres": f"http://127.0.0.1:{s.server_address[1]}/x", "acik": True, "sayim": False}]})
bugun = time.strftime("%Y-%m-%d", time.localtime(time.time() - 86400))  # dün: sınama günün her saatinde çalışsın
kuyruk.KLASOR.mkdir(parents=True, exist_ok=True)
for i, (saat, g, c, ic) in enumerate([("08:00:00", 5, 0, 35), ("08:00:30", 2, 1, 36), ("09:10:00", 0, 4, 32)]):
    (kuyruk.KLASOR / f"{time.time_ns() + i:020d}_ahir1_{i:05d}.json").write_text(json.dumps({
        "tur": "olcum", "kamera": "ahir1", "kamera_ad": "Ahır 1", "bas": f"{bugun}T{saat}", "sure_sn": 30, "analiz": 180,
        "giren": {"koyun": g, "sigir": 0, "at": 0}, "cikan": {"koyun": c, "sigir": 0, "at": 0}, "iceride": {"koyun": ic, "sigir": 4, "at": 0},
        "gorulen": {"koyun": 3}, "kapilar": [{"ad": "Ana kapı", "giren": g, "cikan": c}]}), encoding="utf-8")
kuyruk.al()
time.sleep(1.0)
denetle("üç sayım dilimi veritabanına alınır", depo.sor("SELECT COUNT(*) AS n FROM olcum")[0]["n"] == 3)
denetle("yalnızca 'sayılar da gitsin' işaretli webhook'a her dilim gider", len(gelen) == 3 and gelen[0]["sayim"]["iceride"]["koyun"] == 35)
an = rapor.analitik({"kamera": "ahir1", "gun": 2})
saat8 = next(x for x in an["saatlik"] if x["an"].endswith("T08"))
denetle("sayım geçmişi saat saat toplar (08:00: 7 giren, 1 çıkan, saat sonunda 36 içeride)",
        saat8["giren"]["koyun"] == 7 and saat8["cikan"]["koyun"] == 1 and saat8["iceride"]["koyun"] == 36 and len(an["saatlik"]) == 2)
denetle("günlük toplam ve gün sonundaki içeride", an["gunluk"][0]["giren"]["koyun"] == 7 and an["gunluk"][0]["cikan"]["koyun"] == 5
        and an["gunluk"][0]["iceride"]["koyun"] == 32 and an["sayilar"]["yogun_saat"] == "08:00")
oz = rapor.ozet({"gun": 2})
denetle("Kontrol Odası: dönemde giren / çıkan ve canlı içeride", oz["giren"]["koyun"] == 7 and oz["cikan"]["koyun"] == 5 and oz["iceride"]["koyun"] == 33)
r = rapor.rapor({"gun": 7})
denetle("rapor: kamera başına sayım", r["sayim"]["kameralar"][0]["giren"]["koyun"] == 7 and r["sayim"]["kameralar"][0]["iceride"]["koyun"] == 32)
from openpyxl import load_workbook  # noqa: E402

kitap = load_workbook(rapor.excel())
satirlar = list(kitap["Sayım (saatlik)"].iter_rows(values_only=True))
denetle("Excel: Sayım (kamera) ve Sayım (saatlik) sayfaları", "Sayım (kamera)" in kitap.sheetnames and ("Ahır 1", f"{bugun} 08:00", "Koyun/keçi", 7, 1, 36) in satirlar)

kalan = [ad for ad, ok in sonuc if not ok]
print(f"\n{len(sonuc) - len(kalan)}/{len(sonuc)} denetim geçti" + (f" · kalanlar: {kalan}" if kalan else ""))
sunucu.shutdown()
sys.exit(1 if kalan else 0)
