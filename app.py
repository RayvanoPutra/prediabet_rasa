import random
import os
import re
import datetime
import io
import base64
import requests
import html  
import easyocr
import numpy as np
import pytesseract
import pytz
from flask import Flask, request, jsonify
from datetime import datetime
from PIL import Image
from flask import Flask, request, jsonify, render_template, session, redirect, url_for
from flask import Flask, request, jsonify
from flask_cors import CORS
from flask_cors import cross_origin
from neo4j import GraphDatabase
from PIL import Image, ImageOps, ImageEnhance
# Pustaka keamanan untuk enkripsi password
from werkzeug.security import generate_password_hash, check_password_hash

from rasa_lokal.dns import query

# Mengunci lokasi folder secara absolut
BASE_DIR = os.path.abspath(os.path.dirname(__file__))
TEMPLATE_DIR = os.path.join(BASE_DIR, 'templates')
STATIC_DIR = os.path.join(BASE_DIR, 'static')



app = Flask(__name__)
CORS(app)
app.config['MAX_CONTENT_LENGTH'] = 32 * 1024 * 1024

# KODE BARU (GANTI MENJADI INI)
reader = easyocr.Reader(['id', 'en'], gpu=True)

# Secret Key untuk session
app.secret_key = "kunci_rahasia_prediabeat_2026"

# lokasi instalasi Tesseract
pytesseract.pytesseract.tesseract_cmd = r'C:\Program Files\Tesseract-OCR\tesseract.exe'


# Konfigurasi Koneksi Neo4j
URI = os.getenv("NEO4J_URI", "neo4j+s://bf212f1a.databases.neo4j.io")
USERNAME = os.getenv("NEO4J_USER", "neo4j")
PASSWORD = os.getenv("NEO4J_PASSWORD", "UGPEp1J1UH9QXgTfFq9dRfEObfBeuR-XRR4-lud0_-s")



driver = GraphDatabase.driver(
    URI,
    auth=(USERNAME, PASSWORD),
    
    # 💡 TAMBAHKAN DUA BARIS KONFIGURASI DI BAWAH INI:
    max_connection_lifetime=30,    # Menutup koneksi yang idle lebih dari 30 detik
    keep_alive=True                # Menjaga koneksi tetap hidup secara berkala
)

# Menutup driver secara otomatis ketika context aplikasi Flask berakhir
# @app.teardown_appcontext
# def close_neo4j_driver(exception):
    # if driver:
        # driver.close()

# Fungsi pembantu untuk mengekstrak angka murni dari string (misal: "448" atau "67.1" -> float)
def bersihkan_ke_float(nilai):
    if nilai in [None, "-", "None", ""]:
        return None
    try:
        s_nilai = str(nilai).strip().replace('\r', '').replace('\n', '')
        if s_nilai.count('.') > 1:
            s_nilai = s_nilai.replace('.', '')
        s_nilai = s_nilai.replace(',', '.')
        
        angka_saja = re.findall(r"[-+]?\d*\.\d+|\d+", s_nilai)
        if angka_saja:
            return float(angka_saja[0])
        return None
    except (ValueError, TypeError):
        return None

# ========================================================
# 0. ROUTING NAVIGASI HALAMAN
# ========================================================

@app.route('/')
def home_page():
    user_email = session.get('userId') 
    username = session.get('username', 'Guest')
    
    # Inisialisasi dictionary data_user dengan nilai default
    data_user = {
        "bmi": None,
        "tdee": None,
        "kalori": None,
        "status": None
    }
    
    # Indikator status login untuk dibaca di HTML
    terautentikasi = False

    # Logika: Jika user SUDAH LOGIN, barulah kita ambil datanya dari Neo4j
    if user_email:
        terautentikasi = True
        query = """
        OPTIONAL MATCH (u:User {email: $email})-[:MEMILIKI_PROFIL]->(k1:ProfilKesehatan)
        OPTIONAL MATCH (k2:ProfilKesehatan {userId: $email})
        WITH coalesce(k1, k2) AS k
        WHERE k IS NOT NULL
        RETURN k.bmi AS bmi, k.tdee AS tdee, k.target_kalori AS kalori, k.status_risiko AS status
        LIMIT 1
        """
        try:
            with driver.session() as cypher_session:
                result = cypher_session.run(query, email=user_email)
                record = result.single()
                if record:
                    bmi_raw = bersihkan_ke_float(record["bmi"])
                    tdee_raw = bersihkan_ke_float(record["tdee"])
                    kalori_raw = bersihkan_ke_float(record["kalori"])

                    data_user["bmi"] = round(bmi_raw, 1) if bmi_raw else None
                    data_user["tdee"] = int(tdee_raw) if tdee_raw else None
                    data_user["kalori"] = int(kalori_raw) if kalori_raw else None
                    data_user["status"] = str(record["status"]).strip() if record["status"] is not None else None
        except Exception as e:
            print("Gagal mengambil data kesehatan dari Neo4j:", e)

    # Kirim variabel terautentikasi ke home.html
    return render_template('home.html', username=username, data_user=data_user, terautentikasi=terautentikasi)

# chatbot
@app.route('/chatbot')
def chatbot_page():
    if 'userId' not in session:
        return redirect(url_for('login_page'))
    return render_template('chatbot.html')

# login
@app.route('/login')
def login_page():
    return render_template('login.html')

# signup
@app.route('/signup')
def signup_page():
    return render_template('signup.html')

# logout
@app.route('/logout')
def logout():
    session.clear()
    return redirect(url_for('login_page'))

# diet
@app.route('/program-diet')
def program_diet_page():
    if 'userId' not in session:
        return redirect(url_for('login_page'))
    return render_template('program_diet.html')

# ======================================================== 
# PENGAMBILAN DATA KESEHATAN UNTUK CARD HOME & REKOMENDASI SINGKAT (SINKRON DIET)
# ========================================================
@app.route('/api/get_health_data', methods=['POST'])
def get_health_data():
    data = request.json
    if not data:
        return jsonify({"status": "gagal", "pesan": "Payload JSON kosong"}), 400
        
    email = data.get('email')
    if not email:
        return jsonify({"status": "gagal", "pesan": "Email tidak disertakan"}), 400

    query_user = """
    MATCH (u:User {email: $email})
    OPTIONAL MATCH (u)-[r:MENJALANI_DIET]->(d:Diet)
    OPTIONAL MATCH (u)-[:MEMILIKI_PROFIL]->(k:ProfilKesehatan)
    RETURN k.bmi AS bmi, 
           k.tdee AS tdee, 
           coalesce(r.target_kalori_harian, coalesce(k.target_kalori, 1500)) AS kalori, 
           k.status_risiko AS status, 
           k.pantangan AS pantangan,
           d.nama AS nama_diet,
           u.berat_badan AS berat_badan,    
           u.tinggi_badan AS tinggi_badan,  
           u.gender AS gender,              
           u.usia AS usia                   
    LIMIT 1
    """
    
    try:
        with driver.session() as cypher_session:
            result_user = cypher_session.run(query_user, email=email)
            record_user = result_user.single()
            
            if record_user and record_user["bmi"] is not None:
                bmi_val = bersihkan_ke_float(record_user["bmi"])
                tdee_val = bersihkan_ke_float(record_user["tdee"])
                kalori_val = bersihkan_ke_float(record_user["kalori"])
                status_val = record_user["status"]
                nama_diet_aktif = record_user["nama_diet"] or "Diet Rendah Karbohidrat"
                
                pantangan_val = record_user["pantangan"] if record_user["pantangan"] is not None else []

                bmi_numeric = float(bmi_val) if bmi_val else 0.0
                max_kalori = 350.0 if bmi_numeric >= 23.0 else 600.0

                # --- 🎯 HITUNG TARGET MAKRO HARIAN USER ---
                target_kalori_numeric = float(kalori_val) if kalori_val else 1500.0
                target_karbo_gram = round((target_kalori_numeric * 0.50) / 4, 1)
                target_protein_gram = round((target_kalori_numeric * 0.20) / 4, 1)
                target_lemak_gram = round((target_kalori_numeric * 0.30) / 9, 1)
                # -------------------------------------------

                # PERBAIKAN: Query ini sekarang memprioritaskan makanan yang DISARANKAN untuk diet aktif si user
                query_makanan = """
                MATCH (d:Diet {nama: $nama_diet})-[rel:DISARANKAN]->(m:Makanan)
                RETURN 
                    coalesce(m.`Nama Makanan`, coalesce(m.Nama_Makanan, coalesce(m.nama, 'Menu Makanan'))) AS nama,
                    coalesce(m.`Kalori (kkal)`, coalesce(m.kalori, m.Kalori)) AS kalori,
                    coalesce(m.grade, '-') AS grade,
                    coalesce(m.`Protein (g)`, coalesce(m.Protein_g, m.protein)) AS protein,
                    coalesce(m.`Lemak (g)`, coalesce(m.Lemak_g, m.lemak)) AS lemak,
                    coalesce(m.`Karbohidrat (g)`, coalesce(m.Karbohidrat_g, m.karbohidrat)) AS karbohidrat,
                    coalesce(m.hot_link, coalesce(m.gambar, 'https://placehold.co/100x100?text=No+Image')) AS gambar
                """
                
                result_makanan = cypher_session.run(query_makanan, nama_diet=nama_diet_aktif)
                pool_menu = []
                
                for rec in result_makanan:
                    cal_float = bersihkan_ke_float(rec['kalori'])
                    if cal_float and cal_float < max_kalori:
                        prot = bersihkan_ke_float(rec['protein']) or 0.0
                        lem = bersihkan_ke_float(rec['lemak']) or 0.0
                        kar = bersihkan_ke_float(rec['karbohidrat']) or 0.0
                        
                        img_clean = str(rec["gambar"]).strip().replace('\r', '').replace('\n', '')
                        if not img_clean or img_clean == "None" or "http" not in img_clean:
                            img_clean = "https://placehold.co/100x100?text=No+Image"

                        pool_menu.append({
                            "nama": rec["nama"],
                            "kalori": int(cal_float),
                            "grade": rec["grade"],
                            "protein": f"{round(prot, 1)}g",
                            "lemak": f"{round(lem, 1)}g",
                            "karbohidrat": f"{round(kar, 1)}g",
                            "gambar": img_clean,
                            "image": img_clean,
                            "url_gambar": img_clean
                        })

                # Jika data diet kosong, gunakan fallback semua makanan
                if not pool_menu:
                    query_fallback = """
                    MATCH (m:Makanan)
                    RETURN 
                        coalesce(m.nama_makanan, 'Menu Makanan') AS nama,
                        coalesce(m.kalori, 0) AS kalori,
                        coalesce(m.grade, '-') AS grade,
                        coalesce(m.protein, 0) AS protein,
                        coalesce(m.lemak, 0) AS lemak,
                        coalesce(m.karbohidrat, 0) AS karbohidrat,
                        coalesce(m.gambar, 'https://placehold.co/100x100?text=No+Image') AS gambar
                    """
                    res_fb = cypher_session.run(query_fallback)
                    for rec in res_fb:
                        cal_fb = bersihkan_ke_float(rec['kalori']) or 0.0
                        if cal_fb < max_kalori:
                            pool_menu.append({
                                "nama": rec["nama"], "kalori": int(cal_fb), "grade": rec["grade"],
                                "protein": f"{rec['protein']}g", "lemak": f"{rec['lemak']}g", "karbohidrat": f"{rec['karbohidrat']}g",
                                "gambar": rec["gambar"], "image": rec["gambar"], "url_gambar": rec["gambar"]
                            })

                menu_data = random.sample(pool_menu, min(len(pool_menu), 3)) if pool_menu else []

                return jsonify({
                    "status": "sukses",
                    "bmi": bmi_val,
                    "tdee": tdee_val,
                    "kalori": kalori_val,
                    "target_karbo_gram": target_karbo_gram,     
                    "target_protein_gram": target_protein_gram, 
                    "target_lemak_gram": target_lemak_gram,     
                    "status_risiko": status_val,
                    "pantangan": pantangan_val, 
                    "daftar_menu_neo4j": menu_data
                }), 200
            else:
                return jsonify({
                    "status": "sukses", "bmi": "-", "tdee": "-", "kalori": "-",
                    "target_karbo_gram": 0, "target_protein_gram": 0, "target_lemak_gram": 0,
                    "status_risiko": "-", "pantangan": [], "daftar_menu_neo4j": []
                }), 200
                
    except Exception as e:
        print("Error API get_health_data:", e)
        return jsonify({"status": "error", "pesan": str(e)}), 500
# ========================================================
# api get rekomendasi makanan
# ========================================================
# ========================================================
# api get rekomendasi makanan (SOPHISTICATED RECONNECT VERSION)
# ========================================================
@app.route('/api/get_rekomendasi', methods=['POST'])
def get_food_recommendations():
    data = request.json or {}  # Mencegah NoneType error jika payload kosong
    email = data.get('email')
    # Ambil frekuensi dengan aman, pastikan dikonversi ke string
    frekuensi = str(data.get('frekuensi') or '3')

    if not email:
        return jsonify({"success": False, "error": "Email tidak disertakan", "foods": []}), 400

    try:
        # 💡 PERBAIKAN KRISIAL: Paksa verifikasi koneksi Neo4j.
        # Jika koneksi 'defunct/expired', baris ini akan otomatis menyembuhkannya.
        try:
            driver.verify_connectivity()
        except Exception as conn_err:
            print(f"⚠️ Mencoba menghubungkan kembali Neo4j karena: {str(conn_err)}")
            try:
                driver.close()
            except:
                pass

        rekomendasi_final = []
        
        with driver.session() as cypher_session:
            # 1. AMBIL DATA KESEHATAN TERBARU & PROFIL USER
            query_user_diet = """
            MATCH (u:User {email: $email})
            OPTIONAL MATCH (u)-[r:MENJALANI_DIET]->(d:Diet)
            OPTIONAL MATCH (u)-[:MEMILIKI_PROFIL]->(k:ProfilKesehatan)
            RETURN d.nama AS nama_diet, 
                   coalesce(r.target_kalori_harian, coalesce(k.target_kalori, 1800)) AS target_kalori,
                   coalesce(k.pantangan, []) AS list_pantangan,
                   coalesce(k.gula_darah, 120) AS gula_darah,  
                   coalesce(k.status_risiko, "Normal") AS status_risiko
            """
            res_user = cypher_session.run(query_user_diet, email=email)
            record_user = res_user.single()
            
            # Berikan nilai default yang aman jika user belum memiliki profil kesehatan lengkap
            nama_diet_aktif = "Diet Rendah Karbohidrat"
            target_kalori = 1800.0
            daftar_pantangan = []
            gula_darah = 120.0
            status_risiko = "Normal"
            
            if record_user:
                # ⚠️ Gunakan .get() agar kebal dari KeyError/NoneType jika field kosong
                if record_user.get("nama_diet"):
                    nama_diet_aktif = record_user["nama_diet"]
                
                # Gunakan try-except lokal untuk mengamankan fungsi eksternal bersihkan_ke_float
                try:
                    raw_kalori = record_user.get("target_kalori")
                    target_kalori = float(bersihkan_ke_float(raw_kalori)) if raw_kalori else 1800.0
                except:
                    target_kalori = 1800.0
                    
                if record_user.get("list_pantangan"):
                    daftar_pantangan = [str(p).lower().strip() for p in record_user["list_pantangan"] if p]
                
                try:
                    raw_gula = record_user.get("gula_darah")
                    gula_darah = float(bersihkan_ke_float(raw_gula)) if raw_gula else 120.0
                except:
                    gula_darah = 120.0
                    
                if record_user.get("status_risiko"):
                    status_risiko = str(record_user["status_risiko"])

            if target_kalori < 1200.0:
                target_kalori = 1200.0

            # 2. DYNAMIC MACRO ALLOCATION
            if gula_darah >= 140 or status_risiko in ["Prediabetes", "Diabetes"]:
                rasio_karbo = 0.35
                rasio_protein = 0.25
                rasio_lemak = 0.40
                tips_kondisi = "Gula darah Anda terpantau tinggi/risiko prediabetes. Karbohidrat dibatasi ketat, utamakan serat and protein tinggi."
            else:
                rasio_karbo = 0.45
                rasio_protein = 0.20
                rasio_lemak = 0.35
                tips_kondisi = "Gula darah Anda dalam batas aman. Pertahankan pola makan gizi seimbang."

            # --- HITUNG TARGET MAKRO ---
            target_karbo_gram = round((target_kalori * rasio_karbo) / 4, 1)
            target_protein_gram = round((target_kalori * rasio_protein) / 4, 1)
            target_lemak_gram = round((target_kalori * rasio_lemak) / 9, 1)

            # 3. ALOKASI WAKTU MAKAN RESMI 
            if "2" in frekuensi:
                alokasi = {
                    "Makan Siang": target_kalori * 0.45,
                    "Makan Malam": target_kalori * 0.45,
                    "Camilan Sore": target_kalori * 0.10
                }
                waktu_list = ["Makan Siang", "Makan Malam", "Camilan Sore"]
            else:
                alokasi = {
                    "Sarapan Pagi": target_kalori * 0.25,
                    "Makan Siang": target_kalori * 0.35,
                    "Makan Malam": target_kalori * 0.30,
                    "Camilan Sore": target_kalori * 0.10
                }
                waktu_list = ["Sarapan Pagi", "Makan Siang", "Makan Malam", "Camilan Sore"]

            # 4. AMBIL POOL DATA MAKANAN DARI NEO4J
            query_pool = """
            MATCH (d:Diet {nama: $nama_diet})-[rel:DISARANKAN]->(m:Makanan)
            OPTIONAL MATCH (m)-[:TERMASUK_JENIS]->(c:Category)
            RETURN 
                coalesce(m.nama_makanan, '-') AS nama, 
                coalesce(m.kalori, 0) AS kalori, 
                coalesce(m.grade, '-') AS grade,
                coalesce(m.protein, 0) AS protein,
                coalesce(m.karbohidrat, 0) AS karbohidrat,
                coalesce(m.lemak, 0) AS lemak,
                coalesce(m.hot_link, coalesce(m.gambar, 'https://placehold.co/100x100?text=No+Image')) AS gambar,
                coalesce(c.name, coalesce(m.kategori, 'Masakan')) AS kategori_neo4j
            """
            result_pool = cypher_session.run(query_pool, nama_diet=nama_diet_aktif)
            
            pool_makanan = []
            for record in result_pool:
                raw_dict = dict(record)
                try:
                    cal_val = bersihkan_ke_float(raw_dict["kalori"])
                    if cal_val is not None and cal_val > 0:
                        raw_dict["kalori_clean"] = cal_val
                        pool_makanan.append(raw_dict)
                except:
                    continue

            # Fallback jika diet spesifik kosong
            if not pool_makanan:
                query_fallback = """
                MATCH (m:Makanan)
                OPTIONAL MATCH (m)-[:TERMASUK_JENIS]->(c:Category)
                RETURN 
                    coalesce(m.nama_makanan, '-') AS nama, coalesce(m.kalori, 0) AS kalori, 
                    coalesce(m.grade, '-') AS grade, coalesce(m.protein, 0) AS protein,
                    coalesce(m.karbohidrat, 0) AS karbohidrat, coalesce(m.lemak, 0) AS lemak,
                    coalesce(m.hot_link, coalesce(m.gambar, 'https://placehold.co/100x100?text=No+Image')) AS gambar,
                    coalesce(c.name, 'Masakan') AS kategori_neo4j
                """
                res_fallback = cypher_session.run(query_fallback)
                for record in res_fallback:
                    raw_dict = dict(record)
                    try:
                        cal_val = bersihkan_ke_float(raw_dict["kalori"])
                        if cal_val is not None and cal_val > 0:
                            raw_dict["kalori_clean"] = cal_val
                            pool_makanan.append(raw_dict)
                    except:
                        continue

            # 5. PROSES FILTERING DAN PEMILIHAN MENU
            for waktu in waktu_list:
                target_porsi = alokasi[waktu]
                
                if "Camilan" in waktu or "Snack" in waktu:
                    kandidat = [m for m in pool_makanan if str(m.get("kategori_neo4j", "")).lower() in ["snack", "buah"]]
                else:
                    kandidat = [m for m in pool_makanan if str(m.get("kategori_neo4j", "")).lower() in ["masakan", "lauk"]]
                
                if not kandidat:
                    kandidat = list(pool_makanan)

                nama_diet_lc = nama_diet_aktif.lower()
                kandidat_diet_ketat = []
                
                for m in kandidat:
                    # Ambil nilai awal untuk validasi diet
                    try:
                        karbo = float(bersihkan_ke_float(m.get("karbohidrat")) or 0.0)
                        lemak = float(bersihkan_ke_float(m.get("lemak")) or 0.0)
                        protein = float(bersihkan_ke_float(m.get("protein")) or 0.0)
                    except:
                        karbo, lemak, protein = 0.0, 0.0, 0.0
                        
                    nama_makanan_lc = str(m.get("nama", "")).lower()
                    
                    if "rendah karbohidrat" in nama_diet_lc or "keto" in nama_diet_lc:
                        if "camilan" in waktu.lower() and karbo > 15: continue
                        if "camilan" not in waktu.lower() and karbo > 35: continue
                    elif "rendah lemak" in nama_diet_lc or "dash" in nama_diet_lc:
                        if lemak > 10: continue
                        if "dash" in nama_diet_lc and "asin" in nama_makanan_lc: continue
                    elif "tinggi protein" in nama_diet_lc:
                        if "camilan" not in waktu.lower() and protein < 15: continue
                    elif "vegan" in nama_diet_lc:
                        unsur_hewani = ["ayam", "daging", "sapi", "kambing", "telur", "ikan", "udang", "cumi", "susu", "keju"]
                        if any(hewani in nama_makanan_lc for hewani in unsur_hewani): continue
                    elif "rendah purin" in nama_diet_lc:
                        unsur_purin = ["jeroan", "kerang", "kepiting", "udang", "emping", "melinjo", "sarden"]
                        if any(purin in nama_makanan_lc for purin in unsur_purin): continue

                    kandidat_diet_ketat.append(m)
                
                if kandidat_diet_ketat:
                    kandidat = kandidat_diet_ketat

                if daftar_pantangan:
                    kamus_perluasan = {
                        "seafood": ["seafood", "ikan", "udang", "cumi", "kepiting", "kerang", "lobster", "gurita"],
                        "daging merah": ["daging merah", "kambing", "sapi", "kerbau", "domba", "rendang"],
                        "susu & olahan": ["susu", "keju", "yoghurt", "butter", "mentega"],
                        "manis / gula tinggi": ["manis", "gula", "sirup", "kue", "soda", "boba"]
                    }
                    
                    kata_blokir_final = set()
                    for p in daftar_pantangan:
                        p_lower = p.lower().strip()
                        kata_blokir_final.add(p_lower)
                        if p_lower in kamus_perluasan:
                            for turunan in kamus_perluasan[p_lower]:
                                kata_blokir_final.add(turunan)

                    kandidat_lolos_pantangan = []
                    for m in kandidat:
                        nama_makanan_lc = str(m.get("nama", "")).lower()
                        kat_makanan_lc = str(m.get("kategori_neo4j", "")).lower()
                        
                        terkena_pantangan = False
                        for kata in kata_blokir_final:
                            if (kata in nama_makanan_lc) or (kata in kat_makanan_lc):
                                  terkena_pantangan = True
                                  break
                        
                        if not terkena_pantangan:
                            kandidat_lolos_pantangan.append(m)
                    
                    kandidat = kandidat_lolos_pantangan

                kandidat_kalori = [
                    m for m in kandidat
                    if (target_porsi - 100) <= m.get("kalori_clean", 0) <= (target_porsi + 100)
                ]

                if not kandidat_kalori and kandidat:
                    kandidat_kalori = sorted(kandidat, key=lambda x: abs(x.get("kalori_clean", 0) - target_porsi))[:5]

                if kandidat_kalori:
                    kandidat = kandidat_kalori

                if not kandidat:
                    kandidat = [{"nama": "Menu Sehat Custom", "kalori_clean": target_porsi, "karbohidrat": 20, "protein": 15, "lemak": 10, "grade": "A", "gambar": "https://placehold.co/100x100?text=Menu+Sehat", "kategori_neo4j": "Masakan"}]

                makanan_terpilled = random.choice(kandidat)
                
                kalori_clean_val = makanan_terpilled.get("kalori_clean")
                kalori_bersih = int(kalori_clean_val if kalori_clean_val is not None else target_porsi)
                
                # BLOK TRY-EXCEPT UNTUK PARSING NUTRISI DIPISAH MANDIRI AGAR BEBAS ERROR
                try:
                    raw_karbo = makanan_terpilled.get("karbohidrat")
                    carb_clean = float(bersihkan_ke_float(raw_karbo)) if raw_karbo is not None else 0.0
                except:
                    carb_clean = 0.0

                try:
                    raw_protein = makanan_terpilled.get("protein")
                    prot_clean = float(bersihkan_ke_float(raw_protein)) if raw_protein is not None else 0.0
                except:
                    prot_clean = 0.0

                try:
                    raw_lemak = makanan_terpilled.get("lemak")
                    lemak_clean = float(bersihkan_ke_float(raw_lemak)) if raw_lemak is not None else 0.0
                except:
                    lemak_clean = 0.0
                    
                grade_val = str(makanan_terpilled.get("grade", "A")).replace('"', '')

                tips_dinamis = (
                    f"Rekomendasi {nama_diet_aktif}. Menu Grade {grade_val}. "
                    f"Nutrisi: Karbo {int(carb_clean)}g, Protein {int(prot_clean)}g, Lemak {int(lemak_clean)}g. "
                    f"Catatan: {tips_kondisi}"
                )

                link_gambar = str(makanan_terpilled.get("gambar", "")).strip().replace('"', '')

                rekomendasi_final.append({
                    "waktu_makan": waktu,
                    "nama_makanan": str(makanan_terpilled.get("nama", "Menu Sehat")).replace('"', ''),
                    "porsi": "1 Porsi Ideal",
                    "kalori": kalori_bersih,
                    "karbohidrat": carb_clean,   
                    "protein": prot_clean,     
                    "lemak": lemak_clean,       
                    "tips": tips_dinamis,
                    "gambar": link_gambar,
                    "kategori": makanan_terpilled.get("kategori_neo4j", "Masakan")
                })
                
                pool_makanan = [f for f in pool_makanan if f.get("nama") != makanan_terpilled.get("nama")]

        return jsonify({
            "success": True,
            "foods": rekomendasi_final,
            "daftar_menu_neo4j": rekomendasi_final,
            "info_kesehatan": {
                "gula_darah_terakhir": gula_darah,
                "status_risiko": status_risiko
            },
            "target_karbo_gram": target_karbo_gram,    
            "target_protein_gram": target_protein_gram,
            "target_lemak_gram": target_lemak_gram,
            "total_target_kalori": target_kalori      
        }), 200
                
    except Exception as e:
        import traceback
        print("🔴 LOG ERROR INTERNAL REKOMENDASI DETIL:")
        traceback.print_exc()  # Menampilkan letak baris eror sesungguhnya di terminal
        return jsonify({"success": False, "error": str(e), "foods": [], "daftar_menu_neo4j": []}), 500


# ========================================================
# 1. API UPDATE DATA KESEHATAN DARI BOT RASA
# ========================================================
@app.route('/api/update-health', methods=['POST'])
def update_health():
    data = request.json
    if not data:
        return jsonify({"status": "gagal", "pesan": "Payload JSON kosong"}), 400
        
    email = data.get('email')
    if not email:
        return jsonify({"status": "gagal", "pesan": "Sesi pengguna habis atau email kosong"}), 400

    try:
        berat = float(data.get('berat_badan', 0))
        tinggi = float(data.get('tinggi_badan', 0))
        usia = int(data.get('usia', 0))
        gender = str(data.get('gender', 'wanita')).strip().lower()
        tingkat_aktivitas = str(data.get('aktivitas_fisik', 'sedentary')).strip().lower()
        pantangan = data.get('pantangan', [])
    except (ValueError, TypeError):
        return jsonify({"status": "gagal", "pesan": "Format angka berat/tinggi/usia tidak valid"}), 400

    # 1. HITUNG BMR DINAMIS (Mifflin-St Jeor) Berdasarkan Gender
    if gender in ['pria', 'laki-laki', 'male', 'l']:
        bmr = (10 * berat) + (6.25 * tinggi) - (5 * usia) + 5
    else: # Wanita
        bmr = (10 * berat) + (6.25 * tinggi) - (5 * usia) - 161

    # 2. HITUNG TDEE BERDASARKAN TINGKAT AKTIVITAS
    faktor_aktivitas = {
        'sedentary': 1.2,
        'ringan': 1.375,
        'sedang': 1.55,
        'berat': 1.725
    }
    faktor = faktor_aktivitas.get(tingkat_aktivitas, 1.2)
    tdee = round(bmr * faktor)
    target_kalori = tdee - 300 # Menyesuaikan logika defisit kalori Anda awal

    # 3. HITUNG BMI & STATUS RISIKO
    tinggi_meter = tinggi / 100.0
    bmi = round(berat / (tinggi_meter ** 2), 1) if tinggi_meter > 0 else 0.0
    status_risiko = "Risiko Tinggi Prediabetes" if bmi >= 25.0 else "Risiko Sedang"

    # 4. QUERY NEO4J: Tembak ke User (agar Jurnal aman) & ProfilKesehatan (agar Dashboard aman)
    # CONTOH QUERY YANG BENAR DI PYTHON:
    query_simpan = """
    MATCH (u:User {email: $email}) // 1. Cari dulu berdasarkan emailnya saja (pasti ketemu 1 node)

    // 2. Baru masukkan atau update datanya menggunakan SET
    SET u.berat_badan = $berat,
        u.tinggi_badan = $tinggi,
        u.gender = $gender,
        u.usia = $usia
        
    // 3. Hubungkan ke node profil kesehatan
    MERGE (u)-[:MEMILIKI_PROFIL]->(k:ProfilKesehatan)
    SET k.bmi = $bmi,
        k.tdee = $tdee
    RETURN u, k
    """

    try:
        with driver.session() as cypher_session:
            cypher_session.run(
                query_simpan,
                email=email,
                berat=berat,
                tinggi=tinggi,
                gender=gender,
                usia=usia,
                bmi=bmi,
                tdee=tdee,
                target_kalori=target_kalori,
                status_risiko=status_risiko,
                pantangan=pantangan
            )
            return jsonify({"status": "sukses", "pesan": "Data kesehatan berhasil disimpan dan disinkronkan!"}), 200
    except Exception as e:
        print("🔴 ERROR SAVING HEALTH DATA:", e)
        return jsonify({"status": "error", "pesan": "Gagal menyimpan data ke database internal."}), 500


# ==========================================
# 2. API REGISTER (DENGAN HASH PASSWORD)
# ==========================================
import datetime

@app.route('/api/register', methods=['POST'])
def register():
    data = request.json
    if not data:
        return jsonify({"status": "gagal", "pesan": "Data kosong"}), 400

    username = data.get('username', '').strip()
    email = data.get('email', '').strip()
    password = data.get('password')

    if not username or not email or not password:
        return jsonify({"status": "gagal", "pesan": "Semua field harus diisi!"}), 400

    from werkzeug.security import generate_password_hash
    hashed_password = generate_password_hash(password)
    tanggal_sekarang = datetime.date.today().isoformat()

    try:
        with driver.session() as cypher_session:
            # 1. Cek secara eksplisit apakah email sudah ada di database
            check_query = "MATCH (u:User {email: $email}) RETURN u.email AS email"
            existing_user = cypher_session.run(check_query, email=email).single()
            
            if existing_user:
                return jsonify({"status": "gagal", "pesan": "Email ini sudah terdaftar!"}), 400

            # 2. Jika email belum terdaftar, buat node baru menggunakan CREATE (lebih aman untuk registrasi baru)
            create_query = """
            CREATE (u:User {
                username: $username,
                email: $email,
                password: $password,
                tanggal_daftar: $tanggal
            })
            RETURN u
            """
            cypher_session.run(
                create_query, 
                email=email, 
                username=username, 
                password=hashed_password, 
                tanggal=tanggal_sekarang
            )
            
            return jsonify({"status": "sukses", "pesan": "Registrasi Berhasil! Silakan Login."}), 201

    except Exception as e:
        print(f"🔴 ERROR REGISTRASI NEO4J ASLI: {e}") # Memunculkan error asli di terminal Flask
        return jsonify({"status": "error", "pesan": f"Gagal koneksi database: {str(e)}"}), 500


# ==========================================
# 3. API LOGIN (DENGAN VALIDASI HASH PASSWORD)
# ==========================================
@app.route('/api/login', methods=['POST'])
def login():
    data = request.json
    if not data:
        return jsonify({"status": "gagal", "pesan": "Data kosong"}), 400

    email = data.get('email', '').strip()
    password = data.get('password')

    query = """
    MATCH (u:User {email: $email})
    RETURN u.username AS username, u.email AS email, u.password AS password
    """

    try:
        with driver.session() as cypher_session:
            result = cypher_session.run(query, email=email)
            record = result.single()

            if record and check_password_hash(record["password"], password):
                session['userId'] = record["email"]
                session['username'] = record["username"]

                return jsonify({
                    "status": "sukses",
                    "userId": record["email"], 
                    "username": record["username"]
                }), 200
            else:
                return jsonify({"status": "gagal", "pesan": "Email atau Password salah!"}), 401
    except Exception as e:
        return jsonify({"status": "error", "pesan": str(e)}), 500


# ==========================================
# 4. API GET PROGRAM DIET (DENGAN DATA KESEHATAN PERSONAL USER)
# ==========================================
@app.route('/api/get_program_diet', methods=['GET'])
def get_program_diet():
    user_email = session.get('userId') 
    if not user_email:
        return jsonify({"success": False, "message": "User belum login"}), 401
    
    try:
        with driver.session() as session_neo4j:
            # 1. Pengecekan status program diet aktif milik user
            check_active = """
            MATCH (u:User {email: $email})-[r:MENJALANI_DIET]->(d:Diet)
            WITH r, d, date() AS hari_ini, date(r.tanggal_mulai) AS tgl_mulai, toInteger(r.durasi) AS minggu
            WITH d, (minggu * 7) - duration.inDays(tgl_mulai, hari_ini).days AS sisa
            RETURN d.nama AS nama, sisa
            """
            active_res = session_neo4j.run(check_active, email=user_email).single()
            
            sudah_ada_diet = False
            sisa_hari_aktif = 0
            nama_diet_aktif = ""
            
            if active_res and active_res["sisa"] is not None:
                if active_res["sisa"] > 0:
                    sudah_ada_diet = True
                    sisa_hari_aktif = active_res["sisa"]
                    nama_diet_aktif = active_res["nama"]

            # 2. Mengambil seluruh katalog data rekomendasi diet
            # Catatan: Variabel query utama disesuaikan agar dibaca oleh session_neo4j.run di bawah
            query = """
            MATCH (d:Diet)
            OPTIONAL MATCH (u:User {email: $email})
            RETURN d.nama AS nama, 
                   d.deskripsi AS deskripsi,
                   u.target_kalori AS kalori_user,
                   u.status_risiko AS status_user,
                   u.pantangan_makanan AS pantangan_user
            """
            results = session_neo4j.run(query, email=user_email)
            
            diet_list = []
            kalori_personal = None
            status_risiko = "Normal"
            pantangan_list = []
            
            for record in results:
                nama_diet = record["nama"]
                deskripsi_mentah = record["deskripsi"] if record["deskripsi"] else ""
                deskripsi_bersih = html.unescape(deskripsi_mentah)
                
                if record["kalori_user"] is not None:
                    kalori_personal = int(bersihkan_ke_float(record["kalori_user"]))
                    if kalori_personal < 1200:
                        kalori_personal = 1200
                if record["status_user"] is not None:
                    status_risiko = str(record["status_user"]).strip()
                if record["pantangan_user"] is not None:
                    pantangan_list = record["pantangan_user"]

                diet_list.append({
                    "nama": nama_diet,
                    "deskripsi": deskripsi_bersih
                })
                
        return jsonify({
            "success": True, 
            "data": diet_list,
            "user_kalori": kalori_personal,
            "status_risiko": status_risiko,
            "pantangan": pantangan_list,
            "sudah_ada_diet_aktif": sudah_ada_diet,
            "nama_diet_aktif": nama_diet_aktif,
            "sisa_hari_aktif": sisa_hari_aktif
        }), 200
        
    except Exception as e:
        print("🔴 LOG ERROR GET DIET:", e)
        return jsonify({"success": False, "message": str(e)}), 500


# =====================================================================
# 5. API SIMPAN PILIHAN PROGRAM DIET USER (VERSI PERSONALISASI KALORI & SKRINING BMI)
# =====================================================================
@app.route('/api/pilih_program_diet', methods=['POST'])
def pilih_program_diet():
    user_email = session.get('userId')
    if not user_email:
        return jsonify({"success": False, "message": "User belum login"}), 401
        
    data = request.json
    nama_diet_baru = data.get('nama_diet')
    durasi_baru = data.get('durasi', "4 Minggu") # Default jika kosong
    
    try:
        with driver.session() as session_neo4j:
            # -----------------------------------------------------------------
            # STEP 1: VALIDASI PAKAR - CEK APAKAH USER UNDERWEIGHT (BMI < 18.5)
            # -----------------------------------------------------------------
            query_cek_fisik = """
            MATCH (u:User {email: $email})-[r:HAS_PROFILE]->(p:ProfilKesehatan)
            RETURN p.berat AS berat, p.tinggi AS tinggi
            ORDER BY p.tanggal_perbaruan DESC LIMIT 1
            """
            # Catatan: Sesuaikan nama relasi jika di DB Anda u langsung nyambung ke p 
            # atau ganti dengan MATCH (p:ProfilKesehatan {userId: $email}) jika tipenya node lepasan.
            res_fisik = session_neo4j.run(query_cek_fisik, email=user_email).single()
            
            if res_fisik and res_fisik["berat"] and res_fisik["tinggi"]:
                berat = float(res_fisik["berat"])
                tinggi_m = float(res_fisik["tinggi"]) / 100 # Konversi cm ke meter
                
                # Rumus Medis Perhitungan BMI
                bmi = berat / (tinggi_m ** 2)
                
                if bmi < 18.5:
                    return jsonify({
                        "success": False, 
                        "block_diet": True,
                        "message": f"⚠️ **Akses Ditolak oleh Sistem Pakar:** Skor BMI Anda saat ini adalah {round(bmi, 1)} (Underweight / Berat Badan Kurang). Anda tidak diperbolehkan mengambil program pembatasan diet saat ini demi menjaga stabilitas nutrisi tubuh. Fokus Anda saat ini disarankan pada pemulihan berat badan ideal."
                    }), 400

            # -----------------------------------------------------------------
            # STEP 2: PENGECEKAN PROGRAM DIET YANG SEDANG AKTIF
            # -----------------------------------------------------------------
            query_cek_aktif = """
            MATCH (u:User {email: $email})-[r:MENJALANI_DIET]->(d:Diet)
            RETURN r.tanggal_mulai AS tanggal_mulai, r.durasi AS durasi_str, d.nama AS nama, d.name AS name
            """
            active_res = session_neo4j.run(query_cek_aktif, email=user_email).single()
            
            sudah_ada_diet = False
            sisa_hari_aktif = 0
            
            if active_res:
                tgl_mulai_neo = active_res["tanggal_mulai"]
                durasi_str = active_res["durasi_str"]
                nama_diet_aktif = active_res["nama"] if active_res["nama"] else active_res["name"]
                
                try:
                    minggu = int(''.join(filter(str.isdigit, str(durasi_str))))
                except:
                    minggu = 4
                
                total_hari_program = minggu * 7
                
                from datetime import datetime, date
                if tgl_mulai_neo:
                    if isinstance(tgl_mulai_neo, str):
                        tgl_mulai_dt = datetime.strptime(tgl_mulai_neo, "%Y-%m-%d").date()
                    else:
                        tgl_mulai_dt = date(tgl_mulai_neo.year, tgl_mulai_neo.month, tgl_mulai_neo.day)
                        
                    hari_ini = date.today()
                    hari_berjalan = (hari_ini - tgl_mulai_dt).days
                    sisa_hari_aktif = total_hari_program - hari_berjalan
                    
                    if sisa_hari_aktif > 0:
                        sudah_ada_diet = True

            if sudah_ada_diet:
                return jsonify({
                    "success": False, 
                    "message": f"Anda tidak bisa memilih program baru karena sedang aktif menjalankan program {nama_diet_aktif}. Sisa {sisa_hari_aktif} hari lagi."
                }), 400

            # -----------------------------------------------------------------
            # STEP 3: PROSES BERSIHKAN DIET LAMA DAN SIMPAN PROGRAM BARU
            # -----------------------------------------------------------------
            query_hapus_lama = """
            MATCH (u:User {email: $email})-[r:MENJALANI_DIET]->(:Diet)
            DELETE r
            """
            session_neo4j.run(query_hapus_lama, email=user_email)
            
            target_kalori_baru = data.get('target_kalori', 2000)
            
            from datetime import date
            tanggal_sekarang_str = date.today().isoformat() 

            query_buat_baru = """
            MATCH (u:User {email: $email}), (d:Diet)
            WHERE d.nama = $nama_diet OR d.name = $nama_diet
            CREATE (u)-[r:MENJALANI_DIET {
                tanggal_mulai: $tanggal_mulai, 
                durasi: $durasi,
                target_kalori_harian: $target_kalori,
                status: 'aktif'
            }]->(d)
            RETURN d.nama AS nama, d.name AS name
            """
            session_neo4j.run(
                query_buat_baru, 
                email=user_email, 
                nama_diet=nama_diet_baru, 
                durasi=durasi_baru,
                tanggal_mulai=tanggal_sekarang_str,
                target_kalori=target_kalori_baru
            )
            
            return jsonify({
                "success": True, 
                "message": f"Berhasil mendaftar ke program {nama_diet_baru}!"
            }), 200
            
    except Exception as e:
        print("🔴 LOG ERROR PILIH DIET:", e)
        return jsonify({"success": False, "message": str(e)}), 500

# ==========================================
# API UNTUK MENGAMBIL DIET AKTIF USER DI HOME (DENGAN AKUMULASI NUTRISI HARIAN)
# ==========================================

@app.route('/api/chat', methods=['POST'])
def proxy_to_rasa():
    try:
        # 1. Ambil data pesan dari JavaScript
        data = request.get_json(force=True)
        
        user_message = data.get('message', '')
        sender_id = data.get('sender', 'user')

        # 2. Format ulang data sesuai standar yang diminta Rasa REST Webhook
        rasa_payload = {
            "sender": str(sender_id),
            "message": str(user_message)
        }

        # 3. Kirim ke server Rasa di port 5006
        rasa_response = requests.post(
            "http://127.0.0.1:5006/webhooks/rest/webhook", 
            json=rasa_payload,
            timeout=100
        )
        
        # 4. Kembalikan balasan Rasa ke Frontend HP
        return jsonify(rasa_response.json())
        
    except Exception as e:
        print(f"--> ERROR PROXY RASA: {e}")
        return jsonify([{"text": f"Terjadi kesalahan internal Flask: {str(e)}"}]), 500


@app.route('/api/get_diet_aktif', methods=['GET', 'POST'])
def get_diet_aktif():
    user_email = session.get('userId') 
    if not user_email:
        return jsonify({"success": False, "message": "User belum login"}), 401
    
    try:
        with driver.session() as session_neo4j:
            query_diet = """
            MATCH (u:User {email: $email})-[r:MENJALANI_DIET]->(d:Diet)
            RETURN d.nama AS nama_diet, 
                   r.durasi AS durasi, 
                   r.tanggal_mulai AS tanggal_mulai, 
                   r.target_kalori_harian AS target_kalori
            """
            result_diet = session_neo4j.run(query_diet, email=user_email).single()
            
            if result_diet:
                cal_aktif = result_diet["target_kalori"] if result_diet["target_kalori"] else 2000
                if cal_aktif < 1200:
                    cal_aktif = 1200
                
                # 🟢 HITUNG TOTAL HARI DAN HARI BERJALAN DI PYTHON
                durasi_str = result_diet["durasi"]
                try:
                    minggu = int(''.join(filter(str.isdigit, str(durasi_str))))
                except:
                    minggu = 4
                total_hari_diet = minggu * 7
                
                from datetime import datetime, date
                tgl_mulai_neo = result_diet["tanggal_mulai"]
                if isinstance(tgl_mulai_neo, str):
                    tgl_mulai_dt = datetime.strptime(tgl_mulai_neo, "%Y-%m-%d").date()
                else:
                    tgl_mulai_dt = date(tgl_mulai_neo.year, tgl_mulai_neo.month, tgl_mulai_neo.day)
                
                hari_ini = date.today()
                # Hari pertama dihitung sebagai hari ke-1
                hari_berjalan = (hari_ini - tgl_mulai_dt).days + 1
                if hari_berjalan < 1: hari_berjalan = 1
                if hari_berjalan > total_hari_diet: hari_berjalan = total_hari_diet

                # Ambil data progres nutrisi harian
                hari_ini_str = hari_ini.isoformat()
                query_progress = """
                MATCH (u:User {email: $email})-[r]->(p)
                WHERE p.tanggal = $tanggal_hari_ini
                RETURN SUM(p.totalKarbohidratGram) AS karbo, 
                       SUM(p.totalProteinGram) AS protein, 
                       SUM(p.totalLemakGram) AS lemak,
                       SUM(p.totalKaloriMasuk) AS kalori_masuk
                """
                res_progress = session_neo4j.run(query_progress, email=user_email, tanggal_hari_ini=hari_ini_str).single()
                
                karbo_hari_ini = res_progress["karbo"] if res_progress and res_progress["karbo"] else 0
                protein_hari_ini = res_progress["protein"] if res_progress and res_progress["protein"] else 0
                lemak_hari_ini = res_progress["lemak"] if res_progress and res_progress["lemak"] else 0
                kalori_masuk = res_progress["kalori_masuk"] if res_progress and res_progress["kalori_masuk"] else 0
                
                return jsonify({
                    "success": True,
                    "ada_diet": True,
                    "data": {
                        "nama_diet": result_diet["nama_diet"],
                        "durasi": result_diet["durasi"],
                        "tanggal_mulai": str(result_diet["tanggal_mulai"]),
                        "target_kalori": cal_aktif,
                        "total_karbo": round(karbo_hari_ini, 1),
                        "total_protein": round(protein_hari_ini, 1),
                        "total_lemak": round(lemak_hari_ini, 1),
                        "total_kalori_masuk": round(kalori_masuk, 0),
                        # Kirim data hari baru ke frontend:
                        "hari_berjalan": hari_berjalan,
                        "total_hari_diet": total_hari_diet
                    }
                }), 200
            else:
                return jsonify({"success": True, "ada_diet": False}), 200
                
    except Exception as e:
        print("🔴 LOG ERROR GET DIET AKTIF:", e)
        return jsonify({"success": False, "message": str(e)}), 500


# ==============
# progress diet
# =============
# ==========================================
# 1. API GET DATA HISTORY (UNTUK GRAFIK)
# ==========================================
@app.route('/api/get_history_diet', methods=['POST'])
def get_history_diet():
    data = request.get_json() or {}
    user_email = data.get('email') or session.get('userId')
    
    if not user_email:
        return jsonify({"success": False, "message": "User belum login"}), 401
        
    try:
        with driver.session() as session_neo4j:
            # 1. Ambil Target Kalori Biasa
            query_target = """
            MATCH (u:User {email: $email})-[r:MENJALANI_DIET]->(d:Diet)
            RETURN r.target_kalori_harian AS target_kalori
            """
            res_target = session_neo4j.run(query_target, email=user_email).single()
            target_kalori = res_target["target_kalori"] if res_target and res_target["target_kalori"] else 2000
            
            # 2. Ambil Semua Node Jurnal Mentah
            query_history = """
            MATCH (u:User {email: $email})-[r]->(p:JurnalHarian)
            WHERE p.tanggal IS NOT NULL
            RETURN p.tanggal AS tanggal,
                   p.totalKaloriMasuk AS kalori_masuk,
                   p.totalKaloriTerbakar AS kalori_terbakar,
                   p.totalKarbohidratGram AS karbo,
                   p.totalProteinGram AS protein,
                   p.totalLemakGram AS lemak,
                   p.sarapan AS sarapan,
                   p.makan_siang AS makan_siang,
                   p.makan_malam AS makan_malam,
                   p.camilan AS camilan,
                   p.aktivitas AS aktivitas,
                   p.subtipe_aktivitas AS subtipe_aktivitas,
                   p.durasi_menit AS durasi_menit,
                   p.nilaiMets AS nilai_mets
            ORDER BY tanggal DESC
            """
            
            result = session_neo4j.run(query_history, email=user_email)
            
            # Wadah penampung grouping berdasarkan tanggal
            grouped_data = {}
            
            for record in result:
                tgl = record["tanggal"]
                
                # Jika tanggal belum terdaftar di wadah, buat struktur defaultnya
                if tgl not in grouped_data:
                    grouped_data[tgl] = {
                        "tanggal": tgl,
                        "kalori_masuk": 0,
                        "kalori_terbakar": 0,
                        "karbo": 0,
                        "protein": 0,
                        "lemak": 0,
                        "sarapan_list": [],
                        "makan_siang_list": [],
                        "makan_malam_list": [],
                        "camilan_list": [],
                        "aktivitas_list": [],
                        "subtipe_aktivitas_list": [],
                        "durasi_menit": 0,
                        "nilaiMets": 0.0
                    }
                
                # Akumulasikan nilai angka numerik
                grouped_data[tgl]["kalori_masuk"] += record["kalori_masuk"] or 0
                grouped_data[tgl]["kalori_terbakar"] += record["kalori_terbakar"] or 0
                grouped_data[tgl]["karbo"] += record["karbo"] or 0
                grouped_data[tgl]["protein"] += record["protein"] or 0
                grouped_data[tgl]["lemak"] += record["lemak"] or 0
                grouped_data[tgl]["durasi_menit"] += record["durasi_menit"] or 0
                
                # Ambil nilai METs tertinggi yang dicapai hari itu
                if record["nilai_mets"] and record["nilai_mets"] > grouped_data[tgl]["nilaiMets"]:
                    grouped_data[tgl]["nilaiMets"] = record["nilai_mets"]
                
                # Kumpulkan teks makanan/aktivitas (hindari teks kosong atau "-")
                if record["sarapan"] and record["sarapan"] != "-": grouped_data[tgl]["sarapan_list"].append(record["sarapan"])
                if record["makan_siang"] and record["makan_siang"] != "-": grouped_data[tgl]["makan_siang_list"].append(record["makan_siang"])
                if record["makan_malam"] and record["makan_malam"] != "-": grouped_data[tgl]["makan_malam_list"].append(record["makan_malam"])
                if record["camilan"] and record["camilan"] != "-": grouped_data[tgl]["camilan_list"].append(record["camilan"])
                if record["aktivitas"] and record["aktivitas"] != "-": grouped_data[tgl]["aktivitas_list"].append(record["aktivitas"])
                if record["subtipe_aktivitas"] and record["subtipe_aktivitas"] != "Umum": grouped_data[tgl]["subtipe_aktivitas_list"].append(record["subtipe_aktivitas"])

            # Finalisasi penyusunan struktur data ke format list untuk dikirim ke UI
            history_list = []
            for tgl, item in grouped_data.items():
                
                # RUMUS UTAMA: Net Kalori = Masuk - Terbakar (Aktivitas terhitung di sini!)
                net_kalori = round(item["kalori_masuk"] - item["kalori_terbakar"], 0)
                
                history_list.append({
                    "tanggal": item["tanggal"],
                    "kalori_masuk": round(item["kalori_masuk"], 0),
                    "kalori_terbakar": round(item["kalori_terbakar"], 0),
                    "target_kalori": target_kalori,
                    
                    # Status surplus & selisih dihitung dari net_kalori (Sudah terpotong olahraga!)
                    "surplus": net_kalori > target_kalori,
                    "selisih": abs(int(net_kalori - target_kalori)),
                    "netCalories": int(net_kalori),
                    
                    "karbo": round(item["karbo"], 1),
                    "protein": round(item["protein"], 1),
                    "lemak": round(item["lemak"], 1),
                    
                    # Satukan list teks menjadi satu string dipisahkan koma
                    "sarapan": ", ".join(item["sarapan_list"]) if item["sarapan_list"] else "-",
                    "makan_siang": ", ".join(item["makan_siang_list"]) if item["makan_siang_list"] else "-",
                    "makan_malam": ", ".join(item["makan_malam_list"]) if item["makan_malam_list"] else "-",
                    "camilan": ", ".join(item["camilan_list"]) if item["camilan_list"] else "-",
                    "aktivitas": ", ".join(set(item["aktivitas_list"])) if item["aktivitas_list"] else "-",
                    "subtipe_aktivitas": ", ".join(set(item["subtipe_aktivitas_list"])) if item["subtipe_aktivitas_list"] else "Umum",
                    
                    "durasi_menit": item["durasi_menit"],
                    "nilaiMets": item["nilaiMets"]
                })
            
            # Urutkan kembali berdasarkan tanggal terbaru
            history_list = sorted(history_list, key=lambda x: x['tanggal'], reverse=True)
                
            return jsonify({
                "success": True,
                "history": history_list
            }), 200
            
    except Exception as e:
        print("🔴 ERROR HISTORY:", e)
        return jsonify({"success": False, "message": str(e)}), 500

# ==========================================
# 2. RUTE NAVIGASI HALAMAN (SEJAJAR, TIDAK MENJOROK)
# ==========================================
@app.route('/progress_diet')
def progress_diet_page():
    # Sistem keamanan check login
    if not session.get('userId'):
        return redirect('/login')
        
    return render_template('progress_diet.html')
# =============
# Log makanan 
@app.route('/api/log_makanan', methods=['POST'])
def log_makanan():
    data = request.json
    username = data.get("username")       # Diambil dari session user yang login (Contoh: "liya")
    nama_makanan = data.get("makanan")   # Nama makanan yang dicatat (Contoh: "Sup Mi Daging Sayur")
    tanggal = data.get("tanggal")         # Tanggal hari ini dari frontend
    waktu_makan = data.get("waktu_makan") # Waktu makan (Contoh: "Makan Siang")
    porsi = data.get("porsi", 1)          # Jumlah porsi harian
    
    # 1. Definisikan Query Cypher Dinamis
    query_simpan = """
    MATCH (u:User {username: $nama_user})
    MATCH (m:Makanan {nama_makanan: $nama_makanan})
    CREATE (u)-[r:LOG_MAKANAN {
        tanggal: $tanggal, 
        waktu_makan: $waktu_makan, 
        jumlah_porsi: $jumlah_porsi
    }]->(m)
    RETURN type(r) AS status
    """
    
    with driver.session() as session:
        # [PERBAIKAN 1]: Eksekusi query simpan log makanan terlebih dahulu!
        session.run(
            query_simpan,
            nama_user=username,
            nama_makanan=nama_makanan,
            tanggal=tanggal,
            waktu_makan=waktu_makan,
            jumlah_porsi=int(porsi)
        )

        # Ambil Target Kalori & Makro yang sudah dihitung sistem saat registrasi/update profil
        query_user = """
        MATCH (u:User {username: $nama_user})
        RETURN u.target_kalori as kalori, u.target_karbo as karbo, 
               u.target_protein as protein, u.target_lemak as lemak
        """
        res_user = session.run(query_user, nama_user=username).single()
        
        # Jika data profil lengkap, gunakan angka tersebut secara dinamis
        target_kalori = res_user["kalori"] if res_user and res_user["kalori"] else 2000
        target_karbo = res_user["karbo"] if res_user and res_user["karbo"] else 250
        target_protein = res_user["protein"] if res_user and res_user["protein"] else 125
        target_lemak = res_user["lemak"] if res_user and res_user["lemak"] else 56
            
        # 2. Hitung TOTAL Akumulasi Nutrisi yang Sudah Dimakan USER pada Hari Tersebut
        query_hitung = """
        MATCH (u:User {username: $nama_user})-[r:LOG_MAKANAN {tanggal: $tanggal}]->(m:Makanan)
        RETURN sum(m.kalori * r.jumlah_porsi) as total_kalori,
               sum(m.karbo * r.jumlah_porsi) as total_karbo,
               sum(m.protein * r.jumlah_porsi) as total_protein,
               sum(m.lemak * r.jumlah_porsi) as total_lemak
        """
        result = session.run(query_hitung, nama_user=username, tanggal=tanggal)
        record = result.single()
        
        # Jika hari itu belum ada log makanan lain, set nilai ke 0
        total_kalori = record["total_kalori"] if record and record["total_kalori"] else 0
        total_karbo = record["total_karbo"] if record and record["total_karbo"] else 0
        total_protein = record["total_protein"] if record and record["total_protein"] else 0
        total_lemak = record["total_lemak"] if record and record["total_lemak"] else 0

    # 3. Kembalikan data kalkulasi ke Frontend
    # [PERBAIKAN 2]: Ganti angka manual dengan variabel dinamis target_* di bawah ini
    return jsonify({
        "status": "success",
        "nutrisi_terpakai": {
            "kalori": total_kalori,
            "karbo": total_karbo,
            "protein": total_protein,
            "lemak": total_lemak
        },
        "target_harian": {
            "kalori": target_kalori,
            "karbo": target_karbo,
            "protein": target_protein,
            "lemak": target_lemak
        }
    })

# ========================================================
# 5. API SIMPAN JURNAL AKTIVITAS HARIAN LENGKAP KE NEO4J
# ========================================================
@app.route('/api/save_daily_journal', methods=['POST'])
def save_daily_journal():
    data = request.get_json()
    if not data:
        return jsonify({"success": False, "message": "Payload JSON tidak ditemukan atau kosong."}), 400
        
    email = data.get('email')
    
    # 🌟 Kunci Tanggal Server WIB
    timezone_wib = pytz.timezone('Asia/Jakarta')
    tanggal = datetime.datetime.now(timezone_wib).strftime('%Y-%m-%d')
    
    sarapan = data.get('sarapan', '')
    makan_siang = data.get('makan_siang', '')
    makan_malam = data.get('makan_malam', '')
    camilan = data.get('camilan', '')
    aktivitas = data.get('aktivitas', '') 
    subtipe_aktivitas = data.get('subtipe_aktivitas', '') 
    
    # 🌟 ANTISIPASI OTOMATIS: Ekstrak angka durasi menit jika user mengetik langsung di teks aktivitas
    durasi_menit = 0
    if aktivitas:
        angka_ditemukan = re.findall(r'\d+', aktivitas) # Mencari deretan angka di dalam teks
        if angka_ditemukan:
            durasi_menit = int(angka_ditemukan[0]) # Mengambil angka pertama yang ditemukan (misal: 60)
            
    # Jika di payload ada durasi_menit khusus dari form, gunakan itu sebagai prioritas utama
    if data.get('durasi_menit'):
        durasi_menit = int(data.get('durasi_menit'))
        
    if durasi_menit == 0:
        durasi_menit = 30 # Default jika sama sekali tidak ada angka terdeteksi

    if not email:
        return jsonify({"success": False, "message": "Sesi pengguna habis. Silakan login kembali."}), 400

    with driver.session() as cypher_session:
        try:
            query = """
            MATCH (u:User {email: $email})

            // 1. Ambil Data Makanan (Pencarian dua arah agar kata seperti "1 genggam" tidak merusak pencarian)
            OPTIONAL MATCH (m_sarapan:Food) 
            WHERE ($sarapan <> "" AND (toLower(m_sarapan.nama_makanan) CONTAINS toLower($sarapan) OR toLower($sarapan) CONTAINS toLower(m_sarapan.nama_makanan)))
            
            OPTIONAL MATCH (m_siang:Food) 
            WHERE ($makan_siang <> "" AND (toLower(m_siang.nama_makanan) CONTAINS toLower($makan_siang) OR toLower($makan_siang) CONTAINS toLower(m_siang.nama_makanan)))
            
            OPTIONAL MATCH (m_malam:Food) 
            WHERE ($makan_malam <> "" AND (toLower(m_malam.nama_makanan) CONTAINS toLower($makan_malam) OR toLower($makan_malam) CONTAINS toLower(m_malam.nama_makanan)))
            
            OPTIONAL MATCH (m_camilan:Food) 
            WHERE ($camilan <> "" AND (toLower(m_camilan.nama_makanan) CONTAINS toLower($camilan) OR toLower($camilan) CONTAINS toLower(m_camilan.nama_makanan)))

            WITH u, 
                 head(collect(m_sarapan)) AS m_s,
                 head(collect(m_siang)) AS m_si,
                 head(collect(m_malam)) AS m_m,
                 head(collect(m_camilan)) AS m_c

            // 2. Akumulasi Kalori Masuk (Gunakan default kalori cadangan jika database makanan Anda kosong/belum lengkap)
            WITH u, 
                 ((CASE WHEN $sarapan <> "" AND m_s IS NULL THEN 150 ELSE coalesce(m_s.kalori, 0) END) + 
                  (CASE WHEN $makan_siang <> "" AND m_si IS NULL THEN 350 ELSE coalesce(m_si.kalori, 0) END) + 
                  (CASE WHEN $makan_malam <> "" AND m_m IS NULL THEN 300 ELSE coalesce(m_m.kalori, 0) END) + 
                  (CASE WHEN $camilan <> "" AND m_c IS NULL THEN 100 ELSE coalesce(m_c.kalori, 0) END)) AS total_kalori_masuk

            // 3. Hitung Makronutrien secara Proporsional
            WITH u, total_kalori_masuk,
                 round((total_kalori_masuk * 0.45) / 4, 1) AS gram_karbohidrat,
                 round((total_kalori_masuk * 0.20) / 4, 1) AS gram_protein,
                 round((total_kalori_masuk * 0.35) / 9, 1) AS gram_lemak

            // 4. Ambil Nilai METs Aktivitas (Dua Arah)
            OPTIONAL MATCH (a:Aktivitas) 
            WHERE $aktivitas <> "" AND (toLower($aktivitas) CONTAINS toLower(a.nama_id) OR toLower(a.nama_id) CONTAINS toLower($aktivitas))
            
            WITH u, total_kalori_masuk, gram_karbohidrat, gram_protein, gram_lemak,
                 coalesce(u.berat_badan, 70) AS berat_user,
                 coalesce(head(collect(a)).mets, 6.0) AS nilai_mets // Default METs 6.0 (seperti Berenang) jika tidak teratur

            // 5. Hitung rumus Kalori Terbakar berdasarkan Durasi yang sudah diekstrak Python
            WITH u, total_kalori_masuk, gram_karbohidrat, gram_protein, gram_lemak, nilai_mets, berat_user,
                 round(nilai_mets * 3.5 * (berat_user / 200.0) * $durasi_menit) AS kalori_terbakar

            // 6. Simpan hasil kalkulasi ke node JurnalHarian
            CREATE (j:JurnalHarian {
                tanggal: $tanggal,
                sarapan: $sarapan,
                makan_siang: $makan_siang,
                makan_malam: $makan_malam,
                camilan: $camilan,
                aktivitas: $aktivitas,
                subtipe_aktivitas: $subtipe_aktivitas,
                durasi_menit: $durasi_menit,
                nilaiMets: nilai_mets,
                totalKaloriMasuk: total_kalori_masuk,
                totalKaloriTerbakar: kalori_terbakar,
                netCalories: (total_kalori_masuk - kalori_terbakar),
                totalKarbohidratGram: gram_karbohidrat,
                totalProteinGram: gram_protein,
                totalLemakGram: gram_lemak,
                createdAt: timestamp()
            })
            CREATE (u)-[r:MENCATAT_JURNAL]->(j)
            RETURN j
            """
            
            cypher_session.run(
                query, 
                email=email, 
                tanggal=tanggal,
                sarapan=sarapan,
                makan_siang=makan_siang,
                makan_malam=makan_malam,
                camilan=camilan,
                aktivitas=aktivitas,
                subtipe_aktivitas=subtipe_aktivitas,
                durasi_menit=durasi_menit
            )
            
            return jsonify({
                "success": True, 
                "status": "success", 
                "message": "Jurnal harian berhasil dikalkulasi akurat bersama porsi makanan & ekstraksi waktu."
            }), 200

        except Exception as e:
            print(f"🔴 ERROR NEO4J SAAT SIMPAN JURNAL: {e}")
            return jsonify({"success": False, "message": "Terjadi gangguan pada server database internal."}), 500
        
# API scan scan makanan
@app.route('/api/scan_kemasan', methods=['POST', 'OPTIONS'])
@cross_origin()
def scan_kemasan():
    if request.method == 'OPTIONS':
        return jsonify({"status": "ok"}), 200
        
    data = request.json if request.is_json else request.form
 
    if not data or 'gambar_base64' not in data:
        return jsonify({"status": "gagal", "pesan": "Tidak ada data gambar base64 yang dikirim"}), 400
 
    base64_string = data['gambar_base64']
    email_user = data.get('email')
    jenis_produk = data.get('jenis')  # 'makanan' atau 'minuman'
    nama_produk = data.get('nama_produk', 'Produk Tanpa Nama')
 
    if not email_user or jenis_produk not in ['makanan', 'minuman']:
        return jsonify({"status": "gagal", "pesan": "Data email atau jenis produk tidak lengkap"}), 400
 
    try:
        # ---------------------------------------------------------------
        # 1. DECODE BASE64 & FIX ORIENTASI FOTO HAPFONE
        # ---------------------------------------------------------------
        if "," in base64_string:
            base64_string = base64_string.split(",")[1]
 
        gambar_biner = base64.b64decode(base64_string)
        img_raw = Image.open(io.BytesIO(gambar_biner))
        img_raw = ImageOps.exif_transpose(img_raw)
        
        img_np = np.array(img_raw)

        # ---------------------------------------------------------------
        # 2. PROSES MEMBACA TEKS DENGAN EASYOCR
        # ---------------------------------------------------------------
        result = reader.readtext(img_np, detail=0)
        teks_mentah = "\n".join(result).lower()
 
        print("\n--- HASIL EASYOCR MENTAH ---")
        print(teks_mentah)
        print("-------------------------------\n")
 
        # ---------------------------------------------------------------
        # 3. REGEX EKSTRAKSI ANGKA GIZI
        # ---------------------------------------------------------------
        gula_pattern = r'(gula|sugar)[^\d]{0,15}(\d+[.,]?\d*)\s*(?:g|9|b)?'
        gula_match = re.search(gula_pattern, teks_mentah)
 
        kalori_pattern = r'(energi total|energi|kalori|energy)[^\d]{0,15}(\d+[.,]?\d*)\s*k?[ck]a?[il]'
        kalori_match = re.search(kalori_pattern, teks_mentah)
 
        if gula_match:
            try:
                gula_val = float(gula_match.group(2).replace(' ', '').replace(',', '.'))
            except ValueError:
                gula_val = None
        else:
            gula_val = None
 
        if kalori_match:
            try:
                kalori_val = float(kalori_match.group(2).replace(' ', '').replace(',', '.'))
            except ValueError:
                kalori_val = None
        else:
            kalori_val = None
 
        if gula_val is None and kalori_val is None:
            return jsonify({
                "status": "gagal_parsing",
                "pesan": "Tabel gizi berhasil dipindai oleh EasyOCR, namun pola kalori/gula tidak ditemukan. Pastikan foto tegak lurus dan tabel gizi terlihat jelas.",
                "teks_mentah_untuk_debug": teks_mentah
            }), 422
 
        gula_terbaca = gula_val is not None
        kalori_terbaca = kalori_val is not None
        gula_val = gula_val if gula_val is not None else 0.0
        kalori_val = kalori_val if kalori_val is not None else 0.0
 
        # ---------------------------------------------------------------
        # 4. LOGIKA MEDIS SISTEM PAKAR PREDIABETES
        # ---------------------------------------------------------------
        status_evaluasi = "Baik"
        alasan_medis = ""
 
        if jenis_produk == 'minuman':
            if gula_val > 5.0:
                status_evaluasi = "Kurang Baik"
                alasan_medis = (f"Peringatan: Kandungan gula cair sebesar {gula_val}g pada {nama_produk} "
                                 f"melebihi batas aman minuman prediabetes (maks 5g). Gula cair sangat "
                                 f"cepat memicu lonjakan glukosa darah.")
            else:
                alasan_medis = (f"Minuman {nama_produk} aman dikonsumsi karena kadar gula berada "
                                 f"di bawah ambang batas 5g.")
        else:
            if gula_val > 10.0:
                status_evaluasi = "Kurang Baik"
                alasan_medis = (f"Peringatan: Kandungan gula sebesar {gula_val}g pada {nama_produk} "
                                 f"melebihi rekomendasi camilan padat prediabetes (maks 10g). Berisiko "
                                 f"membebani kinerja insulin.")
            else:
                alasan_medis = (f"Makanan {nama_produk} dikategorikan aman dengan kadar gula rendah, "
                                 f"sesuai untuk penderita prediabetes.")
 
        tanggal_sekarang = datetime.now().strftime("%Y-%m-%d")
 
        # ---------------------------------------------------------------
        # 5. SIMPAN TRACKING DATA SCAN KE DATABASE NEO4J (PERBAIKAN DI SINI)
        # ---------------------------------------------------------------
        label_node = "MakananKemasan" if jenis_produk == 'makanan' else "MinumanKemasan"
        nama_relasi = "MEMINDAI_MAKANAN" if jenis_produk == 'makanan' else "MEMINDAI_MINUMAN"
 
        query_neo4j = f"""
        MATCH (u:User) WHERE u.email = $email OR u.nama = $email OR u.username = $email
        CREATE (m:{label_node} {{
            nama_produk: $nama_produk,
            gula: $gula,
            kalori: $kalori,
            gula_terbaca: $gula_terbaca,
            kalori_terbaca: $kalori_terbaca,
            status_evaluasi: $status,
            alasan_medis: $alasan,
            tanggal_scan: $tanggal_scan
        }})
        CREATE (u)-[:{nama_relasi}]->(m)
        """
 
        # Buka session baru tepat sebelum eksekusi agar tidak terkena timeout/defunct connection
        with driver.session() as session_baru:
            session_baru.run(query_neo4j,
                             email=email_user,
                             nama_produk=nama_produk,
                             gula=gula_val,
                             kalori=kalori_val,
                             gula_terbaca=gula_terbaca,
                             kalori_terbaca=kalori_terbaca,
                             status=status_evaluasi,
                             alasan=alasan_medis,
                             tanggal_scan=tanggal_sekarang)
 
        # ---------------------------------------------------------------
        # 6. RETURN RESPONS JSON SUKSES KE FRONTEND (UI)
        # ---------------------------------------------------------------
        return jsonify({
            "status": "sukses",
            "data_terbaca": {
                "nama_produk": nama_produk,
                "gula": f"{gula_val}g" if gula_terbaca else "tidak terbaca",
                "kalori": f"{kalori_val}kkal" if kalori_terbaca else "tidak terbaca"
            },
            "analisis_pakar": {
                "status_evaluasi": status_evaluasi,
                "penjelasan_medis": alasan_medis
            }
        }), 200
 
    except Exception as e:
        print(f"ERROR API TERJADI: {str(e)}")
        return jsonify({"status": "error", "pesan": f"Gagal memproses karena kendala database/OCR: {str(e)}"}), 500


# -----------------------------------------------------------------
# 1. API UNTUK MENGAMBIL DAFTAR PILIHAN AKTIVITAS (Untuk Dropdown/Pilihan di Frontend)
# -----------------------------------------------------------------
@app.route('/api/aktivitas/daftar', methods=['GET'])
@cross_origin()
def get_daftar_aktivitas():
    try:
        with driver.session() as session:
            query = """
            MATCH (a:Aktivitas)
            RETURN id(a) AS id_node,
                   a.nama_id AS nama,
                   a.subtipe_id AS subtipe,
                   a.intensitas_id AS intensitas,
                   a.durasi_menit AS durasi_menit,
                   a.mets AS mets,
                   a.kalori_50kg AS kalori_50kg,
                   a.kalori_60kg AS kalori_60kg,
                   a.kalori_70kg AS kalori_70kg,
                   a.kalori_80kg AS kalori_80kg,
                   a.kalori_90kg AS kalori_90kg,
                   a.kalori_100kg AS kalori_100kg,
                   a.kalori_120kg AS kalori_120kg,
                   a.gambar_url AS gambar_url
            ORDER BY a.nama_id ASC
            """
            results = session.run(query)

            daftar = []
            for row in results:
                subtipe = row['subtipe'] if row['subtipe'] else "-"
                daftar.append({
                    "id": row['id_node'],
                    "display_name": f"{row['nama']} - {subtipe} ({row['intensitas']})",
                    "nama": row['nama'],
                    "subtipe": subtipe,
                    "intensitas": row['intensitas'],
                    "durasi_menit": row['durasi_menit'],
                    "mets": row['mets'],
                    "kalori_50kg": row['kalori_50kg'],
                    "kalori_60kg": row['kalori_60kg'],
                    "kalori_70kg": row['kalori_70kg'],
                    "kalori_80kg": row['kalori_80kg'],
                    "kalori_90kg": row['kalori_90kg'],
                    "kalori_100kg": row['kalori_100kg'],
                    "kalori_120kg": row['kalori_120kg'],
                    "gambar_url": row['gambar_url']
                })

        return jsonify({"status": "sukses", "data": daftar}), 200
    except Exception as e:
        return jsonify({"status": "error", "pesan": str(e)}), 500


# -----------------------------------------------------------------
# 2. API UNTUK MENCATAT AKTIVITAS USER & HITUNG KALORI REAL-TIME
# -----------------------------------------------------------------
@app.route('/api/diet/catat_aktivitas', methods=['POST'])
@cross_origin()
def catat_aktivitas_user():
    data = request.json
    email_user = data.get('email')
    nama_aktivitas = data.get('nama_aktivitas') # Contoh: "Berjalan"
    subtipe_aktivitas = data.get('subtipe_aktivitas', "-") # Contoh: "Jalan santai"
    durasi_menit = int(data.get('durasi', 60)) # Input durasi dari user (default 60 menit)

    if not email_user or not nama_aktivitas:
        return jsonify({"status": "gagal", "pesan": "Email dan Nama Aktivitas wajib diisi"}), 400

    try:
        with driver.session() as session:
            # 1. Ambil data berat badan user untuk mencocokkan kalori
            # (Jika data berat badan tidak pas 50, 60, dll., kita gunakan logika pembulatan terdekat)
            user_query = "MATCH (u:User) WHERE u.email = $email RETURN u.berat_badan AS berat"
            user_result = session.run(user_query, email=email_user).single()
            
            if not user_result:
                return jsonify({"status": "gagal", "pesan": "User tidak ditemukan"}), 404
            
            berat_user = user_result['berat'] if user_result['berat'] else 70 # Default 70kg jika profil kosong
            
            # Cari kolom kalori mana yang paling cocok berdasarkan berat badan user
            kolom_kalori = "kalori_70kg"
            if berat_user <= 55: kolom_kalori = "kalori_50kg"
            elif berat_user <= 65: kolom_kalori = "kalori_60kg"
            elif berat_user <= 75: kolom_kalori = "kalori_70kg"
            elif berat_user <= 85: kolom_kalori = "kalori_80kg"
            elif berat_user <= 95: kolom_kalori = "kalori_90kg"
            elif berat_user <= 110: kolom_kalori = "kalori_100kg"
            else: kolom_kalori = "kalori_120kg"

            # 2. Cari aktivitas di database dan ambil base kalori per 60 menit
            # Jika subtipe bawaan kosong/str strip, cari yang match kosong
            subtipe_filter = "" if subtipe_aktivitas == "-" else subtipe_aktivitas
            
            query_akt = f"""
            MATCH (a:Aktivitas) 
            WHERE a.nama_id = $nama AND (a.subtipe_id = $subtipe OR a.subtipe_id IS NULL OR a.subtipe_id = "")
            RETURN a.mets AS mets, a.[{kolom_kalori}] AS kalori_base, a.gambar_url AS gambar
            LIMIT 1
            """
            akt_result = session.run(query_akt, nama=nama_aktivitas, subtipe=subtipe_filter).single()

            if not akt_result:
                return jsonify({"status": "gagal", "pesan": "Jenis aktivitas tidak ditemukan di database"}), 404

            kalori_base = akt_result['kalori_base'] if akt_result['kalori_base'] else 100
            
            # Hitung kalori terbakar proporsional dengan durasi yang diinput user
            # Rumus: (Durasi Input / 60 Menit) * Kalori Base CSV
            kalori_terbakar = round((durasi_menit / 60) * kalori_base)

            # 3. Hubungkan User dengan Aktivitas tersebut menggunakan Relasi :MELAKUKAN
            query_relasi = """
            MATCH (u:User) WHERE u.email = $email
            MATCH (a:Aktivitas) WHERE a.nama_id = $nama AND (a.subtipe_id = $subtipe OR a.subtipe_id IS NULL OR a.subtipe_id = "")
            CREATE (u)-[r:MELAKUKAN {
                tanggal: date(), 
                durasi_menit: $durasi, 
                kalori_dibakar: $kalori_dibakar
            }]->(a)
            RETURN r.kalori_dibakar AS fix_kalori
            """
            session.run(query_relasi, email=email_user, nama=nama_aktivitas, subtipe=subtipe_filter, durasi=durasi_menit, kalori_dibakar=kalori_terbakar)

        return jsonify({
            "status": "sukses",
            "pesan": "Aktivitas berhasil dicatat!",
            "data": {
                "aktivitas": nama_aktivitas,
                "subtipe": subtipe_aktivitas,
                "durasi": f"{durasi_menit} menit",
                "kalori_terbakar": f"{kalori_terbakar} kkal"
            }
        }), 200

    except Exception as e:
        return jsonify({"status": "error", "pesan": str(e)}), 500


@app.route('/api/submit_kuesioner', methods=['POST'])
def submit_kuesioner():
    data = request.json
    if not data:
        return jsonify({"status": "gagal", "pesan": "Payload JSON kosong"}), 400
        
    email = data.get('email')
    if not email:
        return jsonify({"status": "gagal", "pesan": "Sesi pengguna habis atau email kosong"}), 400

    # 1. Ambil data fisik dari frontend
    try:
        berat = float(data.get('berat_badan', 0))
        tinggi = float(data.get('tinggi_badan', 0))
        usia = int(data.get('usia', 0))
        gender = str(data.get('gender', 'wanita')).strip().lower() # 'pria' atau 'wanita'
        
        # Pilihan tingkat aktivitas: 'sedentary', 'ringan', 'sedang', 'berat'
        tingkat_aktivitas = str(data.get('aktivitas_fisik', 'sedentary')).strip().lower() 
    except (ValueError, TypeError):
        return jsonify({"status": "gagal", "pesan": "Format angka berat/tinggi/usia salah"}), 400

    # 2. HITUNG BMR DINAMIS (Rumus Mifflin-St Jeor)
    if gender in ['pria', 'laki-laki', 'male', 'l']:
        bmr = (10 * berat) + (6.25 * tinggi) - (5 * usia) + 5
    else: # Default jika wanita
        bmr = (10 * berat) + (6.25 * tinggi) - (5 * usia) - 161

    # 3. KALIKAN DENGAN FAKTOR AKTIVITAS FISIK UNTUK TDEE
    faktor_aktivitas = {
        'sedentary': 1.2,       # Jarang olahraga / kerja kantoran rebahan
        'ringan': 1.375,        # Olahraga ringan 1-3 hari/minggu
        'sedang': 1.55,         # Olahraga sedang 3-5 hari/minggu
        'berat': 1.725          # Olahraga berat 6-7 hari/minggu
    }
    faktor = faktor_aktivitas.get(tingkat_aktivitas, 1.2)
    tdee = round(bmr * faktor)

    # 4. HITUNG BMI & STATUS RISIKO
    tinggi_meter = tinggi / 100.0
    bmi = round(berat / (tinggi_meter ** 2), 1) if tinggi_meter > 0 else 0.0
    
    if bmi < 18.5:
        status_risiko = "Berat Badan Kurang"
    elif bmi < 23.0:
        status_risiko = "Normal"
    elif bmi < 25.0:
        status_risiko = "Kelebihan Berat Badan (Kecenderungan)"
    else:
        status_risiko = "Obesitas"

    # 5. QUERY NEO4J: Tembak data ke node User DAN hubungkan ke ProfilKesehatan
    query_simpan = """
    MATCH (u:User {email: $email})
    // Simpan data fisik mendasar langsung di node User (agar dibaca lancar oleh fungsi Jurnal Harian)
    SET u.berat_badan = $berat,
        u.tinggi_badan = $tinggi,
        u.gender = $gender,
        u.usia = $usia
        
    // Sinkronisasikan atau buat relasi ke node ProfilKesehatan (untuk dibaca oleh API get_health_data Anda)
    MERGE (u)-[:MEMILIKI_PROFIL]->(k:ProfilKesehatan)
    SET k.bmi = $bmi,
        k.tdee = $tdee,
        k.status_risiko = $status_risiko,
        k.target_kalori = $tdee, // Target kalori harian disamakan awal dengan TDEE
        k.updatedAt = timestamp()
    RETURN u, k
    """

    try:
        with driver.session() as cypher_session:
            cypher_session.run(
                query_simpan,
                email=email,
                berat=berat,
                tinggi=tinggi,
                gender=gender,
                usia=usia,
                bmi=bmi,
                tdee=tdee,
                status_risiko=status_risiko
            )
            
            # Kembalikan hasil perhitungan instan ke frontend agar bisa langsung dirender di layar kuesioner
            return jsonify({
                "status": "sukses",
                "pesan": "Kuesioner berhasil dihitung dinamis dan disimpan ke database!",
                "data_kesehatan": {
                    "bmi": bmi,
                    "tdee": tdee,
                    "status_risiko": status_risiko
                }
            }), 200
            
    except Exception as e:
        print("🔴 ERROR SAAT SIMPAN KUESIONER:", e)
        return jsonify({"status": "error", "pesan": "Gagal menyimpan data ke database internal."}), 500
    
# if __name__ == '__main__':
#     app.run(port=5000, debug=True)

@app.route('/scan')
def halaman_scan():
    # Membuka file scan.html yang ada di dalam folder 'templates'
    return render_template('scan.html')

@app.route('/aktivitas')
def halaman_aktivitas():
    # Membuka file aktivitas.html yang ada di dalam folder 'templates'
    return render_template('aktivitas.html')

if __name__ == '__main__':
    # Wajib tambahkan use_reloader=False agar Flask tidak mendeteksi perubahan file di background
    app.run(debug=True, host='0.0.0.0', port=8085, use_reloader=False)