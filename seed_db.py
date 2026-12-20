"""Membuat database SQLite berisi data sensor simulasi (data/kebun.db)."""
import random
import sqlite3
from datetime import datetime, timedelta
from pathlib import Path

DB_PATH = Path(__file__).parent / "data" / "kebun.db"
random.seed(42)  # supaya hasilnya selalu sama

# id, nama, jenis, lokasi, suhu_min, suhu_max
TANAMAN = [
    (1, "Cabai Rawit", "sayuran buah", "Balkon", 24, 30),
    (2, "Tomat Cherry", "sayuran buah", "Teras", 21, 29),
    (3, "Kangkung", "sayuran daun", "Rak depan rumah", 25, 32),
    (4, "Basil", "herbal", "Jendela dapur", 20, 30),
]

# Skenario simulasi 7 hari: (kelembapan awal, akhir, suhu dasar, lux puncak)
SKENARIO = {
    1: (55, 24, 31, 40000),  # cabai: makin kering, agak panas
    2: (48, 52, 27, 30000),  # tomat: normal
    3: (60, 78, 28, 17000),  # kangkung: terlalu basah
    4: (45, 40, 25, 5000),   # basil: kurang cahaya
}
JAM = (8, 12, 16)  # tiga pembacaan per hari
FAKTOR_SUHU = {8: -3, 12: 3, 16: 1}
FAKTOR_LUX = {8: 0.5, 12: 1.0, 16: 0.7}
HARI = 7


def buat_db() -> None:
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    if DB_PATH.exists():
        DB_PATH.unlink()
    con = sqlite3.connect(DB_PATH)
    cur = con.cursor()
    cur.executescript(
        """
        CREATE TABLE tanaman (
            id INTEGER PRIMARY KEY, nama TEXT, jenis TEXT, lokasi TEXT,
            suhu_min REAL, suhu_max REAL
        );
        CREATE TABLE sensor_log (
            id INTEGER PRIMARY KEY AUTOINCREMENT, tanaman_id INTEGER,
            waktu TEXT, kelembapan_tanah REAL, suhu_c REAL, cahaya_lux REAL
        );
        CREATE TABLE jadwal (
            id INTEGER PRIMARY KEY AUTOINCREMENT, tanaman_id INTEGER,
            tugas TEXT, tanggal TEXT, selesai INTEGER
        );
        """
    )
    cur.executemany("INSERT INTO tanaman VALUES (?,?,?,?,?,?)", TANAMAN)

    hari_ini = datetime.now().replace(minute=0, second=0, microsecond=0)
    total = HARI * len(JAM)
    for tid, (m0, m1, suhu, lux) in SKENARIO.items():
        i = 0
        for d in range(HARI - 1, -1, -1):
            for jam in JAM:
                waktu = (hari_ini - timedelta(days=d)).replace(hour=jam)
                frac = i / (total - 1)
                lembap = m0 + (m1 - m0) * frac + random.uniform(-2, 2)
                t = suhu + FAKTOR_SUHU[jam] + random.uniform(-1, 1)
                cahaya = lux * FAKTOR_LUX[jam] * random.uniform(0.9, 1.1)
                cur.execute(
                    "INSERT INTO sensor_log (tanaman_id, waktu, kelembapan_tanah,"
                    " suhu_c, cahaya_lux) VALUES (?,?,?,?,?)",
                    (tid, waktu.strftime("%Y-%m-%d %H:%M"), round(lembap, 1),
                     round(t, 1), round(cahaya)),
                )
                i += 1

    def tgl(selisih: int) -> str:
        return (hari_ini + timedelta(days=selisih)).strftime("%Y-%m-%d")

    jadwal = [
        (1, "Siram sampai air menetes dari pot", tgl(0), 0),
        (1, "Pupuk NPK encer", tgl(2), 0),
        (2, "Pasang ajir penopang batang", tgl(1), 0),
        (2, "Pupuk POC", tgl(5), 0),
        (3, "Panen kangkung (potong 3-5 cm dari pangkal)", tgl(3), 0),
        (4, "Pindahkan ke tempat lebih terang", tgl(0), 0),
        (4, "Pangkas pucuk basil", tgl(1), 0),
        (2, "Cek hama di bawah daun", tgl(-2), 1),
    ]
    cur.executemany(
        "INSERT INTO jadwal (tanaman_id, tugas, tanggal, selesai) VALUES (?,?,?,?)",
        jadwal,
    )
    con.commit()
    con.close()
    print(f"Database simulasi dibuat: {DB_PATH}")


if __name__ == "__main__":
    buat_db()
