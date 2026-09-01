"""TOPRAK — Sehir ve Ilce Listesi"""
from pathlib import Path

SEHIR_ILCELERI = {
    "Adana": ["Aladag", "Ceyhan", "Cukurova", "Feke", "Imamoglu", "Karaisali", "Karatas", "Kozan", "Pozanti", "Saimbeyli", "Saricam", "Seyhan", "Tufanbeyli", "Yumurtalik", "Yuregir"],
    "Adiyaman": ["Besincik", "Celikhan", "Gerger", "Golbasi", "Kahta", "Merkez", "Samsat", "Sincik", "Tut"],
    "Afyonkarahisar": ["Basmakci", "Bayat", "Bolvadin", "Cay", "Cobanlar", "Dazkiri", "Dinar", "Emirdag", "Evciler", "Hocalar", "Ihsaniye", "Iscehisar", "Kiziloren", "Merkez", "Sandikli", "Sinanpasa", "Suhut", "Sultandagi"],
    "Agri": ["Diyadin", "Dogubayazit", "Eleskirt", "Hamur", "Patnos", "Merkez", "Taslicay", "Tutak"],
    "Amasya": ["Goynucek", "Gumushacikoy", "Hamamozu", "Merzifon", "Suluova", "Tasova", "Merkez"],
    "Ankara": ["Akyurt", "Altindag", "Ayas", "Bala", "Beypazari", "Camlidere", "Cankaya", "Cubuk", "Elmadag", "Etimesgut", "Evren", "Golbasi", "Gudul", "Haymana", "Kalecik", "Kazan", "Kecioeren", "Kizilcahamam", "Mamak", "Nallihan", "Polatli", "Pursaklari", "Sereflikochisar", "Sincan", "Yenimahalle", "Merkez"],
    "Antalya": ["Akseki", "Aksu", "Alanya", "Demre", "Dosemealti", "Elmali", "Finike", "Gazipasa", "Gundogmus", "Ibradi", "Kale", "Kas", "Kemer", "Kepez", "Konyaalti", "Korkuteli", "Kumluca", "Manavgat", "Muratpasa", "Serik", "Merkez"],
    "Artvin": ["Ardanuc", "Arhavi", "Borcka", "Hopa", "Kemalpasa", "Murgul", "Savsat", "Yusufeli", "Merkez"],
    "Aydin": ["Bozdogan", "Buharkent", "Cine", "Didim", "Efeler", "Germencik", "Incirliova", "Karacasu", "Karpuzlu", "Kocarli", "Kosk", "Kusadasi", "Kuyucak", "Nazilli", "Soke", "Sultanhisar", "Yenipazar", "Merkez"],
    "Balikesir": ["Altieylul", "Ayvalik", "Balya", "Bandirma", "Bigadic", "Burhaniye", "Dursunbey", "Edremit", "Erdek", "Gomec", "Gonen", "Havran", "Ivrindi", "Karesi", "Kepsut", "Manyas", "Marmara", "Savastepe", "Sindirgi", "Susurluk", "Merkez"],
    "Bilecik": ["Bozuyuk", "Golpazari", "Inhisar", "Osmaneli", "Pazaryeri", "Sogut", "Yenipazar", "Merkez"],
    "Bingol": ["Adakli", "Genc", "Karliova", "Kigi", "Solhan", "Yayladere", "Yedisu", "Merkez"],
    "Bitlis": ["Adilcevaz", "Ahlat", "Guroymak", "Hizan", "Mutki", "Tatvan", "Merkez"],
    "Bolu": ["Dortdivan", "Gerede", "Goynuk", "Kibriscik", "Mengen", "Mudurnu", "Seben", "Yenicaagaç", "Merkez"],
    "Burdur": ["Aglasun", "Altinyayla", "Bucak", "Celtikci", "C Golcuk", "Karamanli", "Kemer", "Tefenni", "Yesilova", "Merkez"],
    "Bursa": ["Buyukorhan", "Gemlik", "Gursu", "Harmancik", "Inegol", "Iznik", "Karacabey", "Keles", "Kestel", "Mudanya", "Mustafakemalpasa", "Nilufer", "Orhaneli", "Orhangazi", "Osmangazi", "Yenisehir", "Yildirim", "Merkez"],
    "Canakkale": ["Ayvacik", "Bayramic", "Biga", "Bozcaada", "Can", "Eceabat", "Ezine", "Gelibolu", "Gokceada", "Lapseki", "Yenice", "Merkez"],
    "Cankiri": ["Atkaracalar", "Bayramoren", "Cerkes", "Eldivan", "Ilgiz", "Kizilirmak", "Korgun", "Kurpinar", "Orta", "Sabanozu", "Yaprakli", "Merkez"],
    "Corum": ["Alaca", "Bayat", "Bogazkale", "Dodurga", "Iskilip", "Kargi", "Lacin", "Mecitozu", "Oguzlar", "Ortakoy", "Osmancik", "Sungurlu", "Ugurludere", "Merkez"],
    "Denizli": ["Acipayam", "Babadag", "Baklan", "Bekilli", "Beyagaç", "Bozkurt", "Buldan", "Cal", "Cameli", "Cardak", "Civril", "Guney", "Honaz", "Kale", "Merkezefeni", "Pamukkale", "Saraykoy", "Serinhisar", "Tavas"],
    "Diyarbakir": ["Bismil", "Cermik", "Cinar", "Cungus", "Dicle", "Egil", "Ergani", "Hani", "Hazro", "Kocakoy", "Kulp", "Lice", "Silvan", "Sur", "Yenisehir", "Merkez"],
}
