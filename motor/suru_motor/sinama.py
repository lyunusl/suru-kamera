"""Sınama sonuçları. Bu dosyayı egitim/dene_sayim.py yazar; elle değiştirmeyin.

SINAMA: yapay tespit dizileriyle (model çalışmadan) geçen / toplam denetim sayısı.
OZELLIKLER: özelliklerin dürüst durumu. Hayvanlı gerçek videoda doğrulanmadan hiçbiri "hazir" değildir.
Son koşu: eşleştirme açgözlü.
"""
SINAMA = {
    "sayim": {"gecen": 26, "toplam": 26},
    "eksik_hayvan": {"gecen": 4, "toplam": 4},
    "izin_disi_cikis": {"gecen": 5, "toplam": 5},
    "kapida_yigilma": {"gecen": 4, "toplam": 4},
}

OZELLIKLER = {
    "izleme": {"durum": "deneysel", "not": "İzleyici yapay dizilerle sınandı; hayvanlı gerçek videoda iz kopması ve karışması ölçülmedi."},
    "sayim": {"durum": "deneysel", "not": "Çizgi geçişi yapay dizilerle sınandı; gerçek kapıda doğruluk ölçülmedi."},
    "ahir": {"durum": "deneysel", "not": "COCO sınıfları: koyun ile keçi ayrılmaz, sığır/koyun karışabilir."},
    "kumes": {"durum": "sinirli", "not": "COCO \"bird\" sınıfı yoğun, üst üste ve tepeden görülen tavuklarda zayıftır."},
    "kisi_gizleme": {"durum": "deneysel", "not": "Kişi kutuları bulanıklaştırılır; kaçan kişi bulanıklaşmaz."},
}
