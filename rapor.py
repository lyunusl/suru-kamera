"""Veritabanından ekranlar için özetler: Kontrol Odası, Uyarılar, Sayım geçmişi, Raporlar, Excel."""
from __future__ import annotations

import datetime as dt
import json
from collections import defaultdict
from pathlib import Path

import depo
import kurallar
import yollar


def aralik(q: dict) -> tuple[str, str]:
    """İstekten zaman aralığı: bas/bit (YYYY-AA-GG) ya da son `gun` gün."""
    simdi = dt.datetime.now()
    if q.get("bas") and q.get("bit"):
        return q["bas"][:10] + "T00:00:00", q["bit"][:10] + "T23:59:59"
    try:
        gun = max(1, min(730, int(q.get("gun", 7))))
    except (TypeError, ValueError):
        gun = 7
    bas = (simdi - dt.timedelta(days=gun - 1)).replace(hour=0, minute=0, second=0, microsecond=0)
    return bas.isoformat(), simdi.replace(microsecond=0).isoformat()


def _olaylar(bas: str, bit: str, kamera: str | None = None, yanlislar: bool = False) -> list[dict]:
    sql, p = "SELECT * FROM olay WHERE zaman >= ? AND zaman <= ?", [bas, bit]
    if kamera:
        sql += " AND kamera = ?"
        p.append(kamera)
    if not yanlislar:
        sql += " AND durum != 'yanlis'"
    out = depo.sor(sql + " ORDER BY zaman DESC, id DESC", *p)
    vs = depo.genel()["vardiyalar"]
    for o in out:
        o["vardiya"] = depo.vardiya(o["zaman"], vs)
    return out


def _olcumler(bas: str, bit: str, kamera: str | None = None, tam: bool = False) -> list[dict]:
    alanlar = "*" if tam else "id, kamera, kamera_ad, bas, sure_sn, analiz, giren, cikan, iceride, son_kare"
    sql, p = f"SELECT {alanlar} FROM olcum WHERE bas >= ? AND bas <= ?", [bas, bit]
    if kamera:
        sql += " AND kamera = ?"
        p.append(kamera)
    out = depo.sor(sql + " ORDER BY bas", *p)
    for m in out:
        for alan in ("giren", "cikan", "iceride", "gorulen", "kapilar"):
            if isinstance(m.get(alan), str):
                try:
                    m[alan] = json.loads(m[alan])
                except ValueError:
                    m[alan] = {}
    return out


def canli_sayim(kod: str) -> dict | None:
    """Motorun yazdığı canlı sayım dosyası (veri/sayim/<kod>.json): sınıf başına başlangıç, giren, çıkan, içeride."""
    try:
        return json.loads((yollar.VERI / "sayim" / f"{kod}.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None


def son_kritik() -> int:
    """En son kritik olayın numarası (panel yeni kritik olayda siren çalar)."""
    return depo.sor("SELECT COALESCE(MAX(id), 0) AS n FROM olay WHERE duzey = 'kritik'")[0]["n"]


def son_kritikler(sinir: int = 10) -> list[dict]:
    """Son kritik olaylar (yeniden eskiye): birden çok kamera aynı anda izlenirken iki yoklama arasında farklı kameralardan
    birden çok kritik olay gelebilir; panel hepsini bildirir, yalnızca en sonuncusunu değil."""
    return depo.sor("SELECT id, zaman, kamera, kamera_ad, kural, kural_ad FROM olay WHERE duzey = 'kritik' ORDER BY id DESC LIMIT ?",
                    max(1, int(sinir)))


def kameralar() -> list[dict]:
    """Ayar dosyası olan kameralar, son durumları ve canlı sayıları."""
    out = []
    son = {r["kamera"]: r["bas"] for r in depo.sor("SELECT kamera, MAX(bas) AS bas FROM olcum GROUP BY kamera")}
    acik = {r["kamera"]: r for r in depo.sor(
        "SELECT kamera, COUNT(*) AS n, SUM(ciddi) AS ciddi, MAX(puan) AS puan, SUM(suruyor) AS suruyor FROM olay WHERE durum = 'acik' GROUP BY kamera")}
    for yol in sorted(yollar.AYAR.glob("*.json")):
        if yol.stem.startswith("_"):
            continue
        try:
            a = json.loads(yol.read_text(encoding="utf-8"))
        except Exception:
            continue
        kod = a.get("kod") or yol.stem
        ac = acik.get(kod, {})
        kare = yollar.AYAR / f"_kare_{kod}.jpg"
        son_kare = yollar.CIKTI / kod / "son_kare.jpg"  # motor, çalışırken saniyede bir yeniler
        profil = kurallar.PROFILLER.get(a.get("profil")) or kurallar.PROFILLER["ahir"]
        siniflar = [x for x in (a.get("siniflar") or profil["siniflar"]) if x in kurallar.SINIF_ADLARI]
        sayim = canli_sayim(kod)
        if sayim is None or sayim.get("ayar_sifirlama", "") != str((a.get("sayim") or {}).get("sifirlama") or ""):
            # motor bu sıfırlamadan sonra henüz çalışmadı: ayardaki başlangıç sayısı gösterilir
            bas_ = {x: int((a.get("sayim") or {}).get("baslangic", {}).get(x, 0) or 0) for x in siniflar}
            sayim = {"baslangic": bas_, "giren": {x: 0 for x in siniflar}, "cikan": {x: 0 for x in siniflar}, "iceride": dict(bas_),
                     "guncelleme": None}
        out.append({
            "kod": kod, "ad": a.get("ad", kod), "tur": (a.get("kamera") or {}).get("tur", "rtsp"),
            "profil": a.get("profil") if a.get("profil") in kurallar.PROFILLER else "ahir", "siniflar": siniflar,
            "kapi": len(a.get("kapilar") or []), "kural": len(kurallar.coz(a)),
            "beklenen": (a.get("sayim") or {}).get("beklenen") or {},
            "sayim": {alan: {x: int((sayim.get(alan) or {}).get(x, 0)) for x in siniflar} for alan in ("baslangic", "giren", "cikan", "iceride")}
                     | {"guncelleme": sayim.get("guncelleme")},
            "son_analiz": son.get(kod), "son_kare": f"/cikti/{kod}/son_kare.jpg?t={son_kare.stat().st_mtime_ns // 1_000_000}" if son_kare.exists() else None,
            "ayar_karesi": f"/ayar/{kare.name}?t={int(kare.stat().st_mtime)}" if kare.exists() else None,
            "acik": ac.get("n", 0), "acik_kritik": ac.get("ciddi") or 0, "suruyor": ac.get("suruyor") or 0, "en_yuksek_puan": ac.get("puan") or 0,
            "ornek": kod in yollar.ORNEK_ADLARI,
        })
    return out


def _topla(hedef: dict, kaynak: dict) -> None:
    for s, n in (kaynak or {}).items():
        hedef[s] = hedef.get(s, 0) + int(n or 0)


def _gunler(bas: str, bit: str) -> list[str]:
    a, b = dt.date.fromisoformat(bas[:10]), dt.date.fromisoformat(bit[:10])
    return [(a + dt.timedelta(days=i)).isoformat() for i in range((b - a).days + 1)]


def ozet(q: dict) -> dict:
    """Kontrol Odası: içerideki hayvanlar (canlı), dönemde giren / çıkan, uyarılar."""
    bas, bit = aralik(q)
    olaylar, olcumler = _olaylar(bas, bit), _olcumler(bas, bit)
    gunluk = {g: {"gun": g, "olay": 0, "kritik": 0, "izlenen_sn": 0.0, "giren": 0, "cikan": 0} for g in _gunler(bas, bit)}
    giren, cikan = {}, {}
    for m in olcumler:
        _topla(giren, m["giren"])
        _topla(cikan, m["cikan"])
        g = gunluk.get(m["bas"][:10])
        if g:
            g["izlenen_sn"] += m["sure_sn"]
            g["giren"] += sum(m["giren"].values())
            g["cikan"] += sum(m["cikan"].values())
    for o in olaylar:
        g = gunluk.get(o["zaman"][:10])
        if g:
            g["olay"] += 1
            g["kritik"] += o["ciddi"]
    aciklar = sorted((o for o in olaylar if o["durum"] == "acik"), key=lambda o: (-o["suruyor"], -o["puan"], o["zaman"]))
    kams = kameralar()
    iceride: dict = {}
    for k in kams:
        _topla(iceride, k["sayim"]["iceride"])
    return {
        "bas": bas, "bit": bit, "tesis": depo.genel()["tesis"],
        "izlenen_sn": round(sum(m["sure_sn"] for m in olcumler)), "olay": len(olaylar),
        "kritik": sum(o["ciddi"] for o in olaylar), "acik": len(aciklar), "suruyor": sum(o["suruyor"] for o in aciklar),
        "iceride": iceride, "giren": giren, "cikan": cikan,
        "seri": [{**g, "izlenen_sn": round(g["izlenen_sn"])} for g in gunluk.values()],
        "kameralar": kams, "canli": aciklar[:12],
    }


def olaylar(q: dict) -> dict:
    """Uyarılar listesi (süzgeçli)."""
    bas, bit = aralik({"gun": q.get("gun", 30), **q})
    liste = _olaylar(bas, bit, q.get("kamera") or None, yanlislar=True)
    for alan in ("kategori", "durum", "duzey", "vardiya", "kural"):
        if q.get(alan):
            liste = [o for o in liste if str(o[alan]) == q[alan]]
    if q.get("ciddi") == "1":
        liste = [o for o in liste if o["ciddi"]]
    if q.get("sirala") == "puan":
        liste.sort(key=lambda o: (-o["puan"], o["zaman"]))
    try:
        sinir = max(1, min(1000, int(q.get("sinir", 200))))
    except (TypeError, ValueError):
        sinir = 200
    gorevler = defaultdict(list)
    for r in depo.sor("SELECT gorev, olay FROM gorev_olay"):
        gorevler[r["olay"]].append(r["gorev"])
    for o in liste:
        o["gorevler"] = gorevler.get(o["id"], [])
    return {"toplam": len(liste), "olaylar": liste[:sinir]}


def analitik(q: dict) -> dict:
    """Sayım geçmişi: bir kamerada saat saat giren / çıkan (sınıf başına), saat sonundaki içeride, günlük toplamlar."""
    bas, bit = aralik({"gun": q.get("gun", 7), **q})
    kamera = q.get("kamera") or None
    olcumler = _olcumler(bas, bit, kamera, tam=True)
    olaylar_ = _olaylar(bas, bit, kamera)
    saatler: dict[str, dict] = {}
    gunler: dict[str, dict] = {}
    siniflar: list[str] = []
    for m in olcumler:
        for s_ in list(m["giren"]) + list(m["cikan"]) + list(m["iceride"]):
            if s_ not in siniflar:
                siniflar.append(s_)
        for kova, anahtar in ((saatler, m["bas"][:13]), (gunler, m["bas"][:10])):
            x = kova.setdefault(anahtar, {"an": anahtar, "giren": {}, "cikan": {}, "iceride": {}, "izlenen_sn": 0.0})
            _topla(x["giren"], m["giren"])
            _topla(x["cikan"], m["cikan"])
            x["iceride"] = {s_: int(n) for s_, n in m["iceride"].items()}  # dilimlerin sonuncusu
            x["izlenen_sn"] += m["sure_sn"]
    toplam_giren, toplam_cikan = {}, {}
    for x in gunler.values():
        _topla(toplam_giren, x["giren"])
        _topla(toplam_cikan, x["cikan"])
    kural_say = defaultdict(int)
    for o in olaylar_:
        kural_say[(o["kural"], o["kural_ad"])] += 1
    son_kare = yollar.CIKTI / kamera / "son_kare.jpg" if kamera else None
    yogun = max(saatler.values(), key=lambda x: sum(x["giren"].values()) + sum(x["cikan"].values()), default=None)
    return {
        "bas": bas, "bit": bit, "kamera": kamera, "parca": len(olcumler), "siniflar": siniflar,
        "son_kare": f"/cikti/{kamera}/son_kare.jpg?t={son_kare.stat().st_mtime_ns // 1_000_000}" if son_kare is not None and son_kare.exists() else None,
        "canli": canli_sayim(kamera) if kamera else None,
        "saatlik": [{**x, "izlenen_sn": round(x["izlenen_sn"])} for x in sorted(saatler.values(), key=lambda x: x["an"])],
        "gunluk": [{**x, "izlenen_sn": round(x["izlenen_sn"])} for x in sorted(gunler.values(), key=lambda x: x["an"])],
        "sayilar": {"giren": toplam_giren, "cikan": toplam_cikan, "olay": len(olaylar_), "kritik": sum(o["ciddi"] for o in olaylar_),
                    "izlenen_sn": round(sum(m["sure_sn"] for m in olcumler)),
                    "yogun_saat": (yogun["an"][11:13] + ":00") if yogun and (sum(yogun["giren"].values()) + sum(yogun["cikan"].values())) else None},
        "kurallar": sorted(({"kod": k, "ad": ad, "n": n} for (k, ad), n in kural_say.items()), key=lambda r: -r["n"]),
    }


def rapor(q: dict) -> dict:
    """Raporlar: sayım toplamları, uyarı eğilimi ve kural / kamera / vardiya / kapı kırılımları."""
    bas, bit = aralik({"gun": q.get("gun", 30), **q})
    olaylar_, olcumler = _olaylar(bas, bit), _olcumler(bas, bit)
    gunler = _gunler(bas, bit)
    haftalik = len(gunler) > 62

    def kova(tarih: str) -> str:
        if not haftalik:
            return tarih
        d = dt.date.fromisoformat(tarih)
        return (d - dt.timedelta(days=d.weekday())).isoformat()

    egilim = {}
    for g in gunler:
        egilim.setdefault(kova(g), {"d": kova(g), "olay": 0, "kritik": 0, "risk": 0})
    for o in olaylar_:
        e = egilim.get(kova(o["zaman"][:10]))
        if e:
            e["olay"] += 1
            e["kritik"] += o["ciddi"]
            e["risk"] += o["puan"]

    def kirilim(alan: str, ad_alani: str | None = None) -> list[dict]:
        g = defaultdict(lambda: {"n": 0, "kritik": 0, "risk": 0, "sure_sn": 0.0})
        for o in olaylar_:
            x = g[(o[alan], o[ad_alani] if ad_alani else o[alan])]
            x["n"] += 1
            x["kritik"] += o["ciddi"]
            x["risk"] += o["puan"]
            x["sure_sn"] += o["sure_sn"]
        return sorted(({"kod": k, "ad": ad, **{a: (round(v, 1) if isinstance(v, float) else v) for a, v in x.items()}}
                       for (k, ad), x in g.items()), key=lambda r: -r["risk"])

    yanit = []
    for o in olaylar_:
        if o["durum_zamani"] and o["durum"] != "acik":
            try:
                yanit.append((dt.datetime.fromisoformat(o["durum_zamani"]) - dt.datetime.fromisoformat(o["zaman"])).total_seconds() / 60)
            except ValueError:
                pass
    # önceki eşit uzunluktaki dönemle karşılaştırma
    uzun = dt.datetime.fromisoformat(bit) - dt.datetime.fromisoformat(bas)
    obas = (dt.datetime.fromisoformat(bas) - uzun - dt.timedelta(seconds=1)).isoformat()
    obit = (dt.datetime.fromisoformat(bas) - dt.timedelta(seconds=1)).isoformat()
    gorevler = depo.sor("SELECT durum, COUNT(*) AS n FROM gorev GROUP BY durum")
    kategori = kirilim("kategori")
    for r in kategori:
        r["ad"] = kurallar.KATEGORILER.get(r["kod"], r["kod"])
    return {
        "bas": bas, "bit": bit, "tesis": depo.genel()["tesis"], "haftalik": haftalik,
        "olay": len(olaylar_), "onceki_olay": len(_olaylar(obas, obit)), "kritik": sum(o["ciddi"] for o in olaylar_),
        "risk": sum(o["puan"] for o in olaylar_),
        "acik": sum(1 for o in olaylar_ if o["durum"] == "acik"), "cozulen": sum(1 for o in olaylar_ if o["durum"] == "cozuldu"),
        "yanlis": depo.sor("SELECT COUNT(*) AS n FROM olay WHERE zaman >= ? AND zaman <= ? AND durum = 'yanlis'", bas, bit)[0]["n"],
        "izlenen_sn": round(sum(m["sure_sn"] for m in olcumler)),
        "ort_yanit_dk": round(sum(yanit) / len(yanit), 1) if yanit else None,
        "egilim": list(egilim.values()),
        "kurallar": kirilim("kural", "kural_ad"), "kameralar": kirilim("kamera", "kamera_ad"), "vardiyalar": kirilim("vardiya"),
        "kategoriler": kategori, "bolgeler": [r for r in kirilim("bolge") if r["kod"]],
        "gorevler": {r["durum"]: r["n"] for r in gorevler},
        "sayim": _sayim_kirilimi(olcumler),
    }


def _sayim_kirilimi(olcumler: list[dict]) -> dict:
    """Dönemdeki sayım: sınıf başına ve kamera başına giren / çıkan, kameranın son içeride sayısı."""
    giren, cikan = {}, {}
    kams: dict[str, dict] = {}
    for m in olcumler:
        _topla(giren, m["giren"])
        _topla(cikan, m["cikan"])
        k = kams.setdefault(m["kamera"], {"kod": m["kamera"], "ad": m["kamera_ad"], "giren": {}, "cikan": {}, "iceride": {}})
        _topla(k["giren"], m["giren"])
        _topla(k["cikan"], m["cikan"])
        k["iceride"] = m["iceride"]
    return {"giren": giren, "cikan": cikan, "kameralar": list(kams.values())}


def gorevler() -> list[dict]:
    """Görevler; her biri için bağlı olaylar ve kapanış sonrası doğrulama."""
    liste = depo.sor("SELECT * FROM gorev ORDER BY (durum = 'kapandi'), COALESCE(son_tarih, '9999'), id DESC")
    bugun = dt.date.today().isoformat()
    for g in liste:
        bagli = depo.sor("SELECT o.id, o.zaman, o.kural, o.kural_ad, o.kamera, o.kamera_ad, o.bolge, o.puan, o.kare, o.klip FROM gorev_olay b "
                         "JOIN olay o ON o.id = b.olay WHERE b.gorev = ? ORDER BY o.zaman DESC", g["id"])
        g["olaylar"] = bagli
        g["gecikti"] = bool(g["son_tarih"] and g["durum"] != "kapandi" and g["son_tarih"] < bugun)
        # aynı kamera + kural (+ bölge) için haftalık olay sayısı: önlem işe yaradı mı?
        kamera = g["kamera"] or (bagli[0]["kamera"] if bagli else None)
        kural = g["kural"] or (bagli[0]["kural"] if bagli else None)
        g["haftalar"], g["dogrulama"] = [], None
        if kamera and kural:
            sql, p = "SELECT zaman, puan FROM olay WHERE kamera = ? AND kural = ? AND durum != 'yanlis'", [kamera, kural]
            if g["bolge"]:
                sql += " AND bolge = ?"
                p.append(g["bolge"])
            hafta = defaultdict(int)
            for o in depo.sor(sql, *p):
                d = dt.date.fromisoformat(o["zaman"][:10])
                hafta[(d - dt.timedelta(days=d.weekday())).isoformat()] += 1
            g["haftalar"] = [{"hafta": h, "n": n} for h, n in sorted(hafta.items())][-10:]
            if g["durum"] == "kapandi" and g["kapanma"]:
                sonra = depo.sor(sql + " AND zaman > ?", *p, g["kapanma"])
                izleme = depo.sor("SELECT COUNT(*) AS n FROM olcum WHERE kamera = ? AND bas > ?", kamera, g["kapanma"])[0]["n"]
                g["dogrulama"] = {"sonra_olay": len(sonra), "sonra_parca": izleme,
                                  "durum": "bekliyor" if izleme == 0 else ("tekrarladi" if sonra else "dogrulandi")}
    return liste


def excel() -> Path:
    """Son 30 günün raporunu cikti/rapor.xlsx olarak yazar."""
    from openpyxl import Workbook
    from openpyxl.styles import Font

    r = rapor({"gun": 30})
    duzey = {"kritik": "kritik", "yuksek": "yüksek"}
    kitap = Workbook()
    s = kitap.active
    s.title = "Özet"
    for satir in (["Tesis", r["tesis"]], ["Dönem", f"{r['bas'][:10]} – {r['bit'][:10]}"],
                  *[[f"Giren · {kurallar.SINIF_ADLARI.get(x, x)}", n] for x, n in r["sayim"]["giren"].items()],
                  *[[f"Çıkan · {kurallar.SINIF_ADLARI.get(x, x)}", n] for x, n in r["sayim"]["cikan"].items()],
                  ["Uyarı", r["olay"]], ["Önceki dönemde uyarı", r["onceki_olay"]], ["Kritik uyarı", r["kritik"]], ["Açık uyarı", r["acik"]],
                  ["Çözülen uyarı", r["cozulen"]], ["Yanlış uyarı", r["yanlis"]], ["İzlenen süre (saat)", round(r["izlenen_sn"] / 3600, 2)],
                  ["Ortalama yanıt süresi (dk)", r["ort_yanit_dk"]]):
        s.append(satir)
    ad_ = kurallar.SINIF_ADLARI
    s = kitap.create_sheet("Sayım (kamera)")
    s.append(["Kamera", "Sınıf", "Giren", "Çıkan", "Dönem sonunda içeride"])
    for k in r["sayim"]["kameralar"]:
        for sinif in sorted(set(k["giren"]) | set(k["cikan"]) | set(k["iceride"])):
            s.append([k["ad"], ad_.get(sinif, sinif), k["giren"].get(sinif, 0), k["cikan"].get(sinif, 0), k["iceride"].get(sinif, 0)])
    s = kitap.create_sheet("Sayım (saatlik)")
    s.append(["Kamera", "Saat", "Sınıf", "Giren", "Çıkan", "Saat sonunda içeride"])
    saatlik: dict = {}
    for m in _olcumler(r["bas"], r["bit"], tam=True):
        x = saatlik.setdefault((m["kamera_ad"], m["bas"][:13]), {"giren": {}, "cikan": {}, "iceride": {}})
        _topla(x["giren"], m["giren"])
        _topla(x["cikan"], m["cikan"])
        x["iceride"] = m["iceride"]
    for (kam, saat), x in sorted(saatlik.items(), key=lambda kv: (kv[0][1], kv[0][0])):
        for sinif in sorted(set(x["giren"]) | set(x["cikan"]) | set(x["iceride"])):
            s.append([kam, saat.replace("T", " ") + ":00", ad_.get(sinif, sinif), x["giren"].get(sinif, 0), x["cikan"].get(sinif, 0),
                      x["iceride"].get(sinif, 0)])
    for ad, baslik, liste in (("Uyarı kuralları", "Kural", r["kurallar"]), ("Uyarı kameraları", "Kamera", r["kameralar"]),
                              ("Vardiyalar", "Vardiya", r["vardiyalar"]), ("Kapılar", "Kapı", r["bolgeler"])):
        s = kitap.create_sheet(ad)
        s.append([baslik, "Uyarı", "Kritik", "Önem puanı toplamı", "Toplam süre (sn)"])
        for x in liste:
            s.append([x["ad"], x["n"], x["kritik"], x["risk"], x["sure_sn"]])
    s = kitap.create_sheet("Uyarılar")
    s.append(["No", "Zaman", "Kamera", "Kural", "Kategori", "Düzey", "Kapı", "Vardiya", "Önem", "Olasılık", "Önem puanı", "Süre (sn)", "Durum", "Üstlenen", "Açıklama", "Not"])
    for o in _olaylar(r["bas"], r["bit"], yanlislar=True):
        s.append([o["id"], o["zaman"].replace("T", " "), o["kamera_ad"], o["kural_ad"], kurallar.KATEGORILER.get(o["kategori"], o["kategori"]),
                  duzey.get(o["duzey"], o["duzey"]), o["bolge"], o["vardiya"], o["onem"], o["olasilik"], o["puan"], o["sure_sn"],
                  {"acik": "açık", "ustlenildi": "üstlenildi", "cozuldu": "çözüldü", "yanlis": "yanlış uyarı"}.get(o["durum"], o["durum"]),
                  o["ustlenen"], o["aciklama"], o["notlar"]])
    s = kitap.create_sheet("Görevler")
    s.append(["No", "Başlık", "Sorumlu", "Son tarih", "Durum", "Bağlı olay", "Oluşturma", "Kapanma", "Doğrulama"])
    for g in gorevler():
        s.append([g["id"], g["baslik"], g["sorumlu"], g["son_tarih"], {"acik": "açık", "suruyor": "sürüyor", "kapandi": "kapandı"}.get(g["durum"]),
                  len(g["olaylar"]), g["olusturma"].replace("T", " "), (g["kapanma"] or "").replace("T", " "),
                  {"dogrulandi": "kamera doğruladı", "tekrarladi": "tekrarladı", "bekliyor": "izleme bekleniyor"}.get((g["dogrulama"] or {}).get("durum"), "")])
    for s in kitap.worksheets:
        for h in s[1]:
            h.font = Font(bold=True)
        for sutun in s.columns:
            s.column_dimensions[sutun[0].column_letter].width = min(48, max(12, max(len(str(h.value or "")) for h in sutun) + 2))
    yollar.CIKTI.mkdir(parents=True, exist_ok=True)
    hedef = yollar.CIKTI / "rapor.xlsx"
    kitap.save(hedef)
    return hedef
