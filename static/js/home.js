/* ────────────────────────────
    STATE & VARIABEL GLOBAL
──────────────────────────── */
let allMenus = [];
let kaloriGlobal = 1500;
let frekGlobal = "3";
window.currentHealthData = null;
const userAktif = localStorage.getItem("userId");
const authEl = document.getElementById("auth-buttons");
const dashEl = document.getElementById("dashboard-kesehatan");
const guestEl = document.getElementById("hero-text-default");
const rekomEl = document.getElementById("rekomendasi-section");

// GUEST CONTROLLER
const btnCoba = document.getElementById("btn-coba-prediabeat");
if (btnCoba) {
    btnCoba.addEventListener("click", e => {
        e.preventDefault();
        alert("Silakan login terlebih dahulu untuk mengakses Chatbot!");
        location.href = "/login";
    });
}

// AUTH CHECK
if (!userAktif) {
    if (dashEl) dashEl.classList.add("hidden");
    if (rekomEl) rekomEl.classList.add("hidden");

    const profWrap = document.getElementById("wrapper-profil");
    if (profWrap) profWrap.classList.add("hidden");

    if (authEl) {
        authEl.innerHTML = `
            <a href="/login" class="btn-nav-in">Masuk</a>
            <a href="/signup" class="btn-nav-up">Daftar →</a>
        `;
    }
    if (guestEl) guestEl.style.display = "flex";
} else {
    init();
}

// INITIALIZATION
function init() {
    if (guestEl) guestEl.style.display = "none";
    if (dashEl) dashEl.classList.remove("hidden");
    if (rekomEl) rekomEl.classList.remove("hidden");

    const firstName = userAktif.split("@")[0];
    const nama = firstName.charAt(0).toUpperCase() + firstName.slice(1);

    renderProfileButton(nama);

    if (dashEl) dashEl.innerHTML = skelDash();
    if (rekomEl) rekomEl.innerHTML = skelRekom();

    fetch("/api/get_health_data", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ email: userAktif })
    })
        .then(r => r.json())
        .then(res => {
            let d = res.data || res.result || res;
            if (Array.isArray(d) && d.length) d = d[0];

            if (!d || Object.keys(d).length === 0) {
                console.warn("Data kesehatan kosong atau pengguna tidak valid.");
                return;
            }

            window.currentHealthData = d;
            frekGlobal = d.frekuensi || d.pola_makan || "3";
            const bmi = cleanNum(d.bmi) || 0;
            const tdee = cleanNum(d.tdee) || 0;

            let kal = cleanNum(d.target_kalori) ?? cleanNum(d.kalori) ?? cleanNum(d.bmr) ?? 1500;
            kaloriGlobal = kal;
            const risiko = cleanStr(d.status_risiko) || "Risiko Sedang";

            isiFormProfilPasti(d);

            const modalUserBaru = document.getElementById('modal-user-baru');
            if (modalUserBaru) {
                if (bmi === 0) {
                    modalUserBaru.style.display = 'flex';
                } else {
                    modalUserBaru.style.display = 'none';
                }
            }

            /* ────────────────────────────
                HITUNG MAKRO NUTRISI
            ──────────────────────────── */
            const karboGram = cleanNum(d.target_karbo) ?? Math.round((kal * 0.50) / 4);
            const proteinGram = cleanNum(d.target_protein) ?? Math.round((kal * 0.25) / 4);
            const lemakGram = cleanNum(d.target_lemak) ?? Math.round((kal * 0.25) / 9);

            if (dashEl) {
                let pantanganHTML = `<span style="color: #10B981; font-weight: 500; font-size: 13px;">🟢 Bebas / Tidak ada pantangan</span>`;
                const stringPantangan = String(d.pantangan || "").toLowerCase();

                const listCekPantangan = [
                    { key: 'seafood', label: '🦐 Seafood' },
                    { key: 'daging_merah', label: '🥩 Daging Merah' },
                    { key: 'susu', label: '🥛 Susu & Olahan' },
                    { key: 'manis', label: '🍩 Tinggi Gula' }
                ];

                const itemDitemukan = listCekPantangan.filter(p => stringPantangan.includes(p.key));

                if (itemDitemukan.length > 0) {
                    const badges = itemDitemukan.map(p => {
                        return `<span style="background: #FEE2E2; color: #991B1B; padding: 4px 10px; border-radius: 6px; font-size: 12px; font-weight: 600; border: 1px solid #FCA5A5;">${p.label}</span>`;
                    }).join(' ');

                    pantanganHTML = `<div style="display: flex; gap: 6px; flex-wrap: wrap; align-items: center;">${badges}</div>`;
                }

                dashEl.innerHTML = `
                    <div class="dash-card">
                        <div class="dash-top">
                            <div class="dash-ava">👋</div>
                            <div>
                                <div class="dash-name-text">Halo, ${nama}</div>
                                <div class="dash-sub-text">Program Pemantauan Prediabetes Anda</div>
                            </div>
                        </div>
                        <div class="risk-strip">
                            <span class="risk-lbl-text">Status Risiko</span>
                            <span class="risk-badge">${risiko}</span>
                        </div>

                        <div class="pantangan-strip">
                            <div style="font-size: 11px; color: #737373; font-weight: 700; margin-bottom: 6px; display: flex; align-items: center; gap: 4px; text-transform: uppercase; letter-spacing: 0.5px;">
                                🚫 Pantangan Makanan & Alergi
                            </div>
                            ${pantanganHTML}
                        </div>

                        <div class="metrics">
                            <div class="m-card">
                                <div class="m-lbl">BMI</div>
                                <div class="m-val">${bmi.toFixed(1)}</div>
                                <div class="m-unit">Indeks</div>
                            </div>
                            <div class="m-card">
                                <div class="m-lbl">TDEE</div>
                                <div class="m-val">${Math.round(tdee)}</div>
                                <div class="m-unit">kkal/hari</div>
                            </div>
                            <div class="m-card">
                                <div class="m-lbl">Target</div>
                                <div class="m-val">${Math.round(kal)}</div>
                                <div class="m-unit">kkal ideal</div>
                            </div>
                        </div>

                        <div class="macro-section">
                            <div class="macro-head">
                                <div class="macro-title">🍽️ Target Makro Harian</div>
                                <div class="macro-total">${Math.round(kal)} kkal total</div>
                            </div>
                            <div class="macro-grid">
                                <div class="macro-item carb">
                                    <div class="macro-item-head">
                                        <span class="macro-name">🍚 Karbo</span>
                                        <span class="macro-pct">50%</span>
                                    </div>
                                    <div class="macro-val">${karboGram}<span>g</span></div>
                                    <div class="macro-bar-track"><div class="macro-bar-fill" id="bar-carb" style="width:0%"></div></div>
                                </div>
                                <div class="macro-item protein">
                                    <div class="macro-item-head">
                                        <span class="macro-name">🍗 Protein</span>
                                        <span class="macro-pct">25%</span>
                                    </div>
                                    <div class="macro-val">${proteinGram}<span>g</span></div>
                                    <div class="macro-bar-track"><div class="macro-bar-fill" id="bar-protein" style="width:0%"></div></div>
                                </div>
                                <div class="macro-item fat">
                                    <div class="macro-item-head">
                                        <span class="macro-name">🥑 Lemak</span>
                                        <span class="macro-pct">25%</span>
                                    </div>
                                    <div class="macro-val">${lemakGram}<span>g</span></div>
                                    <div class="macro-bar-track"><div class="macro-bar-fill" id="bar-fat" style="width:0%"></div></div>
                                </div>
                            </div>
                        </div>

                        <div class="dash-btns">
                            <a href="/chatbot" class="dbtn dbtn-primary">💬 Konsultasi Bot</a>
                            <button class="dbtn dbtn-ghost" onclick="location.href='/program-diet'">PROGRAM DIET PILIHAN</button>
                        </div>

                        <div id="card-diet-aktif" style="margin-top: 15px;"></div>
                        <div id="card-diet-kosong" style="margin-top: 15px;"></div>
                    </div>`;

                // animate macro bars in next frame
                requestAnimationFrame(() => {
                    setTimeout(() => {
                        const bc = document.getElementById('bar-carb');
                        const bp = document.getElementById('bar-protein');
                        const bf = document.getElementById('bar-fat');
                        if (bc) bc.style.width = '50%';
                        if (bp) bp.style.width = '25%';
                        if (bf) bf.style.width = '25%';
                    }, 80);
                });
            }

            loadRekom(userAktif, kaloriGlobal, frekGlobal);
            cekDanMuatDietAktif();
        })
        .catch((err) => {
            console.error(err);
            if (dashEl) dashEl.innerHTML = `<div class="dash-card state-box"><span class="sicon">⚠️</span>Gagal memuat data kesehatan.</div>`;
        });
}

// PROGRAM DIET AKTIF
async function cekDanMuatDietAktif() {
    try {
        const response = await fetch('/api/get_diet_aktif', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ email: userAktif })
        });
        const res = await response.json();

        const cardAktif = document.getElementById('card-diet-aktif');
        const cardKosong = document.getElementById('card-diet-kosong');
        if (!cardAktif || !cardKosong) return;

        if (res.success && res.ada_diet) {
            const d = res.data || {};
            const targetKalori = Number(d.target_kalori) || 0;
            const namaDiet = d.nama_diet || 'Program Diet';
            const tglMulai = d.tanggal_mulai || '-';
            
            const hariBerjalan = d.hari_berjalan || 1;
            const totalHariDiet = d.total_hari_diet || 28;
            // Hitung persentase durasi program (hari berjalan / total hari)
            let programProgressPct = 0;
            if (totalHariDiet > 0) {
                programProgressPct = Math.min(100, Math.round((hariBerjalan / totalHariDiet) * 100));
            }
            // 🟢 1. LOGIKA DINAMIS KALORI & WARNA (YANG ANDA TANYAKAN)
            const totalKaloriMasuk = Number(d.total_kalori_masuk) || 0;
            const statusSurplus = totalKaloriMasuk > targetKalori;

            let progressPct = 0;
            if (targetKalori > 0) {
                progressPct = Math.min(100, Math.round((totalKaloriMasuk / targetKalori) * 100));
            }

            // Atur teks label di atas bar secara otomatis berdasarkan status kalori
            let labelKalori = `Asupan Kalori Hari Ini: <b>${totalKaloriMasuk.toLocaleString('id-ID')}</b> / ${targetKalori.toLocaleString('id-ID')} kkal`;
            if (statusSurplus) {
                const surplus = totalKaloriMasuk - targetKalori;
                labelKalori = `⚠️ <b>Kelebihan ${surplus.toLocaleString('id-ID')} kkal</b> dari target harian!`;
            }

            const karboG = Number(d.total_karbo) || 0;
            const proteinG = Number(d.total_protein) || 0;
            const lemakG = Number(d.total_lemak) || 0;

            // Render HTML Card Utama
            cardAktif.innerHTML = `
            <div class="diet-active-inner" style="cursor: pointer;" onclick="if(!event.target.closest('.btn-jurnal-trigger')) location.href='/program-diet'">
                <div class="diet-active-top">
                    <div class="diet-active-label"><span class="diet-active-pulse"></span>Program Diet Aktif</div>
                    <span class="diet-active-arrow">→</span>
                </div>
                <div id="home-nama-diet">${namaDiet}</div>
                
                <div class="diet-active-stats">
                    <div class="das-item">
                        <div class="das-lbl">Target Kalori</div>
                        <div class="das-val" id="home-kalori-diet">${targetKalori.toLocaleString('id-ID')} kkal</div>
                    </div>
                </div>

                <div class="diet-progress-wrap" style="margin-bottom: 12px;">
                    <div class="diet-progress-labels">
                        <span>📅 Timeline: <b>Hari ke-${hariBerjalan}</b> dari ${totalHariDiet} hari</span>
                        <span>${programProgressPct}% Selesai</span>
                    </div>
                    <div class="diet-progress-track" style="background: rgba(255,255,255,0.15);">
                        <div class="diet-progress-fill" id="diet-program-bar" style="width:0%; background-color: #60a5fa !important;"></div>
                    </div>
                </div>

                <div class="diet-progress-wrap">
                    <div class="diet-progress-labels">
                        <span>${labelKalori}</span>
                        <span>${progressPct}%</span>
                    </div>
                    <div class="diet-progress-track">
                        <div class="diet-progress-fill" id="diet-progress-bar" style="width:0%"></div>
                    </div>
                    <div style="font-size:.62rem;color:rgba(255,255,255,.65);margin-top:5px;">🏁 Mulai sejak <span id="home-tgl-diet">${tglMulai}</span></div>
                </div>

                <div class="diet-macro-row">
                    <div class="diet-macro-pill"><div class="diet-macro-pill-val">${karboG}g</div><div class="diet-macro-pill-lbl">Karbo</div></div>
                    <div class="diet-macro-pill"><div class="diet-macro-pill-val">${proteinG}g</div><div class="diet-macro-pill-lbl">Protein</div></div>
                    <div class="diet-macro-pill"><div class="diet-macro-pill-val">${lemakG}g</div><div class="diet-macro-pill-lbl">Lemak</div></div>
                </div>

               <div style="margin-top: 15px; padding-top: 12px; border-top: 1px solid rgba(255,255,255,0.2);">
                    <button type="button" class="btn-jurnal-trigger" onclick="bukaModalJurnal(event)" style="width: 100%; background: #ffffff; color: #059669; border: none; padding: 10px; border-radius: 8px; font-weight: 700; font-size: 13px; cursor: pointer; display: flex; align-items: center; justify-content: center; gap: 8px; box-shadow: 0 2px 4px rgba(0,0,0,0.05); transition: 0.2s;">
                        📝 Catat Progress & Aktivitas Hari Ini
                    </button>
                </div>
                
                <div style="margin-top: 12px; margin-bottom: 5px;">
                    <button type="button" class="btn-analytics" onclick="event.stopPropagation(); location.href='/progress_diet';" style="width: 100%; background: rgba(255,255,255,0.15); color: #ffffff; border: 1px solid rgba(255,255,255,0.3); padding: 10px; border-radius: 8px; font-weight: 600; font-size: 13px; cursor: pointer; display: flex; align-items: center; justify-content: center; gap: 8px; transition: 0.2s;">
                        📊 Lihat Analisis Progress Lengkap
                    </button>
                </div>
            </div>`;
            cardAktif.style.display = 'block';
            cardKosong.style.display = 'none';
            cardKosong.innerHTML = '';

            // 🟢 ANIMASI BAR & PEWARNAAN OTOMATIS
            // 🟢 PERBAIKAN ANIMASI BAR & PEWARNAAN AGAR PASTI MERAH NYALA
            // ANIMASI KEDUA BAR
            requestAnimationFrame(() => {
                setTimeout(() => {
                    // 1. Jalankan animasi bar program jangka panjang
                    const programBar = document.getElementById('diet-program-bar');
                    if (programBar) programBar.style.width = programProgressPct + '%';

                    // 2. Jalankan animasi bar kalori harian
                    const bar = document.getElementById('diet-progress-bar');
                    if (bar) {
                        bar.style.width = progressPct + '%';
                        if (statusSurplus) {
                            bar.style.setProperty('background', '#ef4444', 'important');
                            bar.style.setProperty('background-color', '#ef4444', 'important');
                        } else {
                            bar.style.setProperty('background', '#34d399', 'important');
                            bar.style.setProperty('background-color', '#34d399', 'important');
                        }
                    }
                }, 100);
            });
        } else {
            cardAktif.style.display = 'none';
            cardAktif.innerHTML = '';
            cardKosong.style.display = 'block';
            cardKosong.innerHTML = `
                <div class="empty-diet-icon">🥗</div>
                <div class="empty-diet-title">Program Diet Belum Dipilih</div>
                <div class="empty-diet-desc">Optimalkan kontrol gula darah Anda dengan memilih satu dari program diet rekomendasi pakar medis.</div>
                <a href="/program-diet" class="empty-diet-cta">Pilih Program Sekarang <span>→</span></a>
            `;
            cardKosong.onclick = (e) => {
                if (e.target.closest('a')) return;
                location.href = '/program-diet';
            };
        }
    } catch (error) {
        console.error("Gagal sinkronisasi data diet aktif:", error);
    }
}

function tutupBanner() {
    const banner = document.getElementById('welcome-banner');
    if (banner) {
        banner.style.display = 'none';
    }
}


// Fungsi untuk mendaftar program diet baru
function pilihProgramDiet(namaDietDipilih, durasiDipilih) {
    
    // Kirim data ke API Python yang sudah kita perbaiki
    fetch('/api/pilih_program_diet', {
        method: 'POST',
        headers: {
            'Content-Type': 'application/json'
        },
        body: JSON.stringify({
            nama_diet: namaDietDipilih,
            durasi: durasiDipilih // Contoh mengirim: "4 Minggu"
        })
    })
    .then(response => {
        // Kita tangkap status respons dan body JSON-nya
        return response.json().then(data => ({
            status: response.status,
            body: data
        }));
    })
    .then(res => {
        if (res.status === 200) {
            // Jika sukses (Belum ada diet aktif)
            alert(res.body.message);
            window.location.reload(); // Refresh halaman untuk memperbarui status
        } else if (res.status === 400) {
            // Jika ditolak oleh Python (Seperti gambar console log status 400 Anda!)
            alert("Pendaftaran Dagal:\n" + res.body.message);
        } else {
            // Antisipasi jika ada error tidak terduga lainnya
            alert("Terjadi kesalahan pada sistem.");
        }
    })
    .catch(err => {
        console.error("Gagal sync ke Neo4j:", err);
        alert("Gagal terhubung ke server.");
    });
}

/* ──────────────────────────────────────────
   LOGIKA MODAL JURNAL HARIAN & AKTIVITAS
   ────────────────────────────────────────── */

// 1. Membuka Modal Pop-up
function bukaModalJurnal(event) {
    event.stopPropagation(); // Mencegah bentrok dengan link halaman card induk
    const modal = document.getElementById('modal-jurnal-harian');
    if (modal) {
        modal.style.display = 'flex';
        document.body.style.overflow = 'hidden'; // Kunci scroll layar belakang
    }
}

// 2. Menutup Modal Pop-up
function tutupModalJurnal() {
    const modal = document.getElementById('modal-jurnal-harian');
    if (modal) {
        modal.style.display = 'none';
        document.body.style.overflow = ''; // Aktifkan kembali scroll
    }
}

// 3. Menyimpan Data Form Jurnal ke API Backend
function simpanJurnalLengkap(event) {
    event.preventDefault();

    // Mengambil value dari tiap input form
    const dataJurnal = {
    email: userAktif,
    tanggal: new Date().toLocaleDateString('sv-SE'), // Memperbaiki bug tanggal UTC
    sarapan: document.getElementById('jurnal-sarapan').value.trim(),
    makan_siang: document.getElementById('jurnal-siang').value.trim(),
    makan_malam: document.getElementById('jurnal-malam').value.trim(),
    camilan: document.getElementById('jurnal-camilan').value.trim(),
    
    // --- Kirim detail olahraga agar kalori terbakar tidak lagi 0 kkal ---
    aktivitas: document.getElementById('jurnal-aktivitas').value.trim(), 
    subtipe_aktivitas: document.getElementById('jurnal-subtipe')?.value.trim() || "Umum",
    durasi_menit: parseInt(document.getElementById('jurnal-durasi')?.value) || 0
    };

    // Validasi minimal ada satu kolom terisi
    if (!dataJurnal.sarapan && !dataJurnal.makan_siang && !dataJurnal.makan_malam && !dataJurnal.camilan && !dataJurnal.aktivitas) {
        alert("Mohon isi minimal salah satu log makanan atau aktivitas Anda hari ini!");
        return;
    }

    // Kirim data ke API server Anda
    fetch('/api/save_daily_journal', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(dataJurnal)
    })
    .then(r => r.json())
    .then(res => {
        if (res.success || res.status === "success") {
            alert("Harika! Jurnal makanan dan aktivitas harian Anda berhasil disimpan.");
            document.getElementById('form-jurnal-diet').reset(); // Bersihkan isi form
            tutupModalJurnal();
        } else {
            alert("Gagal menyimpan jurnal: " + (res.message || "Terjadi kesalahan server"));
        }
    })
    .catch(err => {
        console.error("Error saving journal:", err);
        alert("Terjadi kendala jaringan saat menyimpan data.");
    });
}

// Menutup modal otomatis jika user klik area luar/abu-abu kotak pop-up
document.addEventListener('DOMContentLoaded', () => {
    const modalJurnal = document.getElementById('modal-jurnal-harian');
    if (modalJurnal) {
        modalJurnal.addEventListener('click', (e) => {
            if (e.target === modalJurnal) tutupModalJurnal();
        });
    }
});

// NAV PROFILE DROPDOWN
function renderProfileButton(namaPendek) {
    if (!authEl) return;
    authEl.innerHTML = `
        <div style="position: relative; display: inline-block;">
            <button id="profile-dropdown-btn" style="display: flex; align-items: center; gap: 8px; background: #F0FDF4; border: 1px solid rgba(16, 185, 129, 0.25); color: #166534; padding: 6px 14px; border-radius: 8px; font-weight: 600; font-size: 0.85rem; cursor: pointer; transition: all 0.2s;">
                <span>👤 Hi, ${namaPendek}</span>
                <span style="font-size: 10px; transition: transform 0.2s;" id="dropdown-arrow">▼</span>
            </button>
            <div id="profile-dropdown-menu" style="display: none; position: absolute; right: 0; top: calc(100% + 8px); background: white; border: 1px solid #E5E7EB; border-radius: 8px; box-shadow: 0 4px 6px -1px rgba(0,0,0,0.1); min-width: 180px; z-index: 1000; overflow: hidden;">
                <div style="padding: 10px 14px; border-bottom: 1px solid #F3F4F6; font-size: 0.75rem; color: #9CA3AF; word-break: break-all;">${userAktif}</div>
                <a href="javascript:void(0)" onclick="bukaHalamanProfil()" style="display: block; padding: 10px 14px; color: #1F2937; text-decoration: none; font-size: 0.85rem;">📂 Lihat Profil</a>
                <hr style="border: 0; border-top: 1px solid #F3F4F6; margin: 0;">
                <button id="btn-logout" style="display: flex; width: 100%; text-align: left; padding: 10px 14px; background: none; border: none; color: #DC2626; font-weight: 600; font-size: 0.85rem; cursor: pointer; align-items: center; gap: 6px;">🚪 Keluar</button>
            </div>
        </div>`;

    const dropBtn = document.getElementById("profile-dropdown-btn");
    const dropMenu = document.getElementById("profile-dropdown-menu");
    const dropArrow = document.getElementById("dropdown-arrow");

    if (dropBtn && dropMenu && dropArrow) {
        dropBtn.addEventListener("click", (e) => {
            e.stopPropagation();
            const isOpen = dropMenu.style.display === "block";
            dropMenu.style.display = isOpen ? "none" : "block";
            dropArrow.style.transform = isOpen ? "rotate(0deg)" : "rotate(180deg)";
        });
        document.addEventListener("click", () => {
            dropMenu.style.display = "none";
            dropArrow.style.transform = "rotate(0deg)";
        });
    }

    const logoutBtn = document.getElementById("btn-logout");
    if (logoutBtn) {
        logoutBtn.addEventListener("click", () => {
            if (confirm("Yakin ingin keluar dari akun Anda?")) {
                localStorage.removeItem("userId");
                location.href = "/logout";
            }
        });
    }
}

// NAVIGATION VIEW CONTROL
function bukaHalamanProfil() {
    if (document.getElementById("wrapper-dashboard")) document.getElementById("wrapper-dashboard").classList.add("hidden");
    if (document.getElementById("wrapper-profil")) document.getElementById("wrapper-profil").classList.remove("hidden");
    if (window.currentHealthData) isiFormProfilPasti(window.currentHealthData);
}

function kembaliKeDashboard() {
    if (document.getElementById("wrapper-profil")) document.getElementById("wrapper-profil").classList.add("hidden");
    if (document.getElementById("wrapper-dashboard")) document.getElementById("wrapper-dashboard").classList.remove("hidden");
}

function isiFormProfilPasti(d) {
    setTimeout(() => {
        const elUsia = document.getElementById("profile-usia");
        const elBerat = document.getElementById("profile-berat");
        const elTinggi = document.getElementById("profile-tinggi");

        if (elUsia) elUsia.value = d.usia ?? "";
        if (elBerat) elBerat.value = d.berat_badan ?? d.berat ?? "";
        if (elTinggi) elTinggi.value = d.tinggi_badan ?? d.tinggi ?? "";

        const stringPantangan = String(d.pantangan || "").toLowerCase();

        document.querySelectorAll(".pantangan-check").forEach(cb => {
            const keyVal = cb.value.toLowerCase();
            cb.checked = stringPantangan.includes(keyVal);
        });
    }, 100);
}

const formProfil = document.getElementById("form-biodata-kesehatan");
    if (formProfil) {
        formProfil.addEventListener("submit", function (e) {
            e.preventDefault();

            const usia = parseInt(document.getElementById("profile-usia").value) || 0;
            const berat = parseFloat(document.getElementById("profile-berat").value) || 0;
            const tinggi = parseFloat(document.getElementById("profile-tinggi").value) || 0;
            
            // Ambil input gender & aktivitas dari HTML (pastikan ID-nya sesuai di HTML Anda)
            const genderEl = document.getElementById("profile-gender");
            const aktivitasEl = document.getElementById("profile-aktivitas");
            
            const gender = genderEl ? genderEl.value : "wanita"; 
            const tingkatAktivitas = aktivitasEl ? aktivitasEl.value : "sedentary"; 

            const pantanganTerpilih = [];
            document.querySelectorAll(".pantangan-check:checked").forEach(cb => {
                pantanganTerpilih.push(cb.value);
            });

            // Kirim DATA MENTAH ke Python agar dihitung secara dinamis & adil
            const updatedData = {
                email: userAktif, // Disamakan menjadi 'email' agar dibaca oleh Flask
                usia: usia,
                berat_badan: berat,
                tinggi_badan: tinggi,
                gender: gender,             // 'pria' atau 'wanita'
                aktivitas_fisik: tingkatAktivitas, // 'sedentary', 'ringan', 'sedang', 'berat'
                pantangan: pantanganTerpilih
            };

            // Menembak ke API baru kita yang bertugas memproses data kuesioner/health profil
            fetch("/api/update-health", {
                method: "POST",
                headers: { "Content-Type": "application/json" },
                body: JSON.stringify(updatedData)
            })
            .then(r => r.json())
            .then(res => {
                if (res.status === "sukses" || res.status === "success") {
                    alert("Data profil kesehatan berhasil diperbarui secara akurat!");
                    if (typeof init === "function") init();
                    if (typeof kembaliKeDashboard === "function") kembaliKeDashboard();
                } else {
                    alert("Gagal memperbarui data: " + res.pesan);
                }
            })
            .catch(err => {
                console.error(err);
                alert("Terjadi gangguan koneksi ke server.");
            });
        });
    }

// LOAD RECOMMENDATION MENUS
function loadRekom(email, kal, frek) {
    if (!rekomEl) return;

    // ⚠️ PERBAIKAN UTAMA: Periksa 'email' dan 'userEmail' agar kebal dari salah nama key storage
    let emailAman = email || 
                    localStorage.getItem('email') || 
                    localStorage.getItem('userEmail') || 
                    sessionStorage.getItem('email') || 
                    sessionStorage.getItem('userEmail');
                    
    let frekAman = frek || localStorage.getItem('frekuensiMakan') || '3';
    let kalAman = kal || localStorage.getItem('targetKalori') || 1800;

    // Cek apakah string bernilai kosong, null, atau undefined
    if (!emailAman || emailAman === "undefined" || emailAman === "null" || emailAman.trim() === "") {
        console.warn("⏳ Email belum siap saat login awal, menunda inisialisasi menu...");
        setTimeout(() => loadRekom(email, kal, frek), 300);
        return;
    }

    rekomEl.innerHTML = skelRekom();

    console.log("🚀 Menembak API Rekomendasi untuk:", emailAman);

    fetch("/api/get_rekomendasi", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        // Gunakan variabel aman yang sudah divalidasi
        body: JSON.stringify({ email: emailAman, target_kalori: kalAman, frekuensi: frekAman })
        })
        .then(r => {
            if (!r.ok) throw new Error("Server error " + r.status);
            return r.json();
        })
        .then(res => {
            allMenus = res.foods || res.daftar_menu_neo4j || res.data || [];
            if (!allMenus.length) {
                rekomEl.innerHTML = `<div class="state-box">Belum ada rekomendasi menu makanan.</div>`;
                return;
            }
            renderRekom();
        })
        .catch((err) => {
            console.error("🔴 Detail Error Fetch:", err);
            rekomEl.innerHTML = `<div class="state-box" style="color:#DC2626;">Gagal memuat rekomendasi menu. Silakan cek koneksi database.</div>`;
        });
}

window.refreshMenuSaja = () => loadRekom(userAktif, kaloriGlobal, frekGlobal);

const FILTER_LABELS = { pagi: '🌅 Pagi', siang: '☀️ Siang', malam: '🌙 Malam', camilan: '🍎 Camilan' };
let activeFilters = new Set(['pagi', 'siang', 'malam', 'camilan']);

function renderRekom() {
    if (!rekomEl) return;
    rekomEl.innerHTML = `
            <div class="rekom-head">
                <div class="rekom-title">🥗 Jadwal Makan Hari Ini</div>
                <button class="btn-refresh" onclick="window.refreshMenuSaja()">🔄 Ganti Menu</button>
            </div>
            <div class="filter-bar" id="filter-bar">
                ${Object.entries(FILTER_LABELS).map(([k, v]) => `
                <label class="ftag ${activeFilters.has(k) ? 'active' : ''}">
                    <input type="checkbox" ${activeFilters.has(k) ? 'checked' : ''} value="${k}" onchange="toggleFilter('${k}',this.checked)" style="display:none;">
                    ${v}
                </label>`).join('')}
            </div>
            <div id="food-grid-container"></div>`;
    applyFilter();
}


// Fungsi untuk membuka modal dan mengisi datanya secara otomatis
window.openModal = function(itemString) {
    try {
        // Mengubah kembali string JSON aman menjadi Object JavaScript
        const item = JSON.parse(itemString);
        
        // Isi data ke elemen-elemen di dalam modal
        document.getElementById('modal-title').innerText = item.nama_makanan || item.nama || 'Menu Sehat';
        document.getElementById('modal-cal').innerText = `🔥 ${Math.round(item.kalori || 0)} kkal`;
        document.getElementById('modal-karbo').innerText = `${Math.round(item.karbohidrat || 0)}g`;
        document.getElementById('modal-protein').innerText = `${Math.round(item.protein || 0)}g`;
        document.getElementById('modal-lemak').innerText = `${Math.round(item.lemak || 0)}g`;
        
        // Tampilkan modal di layar
        const modal = document.getElementById('foodModal');
        modal.style.display = 'flex';
    } catch (error) {
        console.error("Gagal membuka modal, data JSON tidak valid:", error);
    }
}

// Fungsi untuk menutup modal
window.closeModal = function() {
    document.getElementById('foodModal').style.display = 'none';
}

window.toggleFilter = (key, checked) => {
    checked ? activeFilters.add(key) : activeFilters.delete(key);
    document.querySelectorAll('#filter-bar .ftag').forEach(el => {
        const val = el.querySelector('input').value;
        el.classList.toggle('active', activeFilters.has(val));
    });
    applyFilter();
};

function applyFilter() {
    const container = document.getElementById('food-grid-container');
    if (!container) return;

    const filtered = allMenus.filter(item => {
        const w = String(item.waktu_makan || item.jadwal || "").toLowerCase();

        if (activeFilters.has('pagi') && (w.includes('pagi') || w.includes('sarapan'))) return true;
        if (activeFilters.has('siang') && w.includes('siang')) return true;
        if (activeFilters.has('malam') && w.includes('malam')) return true;
        if (activeFilters.has('camilan') && (w.includes('camilan') || w.includes('selingan') || w.includes('sore') || w.includes('snack'))) return true;

        if (!w) return true;
        return false;
    });

    if (!filtered.length) {
        container.innerHTML = `<div class="state-box">Pilih minimal satu jadwal makan atau data menu tidak cocok.</div>`;
        return;
    }
    container.innerHTML = `<div class="food-grid">${filtered.map(foodCard).join('')}</div>`;
}

function foodCard(item) {
    const w = String(item.waktu_makan || "").toLowerCase();
    const emoji = (w.includes('pagi') || w.includes('sarapan')) ? '🍳' : w.includes('siang') ? '🍱' : w.includes('malam') ? '🍲' : '🍎';
    const img = item.gambar || item.image || item.hot_link || '';
    
    // String escaping aman dari crash karakter khusus/tanda petik
    const safeJsonString = JSON.stringify(item)
        .replace(/\\/g, '\\\\')
        .replace(/'/g, "\\'")   
        .replace(/"/g, '&quot;');

    let gradeMakanan = item.grade || item.diet_grade || item.status_glikemik || item.glycemic_grade || "Grade B";
    let badgeStyle = "font-size: 10px; font-weight: bold; padding: 2px 6px; border-radius: 4px;";
    if (gradeMakanan.includes("A")) badgeStyle += " color: #065f46; background: #d1fae5;";
    else if (gradeMakanan.includes("B")) badgeStyle += " color: #9a3412; background: #ffedd5;";
    else badgeStyle += " color: #991b1b; background: #fee2e2;";

    // 💡 AMBIL DATA MAKRO DENGAN FALLBACK AMAN
    const karbo = Math.round(item.karbohidrat || 0);
    const protein = Math.round(item.protein || 0);
    const lemak = Math.round(item.lemak || 0);

    return `
        <div class="food-card" onclick="openModal('${safeJsonString}')" style="cursor: pointer;">
            <div class="food-img-wrap">
                <div class="food-img-fallback">${emoji}</div>
                ${img ? `<img src="${img}" alt="${item.nama_makanan || item.nama}" onerror="this.src='https://placehold.co/100x100?text=No+Image'">` : ''}
                <span class="food-waktu-tag">${item.waktu_makan || 'Umum'}</span>
            </div>
            <div class="food-body">
                <div style="display: flex; justify-content: space-between; align-items: center; margin-bottom: 6px;">
                    <div class="food-kat">${item.kategori || 'Umum'}</div>
                    <span style="${badgeStyle}">${gradeMakanan}</span>
                </div>
                <div class="food-title" style="font-weight: 600; font-size: 14px; margin-bottom: 6px; color: #1F2937;">
                    ${item.nama_makanan || item.nama || 'Menu Sehat'}
                </div>
                
                <div class="food-cal" style="font-weight: bold; color: #DC2626; font-size: 13px; margin-bottom: 8px;">
                    🔥 ${Math.round(item.kalori || 0)} kkal
                </div>

                <div class="macro-grid" style="display: grid; grid-template-columns: repeat(3, 1fr); gap: 8px; border-top: 1px solid #F3F4F6; padding-top: 8px; margin-top: 8px;">
    
                <div style="background: #EFF6FF; padding: 6px; border-radius: 6px; display: flex; flex-direction: column; align-items: center; text-align: center;">
                    <span style="font-size: 10px; color: #1E40AF; font-weight: 600; text-transform: uppercase;">🍞 Karbo</span>
                    <span style="font-size: 13px; font-weight: 700; color: #1E40AF; margin-top: 2px;">${karbo}g</span>
                </div>

                <div style="background: #FEF2F2; padding: 6px; border-radius: 6px; display: flex; flex-direction: column; align-items: center; text-align: center;">
                    <span style="font-size: 10px; color: #991B1B; font-weight: 600; text-transform: uppercase;">🥩 Pro</span>
                    <span style="font-size: 13px; font-weight: 700; color: #991B1B; margin-top: 2px;">${protein}g</span>
                </div>

                <div style="background: #FEF3C7; padding: 6px; border-radius: 6px; display: flex; flex-direction: column; align-items: center; text-align: center;">
                    <span style="font-size: 10px; color: #92400E; font-weight: 600; text-transform: uppercase;">🥑 Lemak</span>
                    <span style="font-size: 13px; font-weight: 700; color: #92400E; margin-top: 2px;">${lemak}g</span>
                </div>

            </div>
                </div>
        </div>`;
}

/* ────────────────────────────
    BUILT-IN HELPERS & SKELETONS
──────────────────────────── */
function cleanNum(val) {
    if (val === null || val === undefined) return null;
    const n = Number(val);
    return isNaN(n) ? null : n;
}

function cleanStr(val) {
    return val ? String(val).trim() : "";
}

function skelDash() {
    return `<div class="dash-card" style="padding:25px; text-align:center; color:#6B7280;">⏳ Menyiapkan data pemantauan diabetes Anda...</div>`;
}

function skelRekom() {
    return `<div style="padding:40px; text-align:center; color:#6B7280;">⏳ Mengalkulasi rekomendasi menu makanan ideal...</div>`;
}

function pindahKeHalamanScan() {
    // Mengarahkan langsung ke nama file HTML scan Anda
    window.location.href = "scan.html"; 
}