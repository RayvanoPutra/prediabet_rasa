"""
Script untuk mengisi ulang properti gambar_url di setiap node :Aktivitas
dengan URL gambar ASLI (bukan link pencarian) dari Pexels API.

Cara pakai:
1. pip install requests neo4j
2. Ganti PEXELS_API_KEY di bawah dengan API key kamu
3. Sesuaikan URI, USERNAME, PASSWORD Neo4j (samakan dengan app.py)
4. Jalankan: python isi_gambar_pexels.py
"""

import time
import requests
from neo4j import GraphDatabase

# ==== KONFIGURASI ====
PEXELS_API_KEY = "CLkmuwxCjAcWNEDvXta7dCRDg4CClKswv7V7u8qSu464Iejoju5Sn3QA"
NEO4J_URI = "neo4j://127.0.0.1:7687"
NEO4J_USER = "neo4j"
NEO4J_PASSWORD = "Db_202605"  # samakan dengan app.py

driver = GraphDatabase.driver(NEO4J_URI, auth=(NEO4J_USER, NEO4J_PASSWORD))

# Frasa pencarian bahasa Inggris yang natural per aktivitas,
# supaya hasil gambar dari Pexels relevan (bukan cuma 1 kata yang ambigu)
QUERY_PHRASE = {
    "American football": "person playing american football", "Aqua jogging": "person jogging in water pool",
    "Archery": "person shooting archery bow", "Badminton": "person playing badminton",
    "Ballet": "person dancing ballet", "Baseball": "person playing baseball",
    "Basketball": "person playing basketball", "Bowling": "person bowling",
    "Boxing": "person boxing training", "Burpees": "person doing burpees exercise",
    "Canoeing": "person paddling canoe", "Capoeira": "person practicing capoeira",
    "Carrying groceries": "person carrying grocery bags", "Cheerleading": "cheerleading squad performing",
    "Chopping wood": "person chopping wood with axe", "Cleaning": "person cleaning house",
    "Climbing stairs": "person climbing stairs", "Contemporary dance": "contemporary dance performance",
    "Cricket": "person playing cricket", "CrossFit": "person doing crossfit workout",
    "Cycling": "person riding bicycle", "Dancing": "person dancing",
    "Darts": "person playing darts", "Dog walking": "person walking dog",
    "Driving": "person driving vehicle", "Elliptical": "person on elliptical machine gym",
    "Fencing": "person fencing sport sword", "Field hockey": "person playing field hockey",
    "Fishing": "person fishing", "Frisbee": "person throwing frisbee",
    "Gardening": "person gardening", "Golf": "person playing golf",
    "HIIT": "person doing hiit workout", "Handball": "person playing handball",
    "Hang gliding": "person hang gliding", "Hiking": "person hiking mountain trail",
    "Horseback Riding": "person horseback riding", "Housework": "person doing housework chores",
    "Hula hoop": "person spinning hula hoop", "Ice skating": "person ice skating",
    "Jogging": "person jogging outdoors", "Judo": "person practicing judo",
    "Jumping Jacks": "person doing jumping jacks", "Jumping on trampoline": "person jumping on trampoline",
    "Jumping rope": "person jumping rope", "Kettlebell swings": "person kettlebell swing workout",
    "Lacrosse": "person playing lacrosse", "Laser tag": "people playing laser tag",
    "Marching band": "marching band performing", "Martial arts": "person practicing martial arts",
    "Mowing lawn": "person mowing lawn", "Netball": "person playing netball",
    "Paddleboarding": "person paddleboarding on water", "Paintball": "person playing paintball",
    "Paragliding": "person paragliding", "Parkour": "person doing parkour",
    "Pilates": "person doing pilates exercise", "Playing drums": "person playing drums",
    "Playing guitar": "person playing guitar", "Playing piano": "person playing piano",
    "Playing with kids": "parent playing with children", "Poledance": "pole dance fitness performer",
    "Raking leaves": "person raking leaves", "Rock climbing": "person rock climbing",
    "Rollerblading": "person rollerblading", "Rope climbing": "person climbing rope exercise",
    "Rowing": "person rowing boat exercise", "Rugby": "person playing rugby",
    "Running": "person running", "Sailing": "person sailing boat",
    "Sauna": "person relaxing in sauna", "Scuba diving": "person scuba diving underwater",
    "Shopping": "person shopping walking mall", "Shoveling snow": "person shoveling snow",
    "Singing": "person singing", "Sitting": "person sitting",
    "Skateboarding": "person skateboarding", "Skiing": "person skiing downhill",
    "Skydiving": "person skydiving", "Sleeping": "person sleeping in bed",
    "Snooker": "person playing snooker", "Snowboarding": "person snowboarding",
    "Soccer": "person playing soccer football", "Softball": "person playing softball",
    "Squash": "person playing squash sport", "Stair climbing machine": "person on stair climbing machine gym",
    "Standing desk": "person working at standing desk", "Standing still": "person standing still",
    "Stretching": "person stretching exercise", "Surfing": "person surfing wave",
    "Swimming": "person swimming pool", "Table Tennis": "person playing table tennis",
    "Table tennis": "person playing table tennis", "Tai chi": "person practicing tai chi",
    "Tennis": "person playing tennis", "Ultimate frisbee": "people playing ultimate frisbee",
    "Volleyball": "person playing volleyball", "Walking": "person walking",
    "Walking dog": "person walking dog", "Washing car": "person washing car",
    "Washing windows": "person washing windows", "Water aerobics": "people doing water aerobics pool",
    "Weight lifting": "person weight lifting gym", "Wheelchair use": "person using wheelchair",
    "Wind surfing": "person windsurfing", "Wrestling": "person wrestling sport",
    "Yoga": "person doing yoga pose",
}


def cari_gambar_pexels(query):
    """Cari 1 foto di Pexels, kembalikan URL gambar medium atau None kalau gagal."""
    url = "https://api.pexels.com/v1/search"
    headers = {"Authorization": PEXELS_API_KEY}
    params = {"query": query, "per_page": 1, "orientation": "square"}
    try:
        resp = requests.get(url, headers=headers, params=params, timeout=10)
        resp.raise_for_status()
        data = resp.json()
        photos = data.get("photos", [])
        if photos:
            return photos[0]["src"]["medium"]
        return None
    except Exception as e:
        print(f"  gagal cari '{query}':", e)
        return None


def update_gambar_di_neo4j(nama_en, url_gambar):
    """Set properti gambar_url untuk semua node Aktivitas dengan nama_en tsb."""
    query = """
    MATCH (a:Aktivitas {nama_en: $nama_en})
    SET a.gambar_url = $url
    RETURN count(a) AS jumlah
    """
    with driver.session() as session:
        result = session.run(query, nama_en=nama_en, url=url_gambar)
        return result.single()["jumlah"]


def main():
    total = len(QUERY_PHRASE)
    print(f"Memproses {total} aktivitas unik...\n")

    berhasil = 0
    gagal = []

    for i, (nama_en, phrase) in enumerate(QUERY_PHRASE.items(), start=1):
        print(f"[{i}/{total}] {nama_en} -> mencari: '{phrase}'")
        url_gambar = cari_gambar_pexels(phrase)

        if url_gambar:
            jumlah = update_gambar_di_neo4j(nama_en, url_gambar)
            print(f"  OK -> {url_gambar}  (update {jumlah} node)")
            berhasil += 1
        else:
            print(f"  tidak ditemukan gambar untuk '{nama_en}'")
            gagal.append(nama_en)

        # Pexels rate limit: 200 request/jam untuk akun gratis, kasih jeda kecil
        time.sleep(0.3)

    print("\n=== SELESAI ===")
    print(f"Berhasil: {berhasil}/{total}")
    if gagal:
        print("Gagal / tidak ketemu gambar untuk:", ", ".join(gagal))

    driver.close()


if __name__ == "__main__":
    main()