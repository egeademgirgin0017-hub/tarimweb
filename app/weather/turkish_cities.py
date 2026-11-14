"""Türkiye'nin 81 ilinin koordinat listesi.

OpenWeatherMap API'ye giden sorgular icin kullanilabilir.
Koordinatlar yaklasik merkez noktalardir.
"""

TURKEY_CITIES: dict[str, dict] = {
    "adana": {"name": "Adana", "lat": 37.0000, "lon": 35.3213, "ilce": "Merkez"},
    "adiyaman": {"name": "Adıyaman", "lat": 37.7648, "lon": 38.2763, "ilce": "Merkez"},
    "afyonkarahisar": {
        "name": "Afyonkarahisar",
        "lat": 38.7561,
        "lon": 30.5424,
        "ilce": "Merkez",
    },
    "agri": {"name": "Ağrı", "lat": 39.7194, "lon": 43.0533, "ilce": "Merkez"},
    "aksaray": {"name": "Aksaray", "lat": 38.3692, "lon": 34.0376, "ilce": "Merkez"},
    "amasya": {"name": "Amasya", "lat": 40.6499, "lon": 35.8353, "ilce": "Merkez"},
    "ankara": {"name": "Ankara", "lat": 39.9334, "lon": 32.8597, "ilce": "Merkez"},
    "antalya": {"name": "Antalya", "lat": 36.8969, "lon": 30.7133, "ilce": "Merkez"},
    "ardahan": {"name": "Ardahan", "lat": 41.1102, "lon": 42.7022, "ilce": "Merkez"},
    "artvin": {"name": "Artvin", "lat": 41.1816, "lon": 41.8173, "ilce": "Merkez"},
    "aydin": {"name": "Aydın", "lat": 37.8445, "lon": 27.8466, "ilce": "Merkez"},
    "balikesir": {
        "name": "Balıkesir",
        "lat": 39.6484,
        "lon": 27.8826,
        "ilce": "Merkez",
    },
    "bartin": {"name": "Bartın", "lat": 41.6262, "lon": 32.3375, "ilce": "Merkez"},
    "batman": {"name": "Batman", "lat": 37.8812, "lon": 41.1361, "ilce": "Merkez"},
    "bayburt": {"name": "Bayburt", "lat": 40.2578, "lon": 40.2261, "ilce": "Merkez"},
    "bilecik": {"name": "Bilecik", "lat": 40.1411, "lon": 29.9793, "ilce": "Merkez"},
    "bingol": {"name": "Bingöl", "lat": 38.8846, "lon": 40.4989, "ilce": "Merkez"},
    "bitlis": {"name": "Bitlis", "lat": 38.3938, "lon": 42.1232, "ilce": "Merkez"},
    "bolu": {"name": "Bolu", "lat": 40.7357, "lon": 31.6079, "ilce": "Merkez"},
    "burdur": {"name": "Burdur", "lat": 37.7203, "lon": 30.1797, "ilce": "Merkez"},
    "bursa": {"name": "Bursa", "lat": 40.1826, "lon": 29.0552, "ilce": "Merkez"},
    "canakkale": {
        "name": "Çanakkale",
        "lat": 40.1468,
        "lon": 26.4107,
        "ilce": "Merkez",
    },
    "cankiri": {"name": "Çankırı", "lat": 40.5989, "lon": 33.6186, "ilce": "Merkez"},
    "corum": {"name": "Çorum", "lat": 40.5459, "lon": 34.9533, "ilce": "Merkez"},
    "denizli": {"name": "Denizli", "lat": 37.7765, "lon": 29.0865, "ilce": "Merkez"},
    "diyarbakir": {
        "name": "Diyarbakır",
        "lat": 37.9144,
        "lon": 40.2306,
        "ilce": "Merkez",
    },
    "duzce": {"name": "Düzce", "lat": 40.8383, "lon": 31.1649, "ilce": "Merkez"},
    "edirne": {"name": "Edirne", "lat": 41.6763, "lon": 26.5566, "ilce": "Merkez"},
    "elazig": {"name": "Elazığ", "lat": 38.6733, "lon": 39.2232, "ilce": "Merkez"},
    "erzincan": {"name": "Erzincan", "lat": 39.7495, "lon": 39.4925, "ilce": "Merkez"},
    "erzurum": {"name": "Erzurum", "lat": 39.9056, "lon": 41.2679, "ilce": "Merkez"},
    "eskisehir": {
        "name": "Eskişehir",
        "lat": 39.7667,
        "lon": 30.5256,
        "ilce": "Merkez",
    },
    "gaziantep": {
        "name": "Gaziantep",
        "lat": 37.0662,
        "lon": 37.3833,
        "ilce": "Merkez",
    },
    "giresun": {"name": "Giresun", "lat": 40.9115, "lon": 38.3881, "ilce": "Merkez"},
    "gumushane": {
        "name": "Gümüşhane",
        "lat": 40.4594,
        "lon": 39.4797,
        "ilce": "Merkez",
    },
    "hakkarı": {"name": "Hakkâri", "lat": 37.5744, "lon": 43.7407, "ilce": "Merkez"},
    "hatay": {"name": "Hatay", "lat": 36.2020, "lon": 36.1606, "ilce": "Merkez"},
    "igdir": {"name": "Iğdır", "lat": 39.9175, "lon": 44.0364, "ilce": "Merkez"},
    "isparta": {"name": "Isparta", "lat": 37.7648, "lon": 30.5566, "ilce": "Merkez"},
    "istanbul": {"name": "İstanbul", "lat": 41.0082, "lon": 28.9784, "ilce": "Merkez"},
    "izmir": {"name": "İzmir", "lat": 38.4192, "lon": 27.1287, "ilce": "Merkez"},
    "kahramanmaras": {
        "name": "Kahramanmaraş",
        "lat": 37.5847,
        "lon": 36.9294,
        "ilce": "Merkez",
    },
    "karabuk": {"name": "Karabük", "lat": 41.2062, "lon": 32.6226, "ilce": "Merkez"},
    "karaman": {"name": "Karaman", "lat": 37.1811, "lon": 33.2150, "ilce": "Merkez"},
    "kars": {"name": "Kars", "lat": 40.6013, "lon": 43.0954, "ilce": "Merkez"},
    "kastamonu": {
        "name": "Kastamonu",
        "lat": 41.3781,
        "lon": 33.7765,
        "ilce": "Merkez",
    },
    "kayseri": {"name": "Kayseri", "lat": 38.7312, "lon": 35.4787, "ilce": "Merkez"},
    "kirikkale": {
        "name": "Kırıkkale",
        "lat": 39.8456,
        "lon": 33.5155,
        "ilce": "Merkez",
    },
    "kirklareli": {
        "name": "Kırklareli",
        "lat": 41.7351,
        "lon": 27.2169,
        "ilce": "Merkez",
    },
    "kirsehir": {"name": "Kırşehir", "lat": 39.1450, "lon": 34.1646, "ilce": "Merkez"},
    "kilis": {"name": "Kilis", "lat": 36.7188, "lon": 37.1195, "ilce": "Merkez"},
    "kocaeli": {"name": "Kocaeli", "lat": 40.7703, "lon": 29.9352, "ilce": "Merkez"},
    "konya": {"name": "Konya", "lat": 37.8746, "lon": 32.4932, "ilce": "Merkez"},
    "kutahya": {"name": "Kütahya", "lat": 39.4166, "lon": 29.9821, "ilce": "Merkez"},
    "malatya": {"name": "Malatya", "lat": 38.3552, "lon": 38.3095, "ilce": "Merkez"},
    "manisa": {"name": "Manisa", "lat": 38.6150, "lon": 27.4312, "ilce": "Merkez"},
    "mardin": {"name": "Mardin", "lat": 37.3162, "lon": 40.7372, "ilce": "Merkez"},
    "mersin": {"name": "Mersin", "lat": 36.8121, "lon": 34.6415, "ilce": "Merkez"},
    "mugla": {"name": "Muğla", "lat": 37.2151, "lon": 28.3636, "ilce": "Merkez"},
    "mus": {"name": "Muş", "lat": 38.9511, "lon": 41.5058, "ilce": "Merkez"},
    "nevsehir": {"name": "Nevşehir", "lat": 38.6242, "lon": 34.7239, "ilce": "Merkez"},
    "nigde": {"name": "Niğde", "lat": 37.9690, "lon": 34.6809, "ilce": "Merkez"},
    "ordu": {"name": "Ordu", "lat": 40.9837, "lon": 37.8770, "ilce": "Merkez"},
    "osmaniye": {"name": "Osmaniye", "lat": 37.0742, "lon": 36.2478, "ilce": "Merkez"},
    "rize": {"name": "Rize", "lat": 41.0206, "lon": 40.5224, "ilce": "Merkez"},
    "sakarya": {"name": "Sakarya", "lat": 40.7703, "lon": 30.3002, "ilce": "Merkez"},
    "samsun": {"name": "Samsun", "lat": 41.2867, "lon": 36.3300, "ilce": "Merkez"},
    "siirt": {"name": "Siirt", "lat": 37.9331, "lon": 41.9543, "ilce": "Merkez"},
    "sinop": {"name": "Sinop", "lat": 42.0230, "lon": 35.1531, "ilce": "Merkez"},
    "sivas": {"name": "Sivas", "lat": 39.7477, "lon": 37.0171, "ilce": "Merkez"},
    "sanliurfa": {
        "name": "Şanlıurfa",
        "lat": 37.1671,
        "lon": 38.7935,
        "ilce": "Merkez",
    },
    "sirnak": {"name": "Şırnak", "lat": 37.5156, "lon": 42.4594, "ilce": "Merkez"},
    "tekirdag": {"name": "Tekirdağ", "lat": 40.9785, "lon": 27.5085, "ilce": "Merkez"},
    "tokat": {"name": "Tokat", "lat": 40.3151, "lon": 36.5551, "ilce": "Merkez"},
    "trabzon": {"name": "Trabzon", "lat": 41.0015, "lon": 39.7179, "ilce": "Merkez"},
    "tunceli": {"name": "Tunceli", "lat": 39.1067, "lon": 39.5406, "ilce": "Merkez"},
    "usak": {"name": "Uşak", "lat": 38.6739, "lon": 29.4064, "ilce": "Merkez"},
    "van": {"name": "Van", "lat": 38.4927, "lon": 43.3797, "ilce": "Merkez"},
    "yalova": {"name": "Yalova", "lat": 40.6547, "lon": 29.2737, "ilce": "Merkez"},
    "yozgat": {"name": "Yozgat", "lat": 39.8181, "lon": 34.8133, "ilce": "Merkez"},
    "zonguldak": {
        "name": "Zonguldak",
        "lat": 41.4564,
        "lon": 31.7957,
        "ilce": "Merkez",
    },
}


def get_city_coords(city_key: str) -> dict | None:
    """Il anahtarina gore koordinatlari dondur."""
    return TURKEY_CITIES.get(city_key.lower())


def get_all_cities() -> list[dict]:
    """Tum illeri liste halinde dondur."""
    return [{"key": key, **info} for key, info in TURKEY_CITIES.items()]


def get_city_keys() -> list[str]:
    """Tum il anahtarlarini dondur."""
    return list(TURKEY_CITIES.keys())
