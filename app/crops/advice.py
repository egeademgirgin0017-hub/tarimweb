"""Ürün bazlı sulama/bakım tavsiye bilgi tabanı.

Yaygın tarım ürünleri için ideal toprak nemi (%), hava sıcaklığı (°C) ve
hava nemi (%) aralıklarını içerir. Bilgi tabanında olmayan ürünler için
genel (generic) aralıklar kullanılır.
"""

# Ürün -> ideal aralıklar (min, max) + kısa not
PRODUCT_RANGES = {
    "buğday": {
        "soil_moisture": (45, 70),
        "temperature": (10, 25),
        "humidity": (55, 75),
        "note": "Başaklanma döneminde su ihtiyacı en yüksektir.",
    },
    "arpa": {
        "soil_moisture": (40, 65),
        "temperature": (10, 25),
        "humidity": (50, 70),
        "note": "Kuraklığa dayanıklıdır; aşırı sulamadan kaçının.",
    },
    "mısır": {
        "soil_moisture": (55, 75),
        "temperature": (20, 32),
        "humidity": (60, 80),
        "note": "Tasselme döneminde nem eksikliği verimi ciddi düşürür.",
    },
    "pirinç": {
        "soil_moisture": (75, 95),
        "temperature": (22, 35),
        "humidity": (70, 90),
        "note": "Su bitkisidir; tarla sürekli su altında tutulabilir.",
    },
    "pamuk": {
        "soil_moisture": (55, 75),
        "temperature": (20, 35),
        "humidity": (50, 70),
        "note": "Çiçeklenme ve koza döneminde su ihtiyacı tepe yapar.",
    },
    "ayçiçeği": {
        "soil_moisture": (50, 70),
        "temperature": (18, 32),
        "humidity": (45, 70),
        "note": "Çiçeklenme döneminde su stresine hassastır.",
    },
    "domates": {
        "soil_moisture": (55, 75),
        "temperature": (18, 30),
        "humidity": (60, 80),
        "note": "Düzensiz sulama çatlamaya neden olur; toprak nemini sabit tutun.",
    },
    "biber": {
        "soil_moisture": (55, 75),
        "temperature": (20, 30),
        "humidity": (60, 80),
        "note": "Çiçek dökümü nem stresinin ilk işaretidir.",
    },
    "patates": {
        "soil_moisture": (60, 80),
        "temperature": (15, 25),
        "humidity": (60, 80),
        "note": "Yumru oluşumunda nem artırılmalı, hasattan önce kesilmelidir.",
    },
    "soğan": {
        "soil_moisture": (50, 70),
        "temperature": (13, 28),
        "humidity": (50, 70),
        "note": "Hasada yakın dönemde sulama azaltılır.",
    },
    "salatalık": {
        "soil_moisture": (60, 85),
        "temperature": (20, 30),
        "humidity": (70, 90),
        "note": "Sık ve hafif sulama sever; nem düşerse acılık artar.",
    },
    "marul": {
        "soil_moisture": (60, 80),
        "temperature": (12, 22),
        "humidity": (65, 85),
        "note": "Serin ve nemli koşulları sever; sıcakta acılaşır.",
    },
    "havuç": {
        "soil_moisture": (55, 75),
        "temperature": (13, 24),
        "humidity": (55, 75),
        "note": "Düzenli nem yumru kalitesini belirler.",
    },
    "lahana": {
        "soil_moisture": (60, 80),
        "temperature": (12, 24),
        "humidity": (60, 85),
        "note": "Bağ döneminde su stresi baş oluşumunu engeller.",
    },
    "elma": {
        "soil_moisture": (50, 70),
        "temperature": (12, 28),
        "humidity": (55, 75),
        "note": "Meyve büyüme döneminde sulama aralığı kısaltılmalıdır.",
    },
    "üzüm": {
        "soil_moisture": (45, 65),
        "temperature": (15, 32),
        "humidity": (45, 65),
        "note": "Hasat öncesi kuraklık şeker oranını artırır; aşırı nem hastalık riski taşır.",
    },
    "zeytin": {
        "soil_moisture": (35, 60),
        "temperature": (15, 35),
        "humidity": (40, 65),
        "note": "Kuraklığa dayanıklıdır; sulama verimi artırır ama zorunlu değildir.",
    },
    "çilek": {
        "soil_moisture": (60, 80),
        "temperature": (15, 26),
        "humidity": (65, 85),
        "note": "Yüzeysel kökleri nedeniyle sık hafif sulama ister.",
    },
    "fasulye": {
        "soil_moisture": (50, 70),
        "temperature": (18, 30),
        "humidity": (55, 75),
        "note": "Çiçeklenmede nem stresi bakla oluşumunu düşürür.",
    },
    "nohut": {
        "soil_moisture": (35, 55),
        "temperature": (15, 30),
        "humidity": (40, 60),
        "note": "Kuraklığa toleranslıdır; aşırı sulama çürüme yapar.",
    },
    "mercimek": {
        "soil_moisture": (35, 55),
        "temperature": (12, 28),
        "humidity": (40, 60),
        "note": "Ilıman ve az nemli koşulları tercih eder.",
    },
    "armut": {
        "soil_moisture": (50, 70),
        "temperature": (12, 26),
        "humidity": (55, 75),
        "note": "Meyve dolumunda düzenli sulama gerekir.",
    },
    "şeftali": {
        "soil_moisture": (50, 70),
        "temperature": (15, 30),
        "humidity": (50, 70),
        "note": "Meyve olgunlaşmasında nem stresi meyveyi küçültür.",
    },
    "tütün": {
        "soil_moisture": (50, 70),
        "temperature": (18, 30),
        "humidity": (55, 75),
        "note": "Fide döneminde nem kritiktir, sonra azaltılır.",
    },
}

# Bilgi tabanında olmayan ürünler için genel aralıklar
GENERIC = {
    "soil_moisture": (45, 75),
    "temperature": (10, 32),
    "humidity": (50, 80),
    "note": "Bu ürün için özel aralık tanımlı değil; genel aralıklar kullanılıyor.",
}

METRIC_LABELS = {
    "soil_moisture": "Toprak nemi (%)",
    "temperature": "Sıcaklık (°C)",
    "humidity": "Hava nemi (%)",
}


def get_product_advice(product_name):
    """Ürün adına göre ideal aralıkları döndürür (bilgi tabanında yoksa generic)."""
    key = (product_name or "").strip().lower()
    if key in PRODUCT_RANGES:
        return dict(PRODUCT_RANGES[key], known=True)
    return dict(GENERIC, known=False)


def evaluate_against_ranges(advice, reading):
    """Okuma değerlerini ideal aralıklarla karşılaştırıp durum sözlüğü döndürür.

    Her metrik için: {"value", "min", "max", "status"} — status:
    "düşük" / "uygun" / "yüksek". Okumada olmayan metrikler atlanır.
    """
    result = {}
    for metric in ("soil_moisture", "temperature", "humidity"):
        value = reading.get(metric)
        rng = advice.get(metric)
        if value is None or not rng:
            continue
        lo, hi = rng
        if value < lo:
            status = "düşük"
        elif value > hi:
            status = "yüksek"
        else:
            status = "uygun"
        result[metric] = {
            "value": round(value, 1),
            "min": lo,
            "max": hi,
            "status": status,
        }
    return result


def build_advice_response(product_name, reading=None):
    """Tavsiye yanıtını oluşturur; okuma varsa durum değerlendirmesi ekler."""
    advice = get_product_advice(product_name)
    response = {
        "product": product_name,
        "known": advice["known"],
        "ranges": {
            metric: {"min": rng[0], "max": rng[1], "label": METRIC_LABELS[metric]}
            for metric, rng in (
                ("soil_moisture", advice["soil_moisture"]),
                ("temperature", advice["temperature"]),
                ("humidity", advice["humidity"]),
            )
        },
        "note": advice["note"],
        "evaluation": None,
        "summary": "Değerlendirme için sensör verisi belirtilmedi.",
    }
    if reading:
        evaluation = evaluate_against_ranges(advice, reading)
        if evaluation:
            response["evaluation"] = evaluation
            problems = [m for m, d in evaluation.items() if d["status"] != "uygun"]
            if not problems:
                response["summary"] = "Tüm değerler ideal aralıkta."
            else:
                parts = []
                for m in problems:
                    d = evaluation[m]
                    if d["status"] == "düşük":
                        parts.append(
                            f"{METRIC_LABELS[m].lower()} düşük ({d['value']}, ideal {d['min']}-{d['max']})"
                        )
                    else:
                        parts.append(
                            f"{METRIC_LABELS[m].lower()} yüksek ({d['value']}, ideal {d['min']}-{d['max']})"
                        )
                response["summary"] = "Dikkat: " + ", ".join(parts) + "."
    return response
