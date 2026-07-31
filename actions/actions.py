from typing import Any, Text, Dict, List
from rasa_sdk import Action, Tracker
from rasa_sdk.types import DomainDict
from rasa_sdk.executor import CollectingDispatcher
from rasa_sdk.forms import ValidationAction
from rasa_sdk.events import SlotSet, FollowupAction
from neo4j import GraphDatabase
import datetime
import os

# =====================================================================
# KONFIGURASI DATABASE NEO4J
# =====================================================================
NEO4J_URI = os.getenv("NEO4J_URI", "neo4j+s://bf212f1a.databases.neo4j.io")
NEO4J_USER = os.getenv("NEO4J_USER", "neo4j")
NEO4J_PASSWORD = os.getenv("NEO4J_PASSWORD", "UGPEp1J1UH9QXgTfFq9dRfEObfBeuR-XRR4-lud0_-s")

# =====================================================================
# FUNGSI UTILITAS: MENDAPATKAN USER ID ASLI DARI FRONTEND
# =====================================================================
def dapatkan_user_id(tracker: Tracker) -> Text:
    """
    Mengambil userId dari customData frontend. 
    Jika tidak ditemukan, menggunakan tracker.sender_id sebagai fallback.
    """
    metadata = tracker.latest_message.get('metadata', {})
    user_id = metadata.get('userId')
    
    if not user_id or user_id == "guest_user":
        return tracker.sender_id
    return user_id

# =====================================================================
# 1. ACTION GERBANG UTAMA (ROUTER)
# =====================================================================
class ActionBukaFiturKuesioner(Action):
    def name(self) -> Text:
        return "action_buka_fitur_kuesioner"

    def run(self, dispatcher: CollectingDispatcher,
            tracker: Tracker,
            domain: Dict[Text, Any]) -> List[Dict[Text, Any]]:
        
        sender_id = dapatkan_user_id(tracker)
        print(f"\n--- [ROUTER GERBANG: CHECKING USER ID: {sender_id}] ---")
        
        query = """
        MATCH (p:ProfilKesehatan)
        WHERE p.userId = $sender_id OR p.id_user = $sender_id
        RETURN p.status_risiko AS status, p.target_kalori AS kalori
        ORDER BY p.tanggal_perbaruan DESC LIMIT 1
        """
        
        try:
            with GraphDatabase.driver(NEO4J_URI, auth=(NEO4J_USER, NEO4J_PASSWORD)) as driver:
                with driver.session() as session:
                    result = session.run(query, sender_id=sender_id)
                    record = result.single()
                    
                    if record and record["status"] is not None:
                        dispatcher.utter_message(
                            text=f"🔄 *Profil Medis Ditemukan!* 👋\n\n"
                                 f"Sistem mendeteksi Anda sudah mengisi data kesehatan dengan status: **{record['status']}**.\n"
                                 f"Anda tidak perlu mengisi ulang kuesioner. Silakan langsung tanyakan rekomendasi menu makanan atau cek riwayat kesehatan Anda harian! 🍎"
                        )
                        return [SlotSet("status_risiko_user", record["status"])]
                    else:
                        return [FollowupAction("kuesioner_prediabeat_form")]
                        
        except Exception as e:
            print(f"Error Neo4j pada Router Gerbang: {e}")
            return [FollowupAction("kuesioner_prediabeat_form")]

# =====================================================================
# 2. ACTION: CEK RISIKO NEO4J
# =====================================================================
class ActionCekRisikoNeo4j(Action):
    def name(self) -> Text:
        return "action_cek_risiko_neo4j"

    def run(self, dispatcher: CollectingDispatcher,
            tracker: Tracker,
            domain: Dict[Text, Any]) -> List[Dict[Text, Any]]:
        
        sender_id = dapatkan_user_id(tracker)
        print(f"\n--- [ACTION CEK RISIKO NEO4J FOR ID: {sender_id}] ---")

        query = """
        MATCH (p:ProfilKesehatan)
        WHERE p.userId = $sender_id OR p.id_user = $sender_id
        RETURN p.bmi AS bmi, p.tdee AS tdee, p.target_kalori AS kalori, 
               p.status_risiko AS status, p.skor AS skor, p.jenis_kelamin AS gender,
               p.alergi AS alergi, p.pantangan AS pantangan
        ORDER BY p.tanggal_perbaruan DESC LIMIT 1
        """
        
        try:
            with GraphDatabase.driver(NEO4J_URI, auth=(NEO4J_USER, NEO4J_PASSWORD)) as driver:
                with driver.session() as session:
                    result = session.run(query, sender_id=sender_id)
                    record = result.single()
                    
                    if record:
                        status_risiko = record["status"]
                        skor = record.get("skor", "-")
                        bmi = round(float(record.get("bmi", 0)), 1)
                        kalori = int(float(record.get("kalori", 0)))
                        tdee = int(float(record.get("tdee", 0)))
                        pantangan = record.get("pantangan", "Tidak ada")
                        alergi_db = record.get("alergi", "Tidak ada")
                        
                        dispatcher.utter_message(
                            text=f"Halo kembali! 👋 Berdasarkan rekam medis harian, Anda berada dalam kategori **{status_risiko}** (Total Skor: {skor}).\n\n"
                                 f"Metrik tubuh Anda:\n"
                                 f"📊 **BMI:** {bmi}\n"
                                 f"🔥 **Kebutuhan Energi (TDEE):** {tdee} kkal/hari\n"
                                 f"🍎 **Target Diet Sehat:** {kalori} kkal/hari.\n"
                                 f"⚠️ **Pantangan Makanan:** {pantangan}\n"
                                 f"🙅‍♂️ **Riwayat Alergi:** {alergi_db}\n\n"
                                 f"Silakan tanyakan kelayakan menu makanan yang ingin Anda konsumsi hari ini!"
                        )
                        return [SlotSet("status_risiko_user", status_risiko)]
                    else:
                        dispatcher.utter_message(
                            text=f"Selamat datang di PrediaBeat! 👋\n\n"
                                 f"Anda belum melakukan skrining profil kesehatan harian. Silakan pilih menu **'Mulai Kuesioner'** untuk kalkulasi metrik tubuh Anda!"
                        )
        except Exception as e:
            print(f"Error Neo4j: {e}")
            dispatcher.utter_message(text="⚠️ Gagal terhubung ke database rekam medis.")

        return []

# =====================================================================
# 3. ACTION: HITUNG DAN SIMPAN KUESIONER
# =====================================================================
class ActionHitungDanSimpanKuesioner(Action):
    def name(self) -> Text:
        return "action_hitung_dan_simpan_kuesioner"

    def run(self, dispatcher: CollectingDispatcher,
            tracker: Tracker,
            domain: Dict[Text, Any]) -> List[Dict[Text, Any]]:
        
        sender_id = dapatkan_user_id(tracker)
        print(f"\n--- [ACTION HITUNG DAN SIMPAN KUESIONER LENGKAP] ---")

        try: usia = int(float(tracker.get_slot("slot_usia")))
        except: usia = 30

        try: berat = float(tracker.get_slot("slot_berat"))
        except: berat = 60.0

        try: tinggi = float(tracker.get_slot("slot_tinggi"))
        except: tinggi = 165.0

        gender_user = tracker.get_slot("slot_jenis_kelamin")
        gender_string = "Wanita" if gender_user and ("perempuan" in gender_user.lower() or "wanita" in gender_user.lower()) else "Laki-laki"

        gula_darah = tracker.get_slot("slot_gula_darah") or "belum pernah"
        tensi = tracker.get_slot("slot_tensi") or "tidak tahu"
        keluarga_diabetes = tracker.get_slot("slot_keluarga_diabetes") or "tidak"
        minuman_manis = tracker.get_slot("slot_minuman_manis") or "jarang"
        gorengan = tracker.get_slot("slot_gorengan") or "jarang"
        sayur_buah = tracker.get_slot("slot_sayur_buah") or "tidak"
        olahraga = tracker.get_slot("slot_olahraga") or "tidak pernah"
        durasi_tidur = tracker.get_slot("slot_durasi_tidur") or "7"
        tingkat_stres = tracker.get_slot("slot_tingkat_stres") or "rendah"
        alergi_string = tracker.get_slot("slot_alergi") or "Tidak ada"

        tinggi_m = tinggi / 100
        bmi_num = round(berat / (tinggi_m ** 2), 1)
        if bmi_num < 18.5: ket_bmi, skor_bmi = "Kurang Berat Badan", 0
        elif 18.5 <= bmi_num < 23.0: ket_bmi, skor_bmi = "Normal", 0
        elif 23.0 <= bmi_num < 25.0: ket_bmi, skor_bmi = "Overweight", 1
        else: ket_bmi, skor_bmi = "Obesitas", 2

        total_skor = skor_bmi
        if usia >= 45: total_skor += 2
        elif usia >= 35: total_skor += 1

        if "ya" in keluarga_diabetes.lower(): total_skor += 2
        if "prediabetes" in gula_darah.lower(): total_skor += 2
        if "setiap hari" in minuman_manis.lower(): total_skor += 1
        if "tidak pernah" in olahraga.lower(): total_skor += 1
        if "tinggi" in tingkat_stres.lower(): total_skor += 1

        if total_skor >= 5: status_risiko = "Risiko Tinggi Prediabetes"
        elif total_skor >= 2: status_risiko = "Risiko Sedang Prediabetes"
        else: status_risiko = "Risiko Rendah"

        if gender_string == "Wanita":
            bmr = (10 * berat) + (6.25 * tinggi) - (5 * usia) - 161
        else:
            bmr = (10 * berat) + (6.25 * tinggi) - (5 * usia) + 5
        
        if "tidak pernah" in olahraga.lower(): faktor_aktif = 1.2
        elif "1-2 hari" in olahraga.lower(): faktor_aktif = 1.375
        else: faktor_aktif = 1.55
            
        tdee = bmr * faktor_aktif

        if status_risiko != "Risiko Rendah" or bmi_num >= 23.0:
            target_kalori = round(tdee - 500)
            rekomendasi_diet = "Disarankan defisit kalori terukur (potongan 500 kkal dari kebutuhan) serta batasi karbohidrat olahan demi menjaga kestabilan gula darah."
        else:
            target_kalori = round(tdee)
            rekomendasi_diet = "Pertahankan aktivitas fisik teratur serta konsumsi makanan tinggi serat seimbang."

        if gender_string == "Wanita":
            target_kalori = max(1200, min(target_kalori, 2200))
        else:
            target_kalori = max(1500, min(target_kalori, 2700))

        query = """
        MERGE (u:User {userId: $sender_id})
        ON CREATE SET u.username = $sender_id
        MERGE (p:ProfilKesehatan {userId: $sender_id})
        SET p.id_user = $sender_id,
            p.usia = $usia,
            p.berat = $berat,
            p.tinggi = $tinggi,
            p.jenis_kelamin = $gender,
            p.gula_darah = $gula_darah,
            p.tensi = $tensi,
            p.keluarga_diabetes = $keluarga_diabetes,
            p.minuman_manis = $minuman_manis,
            p.gorengan = $gorengan,
            p.sayur_buah = $sayur_buah,
            p.olahraga = $olahraga,
            p.durasi_tidur = $durasi_tidur,
            p.tingkat_stres = $tingkat_stres,
            p.alergi = $alergi,
            p.skor = $total_skor,
            p.status_risiko = $status_risiko,
            p.bmi = $bmi,
            p.kategori_bmi = $ket_bmi,
            p.bmr = $bmr,
            p.tdee = $tdee,
            p.target_kalori = $target_kalori,
            p.tanggal_perbaruan = $tanggal
        MERGE (u)-[:MEMILIKI_PROFIL]->(p)
        RETURN p
        """
        
        tanggal_sekarang = datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")

        try:
            with GraphDatabase.driver(NEO4J_URI, auth=(NEO4J_USER, NEO4J_PASSWORD)) as driver:
                with driver.session() as session:
                    session.run(query, 
                                sender_id=sender_id, usia=usia, berat=berat, tinggi=tinggi,
                                gender=gender_string, gula_darah=gula_darah, tensi=tensi,
                                keluarga_diabetes=keluarga_diabetes, minuman_manis=minuman_manis,
                                gorengan=gorengan, sayur_buah=sayur_buah, olahraga=olahraga,
                                durasi_tidur=durasi_tidur, tingkat_stres= tingkat_stres,
                                alergi=alergi_string, total_skor=total_skor, status_risiko=status_risiko,
                                bmi=bmi_num, ket_bmi=ket_bmi, bmr=round(bmr), tdee=round(tdee),
                                target_kalori=target_kalori, tanggal=tanggal_sekarang)
                    
                    dispatcher.utter_message(
                        text=f"🎉 **Hasil Pemeriksaan Berhasil Disimpan!**\n\n"
                             f"🩺 **Ringkasan Medis Deteksi Dini:**\n"
                             f"– Total Skor Anda: *{total_skor}*\n"
                             f"– Status Prediabetes: **{status_risiko}**\n"
                             f"– Hasil BMI Anda: **{bmi_num}** ({ket_bmi})\n"
                             f"– Batas Energi Harian: 🔥 **{target_kalori} kkal/hari**\n"
                             f"– Riwayat Alergi: ⚠️ **{alergi_string}**\n\n"
                             f"💡 *Rekomendasi Ahli:* {rekomendasi_diet}\n\n"
                             f"Sekarang profil Anda telah dikonfigurasi. Silakan tanyakan menu makanan harian Anda!"
                    )
        except Exception as e:
            print(f"Error Neo4j saat menyimpan kuesioner: {e}")
            dispatcher.utter_message(text="⚠️ Kalkulasi selesai, tetapi sistem gagal memperbarui database rekam medis Anda.")

        return [SlotSet("status_risiko_user", status_risiko)]

# =====================================================================
# 4. ACTION: REKOMENDASI MAKANAN
# =====================================================================
class ActionRekomendasiMakanan(Action):
    def name(self) -> Text:
        return "action_rekomendasi_makanan_kustom"

    def _bersihkan_angka_gizi(self, teks_gizi: Any) -> float:
        """Mengubah teks gizi seperti '45g' atau 15 menjadi angka float murni."""
        if teks_gizi is None:
            return 0.0
        
        # Ubah ke string secara aman
        teks_str = str(teks_gizi).strip()
        
        # Jika isinya strip '-' atau kosong, langsung beri nilai 0.0
        if teks_str == "-" or teks_str == "" or teks_str.lower() == "none":
            return 0.0
            
        try:
            # Bersihkan huruf 'g' atau 'gram' jika ada, lalu ubah ke float
            teks_bersih = teks_str.lower().replace("g", "").replace("gram", "").strip()
            return float(teks_bersih)
        except ValueError:
            return 0.0

    def hitung_grade_otomatis(self, kalori: float, karbohidrat: float, protein: float) -> Text:
        """
        Rumus Skoring Pakar Prediabetes:
        Semakin tinggi karbohidrat/kalori -> poin negatif naik.
        Semakin tinggi protein -> poin positif naik (mengurangi penyerapan gula).
        """
        poin_negatif = 0
        poin_positif = 0

        # 1. Penilaian Karbohidrat
        if karbohidrat > 30: poin_negatif += 5
        elif karbohidrat > 15: poin_negatif += 3
        else: poin_negatif += 1

        # 2. Penilaian Densitas Energi (Kalori)
        if kalori > 400: poin_negatif += 4
        elif kalori > 200: poin_negatif += 2
        else: poin_negatif += 0

        # 3. Penilaian Protein (Sebagai faktor pengontrol gula darah)
        if protein > 15: poin_positif += 3
        elif protein > 7: poin_positif += 1

        skor_akhir = poin_negatif - poin_positif

        # Penentuan Grade berdasarkan akumulasi skor akhir
        if skor_akhir <= 1: return "A"
        elif skor_akhir <= 3: return "B"
        elif skor_akhir <= 6: return "C"
        else: return "D"

    def run(self, dispatcher: CollectingDispatcher,
            tracker: Tracker,
            domain: Dict[Text, Any]) -> List[Dict[Text, Any]]:
        
        sender_id = dapatkan_user_id(tracker)
        makanan_ditanyakan = tracker.get_slot("makanan")
        intent_aktif = tracker.get_intent_of_latest_message()
        
        print(f"\n--- [ACTION REKOMENDASI MAKANAN DENGAN PERHITUNGAN GRADE OTOMATIS] ---")

        cek_user_query = """
        MATCH (p:ProfilKesehatan)
        WHERE p.userId = $sender_id OR p.id_user = $sender_id
        RETURN p.status_risiko AS status_risiko, p.target_kalori AS target_kalori, p.alergi AS alergi
        ORDER BY p.tanggal_perbaruan DESC LIMIT 1
        """

        try:
            with GraphDatabase.driver(NEO4J_URI, auth=(NEO4J_USER, NEO4J_PASSWORD)) as driver:
                with driver.session() as session:
                    res_user = session.run(cek_user_query, sender_id=sender_id)
                    record_user = res_user.single()
                    
                    if not record_user:
                        dispatcher.utter_message(text="⚠️ **Akses Ditolak:** Profil kesehatan tidak ditemukan. Mohon klik **'Mulai Kuesioner'** terlebih dahulu.")
                        return []
                    
                    status_risiko = record_user["status_risiko"]
                    target_kalori = int(record_user["target_kalori"]) if record_user["target_kalori"] else 2000
                    alergi_user = record_user.get("alergi", "Tidak ada")
                    alergi_clean = alergi_user.lower().strip() if alergi_user else "tidak ada"
                    maks_kalori_sekali_makan = round(target_kalori / 3)

                    # LOGIKA A: REKOMENDASI UMUM (MEMINTA REKOMENDASI)
                    if intent_aktif == "minta_rekomendasi_makanan" or not makanan_ditanyakan:
                        makanan_auto_query = """
                        MATCH (m:Makanan)
                        WHERE m.kalori IS NOT NULL 
                          AND m.nama_makanan IS NOT NULL 
                          AND m.nama_makanan <> "" 
                          AND m.kalori <= $maks_kalori
                        RETURN m.nama_makanan AS nama, m.kalori AS kalori, coalesce(m.hot_link, '-') AS image,
                               coalesce(m.protein, '0g') AS protein, coalesce(m.karbohidrat, '0g') AS karbohidrat
                        ORDER BY rand() LIMIT 10
                        """
                        res_auto = session.run(makanan_auto_query, maks_kalori=maks_kalori_sekali_makan)
                        
                        pesan_rekomendasi_menu = f"🤖 **Rekomendasi Diet & Menu Makanan untuk Kondisi {status_risiko}:**\n"
                        pesan_rekomendasi_menu += f"Batas energi ideal sekali makan untuk diet Anda adalah maksimal **{maks_kalori_sekali_makan} kkal**.\n"
                        
                        if alergi_clean != "tidak ada":
                            pesan_rekomendasi_menu += f"⚠️ *Sistem menyembunyikan menu yang berpotensi memicu alergi ({alergi_user}).*\n\n"
                        else:
                            pesan_rekomendasi_menu += "\n"
                        
                        menu_terpilih = 0
                        for rec in res_auto:
                            if menu_terpilih >= 3: break
                            
                            # AMANKAN NAMA MENU DARI NILAI NONE
                            nama_menu_raw = rec.get('nama')
                            nama_menu = str(nama_menu_raw) if nama_menu_raw else "Menu Tanpa Nama"
                            
                            # Amankan pengecekan alergi menggunakan nama_menu yang sudah pasti string
                            if alergi_clean != "tidak ada" and alergi_clean in nama_menu.lower():
                                continue
                            
                            # Amankan konversi kalori jika seandainya ada data kosong
                            val_kalori = float(rec['kalori']) if rec['kalori'] else 0.0
                            val_karbo = self._bersihkan_angka_gizi(rec['karbohidrat'])
                            val_protein = self._bersihkan_angka_gizi(rec['protein'])
                            
                            menu_terpilih += 1
                            
                            # Hitung grade secara real-time
                            grade_hitung = self.hitung_grade_otomatis(val_kalori, val_karbo, val_protein)
                            
                            sisa = target_kalori - int(val_kalori)
                            pesan_rekomendasi_menu += (
                                f"{menu_terpilih}. **{nama_menu}**\n"
                                f"   – 🔥 Kalori: {int(val_kalori)} kkal (Grade {grade_hitung} - Terkalkulasi)\n"
                                f"   – Gizi: Protein {rec['protein']} | Karbohidrat {rec['karbohidrat']}\n"
                                f"   – Kuota kalori harian Anda tersisa: **{sisa} kkal**\n\n"
                            )
                            
                            # Mengirimkan payload gambar ke channel frontend jika link gambar tersedia
                            if rec['image'] != '-':
                                dispatcher.utter_message(image=rec['image'])
                        
                        dispatcher.utter_message(text=pesan_rekomendasi_menu)
                        return []

                    # LOGIKA B: CEK MAKANAN SPESIFIK
                    makanan_clean = makanan_ditanyakan.lower().strip()
                    makanan_query = """
                    MATCH (m:Makanan)
                    WHERE toLower(m.nama_makanan) CONTAINS $makanan_clean OR $makanan_clean CONTAINS toLower(m.nama_makanan)
                    RETURN m.nama_makanan AS nama_resmi, m.kalori AS kalori_makanan, coalesce(m.hot_link, '-') AS image,
                           coalesce(m.protein, '0g') AS protein, coalesce(m.karbohidrat, '0g') AS karbohidrat
                    LIMIT 1
                    """
                    res_makanan = session.run(makanan_query, makanan_clean=makanan_clean)
                    record_makanan = res_makanan.single()
                    
                    # PASTIKAN DIKASIH PENGECEKAN 'if record_makanan:' DI ATAS SEBELUM PROSES FLOAT
                    if record_makanan:
                        nama_resmi = record_makanan["nama_resmi"]
                        
                        if alergi_clean != "tidak ada" and alergi_clean in nama_resmi.lower():
                            dispatcher.utter_message(
                                text=f"🚨 **PERINGATAN ALERGI!** 🚨\n"
                                     f"Anda terdaftar memiliki alergi terhadap **{alergi_user}**.\n"
                                     f"Sangat disarankan untuk **MENGHINDARI** menu {nama_resmi} demi keselamatan Anda!"
                            )
                            return [SlotSet("makanan", None)]

                        # Proses float ditaruh DI DALAM blok 'if record_makanan' agar tidak crash jika makanan tidak ada
                        kalori_makanan = float(record_makanan["kalori_makanan"]) if record_makanan["kalori_makanan"] else 0.0
                        val_karbo = self._bersihkan_angka_gizi(record_makanan['karbohidrat'])
                        val_protein = self._bersihkan_angka_gizi(record_makanan['protein'])
                        
                        # Hitung grade secara real-time di sini!
                        grade_makanan = self.hitung_grade_otomatis(kalori_makanan, val_karbo, val_protein)
                        sisa_kalori = target_kalori - int(kalori_makanan)
                        
                        if grade_makanan in ['A', 'B']:
                            edukasi = f"🟢 Menu ini berkategori **Grade {grade_makanan} (Sangat Baik/Aman)** untuk sensitivitas insulin Anda."
                        elif grade_makanan == 'C':
                            edukasi = f"⚠️ Menu ini berkategori **Grade C (Cukup)**. Boleh dikonsumsi namun kendalikan porsinya ya."
                        else:
                            edukasi = f"🔴 Menu ini berkategori **Grade {grade_makanan} (Kurang Baik)**. Sebaiknya hindari karena berpotensi memicu lonjakan gula darah."

                        # Kirim gambar jika ada
                        if record_makanan["image"] != '-':
                            dispatcher.utter_message(image=record_makanan["image"])

                        dispatcher.utter_message(
                            text=f"📋 **Analisis Nutrisi {nama_resmi}:**\n"
                                 f"– 🔥 Energi: **{int(kalori_makanan)} kkal** (Grade {grade_makanan})\n"
                                 f"– Karbohidrat: {record_makanan['karbohidrat']} | Protein: {record_makanan['protein']}\n"
                                 f"– Sisa jatah kalori harian Anda jika memakan ini: **{sisa_kalori} kkal**.\n\n"
                                 f"💡 *Rekomendasi:* {edukasi}"
                        )
                    else:
                        # Jika makanan tidak ditemukan di Neo4j, dia lari ke sini dan TIDAK AKAN CRASH
                        dispatcher.utter_message(
                            text=f"Data spesifik untuk makanan **{makanan_ditanyakan}** belum termuat di database kami. Sebagai penyandang {status_risiko}, pastikan pengolahannya tidak tinggi gula bebas dan minyak jenuh."
                        )
                        
        except Exception as e:
            print(f"Error Neo4j Makanan: {e}")
            dispatcher.utter_message(text="⚠️ Maaf, asisten gagal mengakses basis data Nutrinusa.")

        return [SlotSet("makanan", None)]

# =====================================================================
# 5. ACTION: TAMPILKAN HISTORI LENGKAP
# =====================================================================
class ActionTampilkanSemuaHistori(Action):
    def name(self) -> Text:
        return "action_tampilkan_semua_histori"

    def run(self, dispatcher: CollectingDispatcher,
            tracker: Tracker,
            domain: Dict[Text, Any]) -> List[Dict[Text, Any]]:
        
        sender_id = dapatkan_user_id(tracker)
        
        query = """
        MATCH (p:ProfilKesehatan)
        WHERE p.userId = $sender_id OR p.id_user = $sender_id
        RETURN p.tanggal_perbaruan AS tanggal, p.status_risiko AS risiko, p.skor AS skor, 
               p.bmi AS bmi, p.target_kalori AS kalori, p.alergi AS alergi
        ORDER BY p.tanggal_perbaruan DESC LIMIT 1
        """
        
        try:
            with GraphDatabase.driver(NEO4J_URI, auth=(NEO4J_USER, NEO4J_PASSWORD)) as driver:
                with driver.session() as session:
                    result = session.run(query, sender_id=sender_id)
                    record = result.single()
                    if record:
                        dispatcher.utter_message(
                            text=f"📋 **Histori Rekam Medis Pengguna:**\n"
                                 f"– **Pemeriksaan Terakhir:** {record['tanggal']}\n"
                                 f"– **Hasil Skrining:** {record['risiko']} (Skor: {record['skor']})\n"
                                 f"– **Indeks Massa Tubuh (BMI):** {record.get('bmi', '-')}\n"
                                 f"– **Alokasi Energi Target:** {record.get('kalori', '-')} kkal/hari\n"
                                 f"– **Pantangan Alergi:** {record.get('alergi', 'Tidak ada')}"
                        )
                    else:
                        dispatcher.utter_message(text="Anda belum memiliki riwayat pengisian kuesioner medis di PrediaBeat.")
        except Exception as e:
            print(f"Error Neo4j Histori: {e}")
            dispatcher.utter_message(text="⚠️ Gagal memuat data histori rekam medis Anda.")
            
        return []

# =====================================================================
# 6. ACTION: VALIDATE KUESIONER PREDIABETES FORM (REPARASI PRE-FILL)
# =====================================================================
# =====================================================================
# 6. ACTION: VALIDATE KUESIONER PREDIABETES FORM (REPARASI PRE-FILL & VALIDASI INPUT)
# =====================================================================
class ValidateKuesionerPrediabetesForm(ValidationAction):
    def name(self) -> Text:
        return "validate_kuesioner_prediabeat_form"

    async def required_slots(
        self,
        slots_mapped_in_domain: List[Text],
        dispatcher: CollectingDispatcher,
        tracker: Tracker,
        domain: Dict[Text, Any],
    ) -> List[Text]:
        
        sender_id = dapatkan_user_id(tracker)
        
        usia_sekarang = tracker.get_slot("slot_usia")
        berat_sekarang = tracker.get_slot("slot_berat")
        tinggi_sekarang = tracker.get_slot("slot_tinggi")

        # Jika salah satu data profil utama kosong, coba ambil dari data terdaftar di database Neo4j
        if not usia_sekarang or not berat_sekarang or not tinggi_sekarang:
            query_detail = """
            MATCH (p:ProfilKesehatan)
            WHERE p.userId = $sender_id OR p.id_user = $sender_id
            RETURN p.usia AS usia, p.berat AS berat, p.tinggi AS tinggi, p.jenis_kelamin AS gender
            ORDER BY p.tanggal_perbaruan DESC LIMIT 1
            """
            try:
                with GraphDatabase.driver(NEO4J_URI, auth=(NEO4J_USER, NEO4J_PASSWORD)) as driver:
                    with driver.session() as session:
                        result = session.run(query_detail, sender_id=sender_id)
                        record = result.single()
                        
                        if record and record["usia"]:
                            dispatcher.utter_message(text="🔄 *Sinkronisasi data profil fisik terdaftar berhasil...*")
                            
                            # Mengembalikan event perubahan slot secara resmi ke sistem manajemen form Rasa
                            return [
                                SlotSet("slot_usia", str(record["usia"])),
                                SlotSet("slot_berat", str(record["berat"])),
                                SlotSet("slot_tinggi", str(record["tinggi"])),
                                SlotSet("slot_jenis_kelamin", str(record["gender"]) if record["gender"] else None)
                            ] + slots_mapped_in_domain
            except Exception as e:
                print(f"Gagal pre-fill dari Neo4j: {e}")

        return slots_mapped_in_domain

    # ==========================================
    # LOGIKA VALIDASI INPUT AMBANG BATAS NYATA
    # ==========================================

    def validate_slot_tinggi(
        self,
        slot_value: Any,
        dispatcher: CollectingDispatcher,
        tracker: Tracker,
        domain: DomainDict,
    ) -> Dict[Text, Any]:
        """Validasi input Tinggi Badan dengan candaan."""
        try:
            tinggi = float(slot_value)
            
            if tinggi > 250:
                dispatcher.utter_message(
                    text=f"Wah, tinggi kamu {tinggi} cm? Kamu pemain basket NBA atau lagi pakai egrang nih? 🏀 Tolong masukkan tinggi badan yang asli ya!"
                )
                return {"slot_tinggi": None}  # Menolak input, Rasa akan mengulang pertanyaan
                
            elif tinggi < 100:
                dispatcher.utter_message(
                    text=f"Tinggi badan {tinggi} cm? Ini beneran atau lagi seukuran Minions nih? 🍌 Yuk, coba cek lagi dan masukkan angka yang benar!"
                )
                return {"slot_tinggi": None}
                
            return {"slot_tinggi": tinggi}  # Input lolos validasi
            
        except ValueError:
            dispatcher.utter_message(text="Eh, format angkanya bingungin nih. Masukkan angka murni aja ya, contoh: 165")
            return {"slot_tinggi": None}

    def validate_slot_berat(
        self,
        slot_value: Any,
        dispatcher: CollectingDispatcher,
        tracker: Tracker,
        domain: DomainDict,
    ) -> Dict[Text, Any]:
        """Validasi input Berat Badan dengan candaan."""
        try:
            berat = float(slot_value)
            
            if berat > 250:
                dispatcher.utter_message(
                    text=f"Beratnya {berat} kg? Waduh, robot sampai keberatan ngitungnya nih! 🤖 Semangat dietnya, tapi coba masukkan berat badan yang valid dulu yuk!"
                )
                return {"slot_berat": None}
                
            elif berat < 30:
                dispatcher.utter_message(
                    text=f"Berat {berat} kg? Kamu ditiup angin dikit langsung mabur (terbang) gak nih? 🍃 Yuk, isi angka berat badanmu yang bener."
                )
                return {"slot_berat": None}
                
            return {"slot_berat": berat}
            
        except ValueError:
            dispatcher.utter_message(text="Masukkan angka berat badan yang bulat atau desimal saja ya, contoh: 70 atau 65.5")
            return {"slot_berat": None}
    def name(self) -> Text:
        return "validate_kuesioner_prediabeat_form"

    async def required_slots(
        self,
        slots_mapped_in_domain: List[Text],
        dispatcher: CollectingDispatcher,
        tracker: Tracker,
        domain: Dict[Text, Any],
    ) -> List[Text]:
        
        sender_id = dapatkan_user_id(tracker)
        
        usia_sekarang = tracker.get_slot("slot_usia")
        berat_sekarang = tracker.get_slot("slot_berat")
        tinggi_sekarang = tracker.get_slot("slot_tinggi")

        # Jika salah satu data profil utama kosong, coba ambil dari data terdaftar di database Neo4j
        if not usia_sekarang or not berat_sekarang or not tinggi_sekarang:
            query_detail = """
            MATCH (p:ProfilKesehatan)
            WHERE p.userId = $sender_id OR p.id_user = $sender_id
            RETURN p.usia AS usia, p.berat AS berat, p.tinggi AS tinggi, p.jenis_kelamin AS gender
            ORDER BY p.tanggal_perbaruan DESC LIMIT 1
            """
            try:
                with GraphDatabase.driver(NEO4J_URI, auth=(NEO4J_USER, NEO4J_PASSWORD)) as driver:
                    with driver.session() as session:
                        result = session.run(query_detail, sender_id=sender_id)
                        record = result.single()
                        
                        if record and record["usia"]:
                            dispatcher.utter_message(text="🔄 *Sinkronisasi data profil fisik terdaftar berhasil...*")
                            
                            # Mengembalikan event perubahan slot secara resmi ke sistem manajemen form Rasa
                            return [
                                SlotSet("slot_usia", str(record["usia"])),
                                SlotSet("slot_berat", str(record["berat"])),
                                SlotSet("slot_tinggi", str(record["tinggi"])),
                                SlotSet("slot_jenis_kelamin", str(record["gender"]) if record["gender"] else None)
                            ] + slots_mapped_in_domain
            except Exception as e:
                print(f"Gagal pre-fill dari Neo4j: {e}")

        return slots_mapped_in_domain

# diet
class ActionRekomendasiDietKustom(Action):
    def name(self) -> Text:
        return "action_rekomendasi_diet_kustom"

    def run(self, dispatcher: CollectingDispatcher,
            tracker: Tracker,
            domain: Dict[Text, Any]) -> List[Dict[Text, Any]]:
        
        # 1. Ambil status risiko aktif dari slot percakapan Rasa
        status_risiko = tracker.get_slot("status_risiko_user") or "Prediabetes"
        
        # 2. Logika pemetaan kategori risiko ke nama node Diet di Neo4j Anda
        if "Tinggi" in status_risiko:
            target_diet_db = "Diet Rendah Karbohidrat" 
        elif "Normal" in status_risiko:
            target_diet_db = "Diet Gizi Seimbang" 
        else:
            # Otomatis mencakup kondisi jika status_risiko berupa "Prediabetes" atau "Sedang"
            target_diet_db = "Diet DASH" 

        # Kueri Neo4j disesuaikan dengan properti 'nama' dan 'deskripsi' sesuai node asli Anda
        query_diet = """
        MATCH (d:Diet)
        WHERE toLower(d.nama) CONTAINS toLower($target_diet)
        RETURN d.nama AS nama, d.deskripsi AS deskripsi
        LIMIT 1
        """
        
        # Inisialisasi awal nilai default/fallback (Menggunakan deskripsi_diet sesuai gambar kode Anda)
        nama_diet = "Diet DASH (Fallback)"
        deskripsi_diet = "Diet pola makan sehat untuk menjaga sensitivitas insulin."

        # 3. Jalankan koneksi database menggunakan pola asli Anda
        try:
            with GraphDatabase.driver(NEO4J_URI, auth=(NEO4J_USER, NEO4J_PASSWORD)) as driver:
                with driver.session() as session:
                    result = session.run(query_diet, target_diet=target_diet_db)
                    record = result.single()
                    
                    if record:
                        nama_diet = record["nama"]
                        deskripsi_diet = record["deskripsi"]
                        
        except Exception as e:
            print(f"Eror Kueri Neo4j Diet: {e}")

        # 4. Kirimkan respons dinamis ke halaman chat user
        pesan = f"🤖 **Rekomendasi Program Diet Kontekstual (Data Real Neo4j):**\n\n" \
                f"Mengingat profil kesehatan Anda berada pada kategori **{status_risiko}**, " \
                f"maka program diet yang ditarik langsung dari database untuk Anda adalah:\n\n" \
                f"👉 **{nama_diet}**\n\n" \
                f"💡 *Deskripsi & Prinsip Medis:* {deskripsi_diet}"
                
        dispatcher.utter_message(text=pesan)
        return []


# =====================================================================
# pertanyaan spesifik diet
# ====================================================================

class ActionEvaluasiBolehDiet(Action):
    def name(self) -> Text:
        return "action_evaluasi_boleh_diet"

    def run(self, dispatcher: CollectingDispatcher,
            tracker: Tracker,
            domain: Dict[Text, Any]) -> List[Dict[Text, Any]]:
        
        # 1. Ambil data status risiko user dan nama diet yang ditanyakan
        status_risiko = tracker.get_slot("status_risiko_user") or "Prediabetes"
        diet_ditanya = tracker.get_slot("nama_diet_dicari")

        if not diet_ditanya:
            dispatcher.utter_message(text="🤖 Diet mana yang Anda maksud? Bisa sebutkan namanya kembali?")
            return []

        # 2. Ambil data detail diet tersebut dari Neo4j terlebih dahulu
        query_cari_diet = """
        MATCH (d:Diet)
        WHERE toLower(d.nama) CONTAINS toLower($diet_ditanya)
        RETURN d.nama AS nama, d.deskripsi AS deskripsi
        LIMIT 1
        """
        
        nama_diet_db = diet_ditanya
        deskripsi_db = ""
        
        try:
            with GraphDatabase.driver(NEO4J_URI, auth=(NEO4J_USER, NEO4J_PASSWORD)) as driver:
                with driver.session() as session:
                    result = session.run(query_cari_diet, diet_ditanya=diet_ditanya)
                    record = result.single()
                    if record:
                        nama_diet_db = record["nama"]
                        deskripsi_db = record["deskripsi"]
        except Exception as e:
            print(f"Eror cari diet: {e}")

        # 3. LOGIKA PAKAR: Menilai kecocokan berdasarkan Status Risiko & Diet yang ditanyakan
        kesimpulan = ""
        alasan_medis = ""

        # Skenario A: Jika user punya status Prediabetes / Sedang
        if "Prediabetes" in status_risiko or "Sedang" in status_risiko:
            if "DASH" in nama_diet_db or "Gizi Seimbang" in nama_diet_db:
                kesimpulan = "✅ **SANGAT DISARANKAN & AMAN**"
                alasan_medis = f"Diet {nama_diet_db} berfokus pada pengendalian karbohidrat kompleks dan kesehatan pembuluh darah, sangat ideal untuk mengembalikan sensitivitas insulin Anda."
            elif "Keto" in nama_diet_db or "Fasting" in nama_diet_db or "Intermittent" in nama_diet_db:
                kesimpulan = "⚠️ **BOLEH, TAPI DENGAN CATATAN/PENGAWASAN**"
                alasan_medis = f"Diet {nama_diet_db} bisa menurunkan berat badan cepat, namun fluktuasi jadwal makan yang ekstrem berisiko memicu hipoglikemia atau stres kortisol jika tidak diawasi dokter."
            else:
                kesimpulan = "ℹ️ **BOLEH DIAMBIL (NETRAL)**"
                alasan_medis = f"{nama_diet_db} secara umum aman bagi tubuh, namun pastikan Anda tetap membatasi asupan gula tambahan sesuai standar prediabetes."

        # Skenario B: Jika user berisiko TINGGI
        elif "Tinggi" in status_risiko:
            if "Karbohidrat" in nama_diet_db or "Low-Carb" in nama_diet_db:
                kesimpulan = "✅ **SANGAT DIREKOMENDASIKAN (UTAMA)**"
                alasan_medis = "Kondisi risiko tinggi memerlukan pembatasan ketat terhadap lonjakan glukosa darah harian. Diet ini adalah proteksi terbaik Anda saat ini."
            elif "Keto" in nama_diet_db:
                kesimpulan = "⚠️ **HARUS KONSULTASI DOKTER DAHULU**"
                alasan_medis = "Diet Keto ekstrem berisiko membebani ginjal dan profil lipid (kolesterol) Anda yang biasanya rentan pada pasien risiko tinggi diabetes."
            else:
                kesimpulan = "⚠️ **KURANG DIREKOMENDASIKAN**"
                alasan_medis = "Fokus Anda harus pada pemangkasan karbohidrat sederhana secara agresif, diet lain mungkin kurang efektif untuk menekan laju HbA1c Anda saat ini."

        # Skenario C: Jika user NORMAL
        else:
            kesimpulan = "✅ **BOLEH DAN AMAN DIAMBIL**"
            alasan_medis = f"Karena profil kesehatan Anda Normal, Anda dibebaskan mengambil pola diet {nama_diet_db} untuk tujuan kebugaran atau menjaga berat badan ideal harian."

        # 4. Susun pesan komprehensif ke user
        pesan = f"🤖 **Analisis Kelayakan Diet Terpersonalisasi:**\n\n" \
                f"📋 Kategori Anda: **{status_risiko}**\n" \
                f"🔍 Diet yang ditanyakan: **{nama_diet_db}**\n" \
                f"📢 Kesimpulan Pakar: {kesimpulan}\n\n" \
                f"💡 *Analisis Medis:* {alasan_medis}\n\n"
                
        if deskripsi_db:
            pesan += f"📖 *Catatan Database tentang {nama_diet_db}:* {deskripsi_db}"

        dispatcher.utter_message(text=pesan)
        return []