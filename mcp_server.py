"""MCP server Kebun Pintar: tool untuk membaca data sensor dari SQLite (data simulasi)."""
import json
import os
import sqlite3
from pathlib import Path

try:  # mcp versi 2.x
    from mcp.server.mcpserver import MCPServer as FastMCP
except ImportError:  # mcp versi 1.x
    from mcp.server.fastmcp import FastMCP

DB_PATH = Path(os.getenv("KEBUN_DB", Path(__file__).parent / "data" / "kebun.db"))

mcp = FastMCP("kebun-pintar")


# ---------- fungsi bantu (tidak jadi tool) ----------
def _koneksi() -> sqlite3.Connection:
    if not DB_PATH.exists():
        raise FileNotFoundError(
            f"Database {DB_PATH.name} belum ada. Jalankan: python seed_db.py"
        )
    con = sqlite3.connect(DB_PATH)
    con.row_factory = sqlite3.Row
    return con


def _cari_tanaman(con: sqlite3.Connection, nama: str):
    """Cari tanaman berdasarkan sebagian nama (tidak peduli huruf besar/kecil)."""
    return con.execute(
        "SELECT * FROM tanaman WHERE lower(nama) LIKE ?", (f"%{nama.strip().lower()}%",)
    ).fetchone()


def _tidak_ketemu(con: sqlite3.Connection, nama: str) -> str:
    daftar = [r["nama"] for r in con.execute("SELECT nama FROM tanaman")]
    return json.dumps(
        {"ditemukan": False,
         "pesan": f"Tanaman '{nama}' tidak ada di data kebun.",
         "tanaman_yang_tersedia": daftar},
        ensure_ascii=False,
    )


def status_kelembapan(v: float) -> str:
    if v < 30:
        return "kering (perlu disiram)"
    if v <= 60:
        return "ideal"
    if v <= 70:
        return "agak basah (tunggu dulu)"
    return "terlalu basah (tahan penyiraman)"


def status_suhu(v: float, tmin: float, tmax: float) -> str:
    if v < tmin:
        return f"di bawah rentang ideal {tmin:.0f}-{tmax:.0f} C"
    if v > tmax:
        return f"di atas rentang ideal {tmin:.0f}-{tmax:.0f} C (panas)"
    return f"ideal ({tmin:.0f}-{tmax:.0f} C)"


def status_cahaya(v: float) -> str:
    if v < 8000:
        return "kurang cahaya"
    if v <= 20000:
        return "cukup"
    return "terang"


# ---------- tool MCP ----------
@mcp.tool()
def daftar_tanaman() -> str:
    """Tampilkan semua tanaman di kebun beserta lokasinya."""
    con = _koneksi()
    baris = [dict(r) for r in con.execute(
        "SELECT nama, jenis, lokasi FROM tanaman ORDER BY id")]
    con.close()
    return json.dumps({"tanaman": baris, "catatan": "data simulasi"}, ensure_ascii=False)


@mcp.tool()
def baca_sensor_terbaru(nama_tanaman: str) -> str:
    """Baca kondisi terbaru sebuah tanaman: kelembapan tanah, suhu, dan cahaya,
    lengkap dengan status (kering/ideal/basah, dsb). Contoh nama: Cabai Rawit."""
    con = _koneksi()
    t = _cari_tanaman(con, nama_tanaman)
    if t is None:
        hasil = _tidak_ketemu(con, nama_tanaman)
        con.close()
        return hasil
    r = con.execute(
        "SELECT * FROM sensor_log WHERE tanaman_id=? ORDER BY waktu DESC LIMIT 1",
        (t["id"],),
    ).fetchone()
    con.close()
    if r is None:
        return json.dumps({"ditemukan": True, "pesan": "Belum ada data sensor."},
                          ensure_ascii=False)
    return json.dumps({
        "ditemukan": True,
        "tanaman": t["nama"],
        "lokasi": t["lokasi"],
        "waktu": r["waktu"],
        "kelembapan_tanah_persen": r["kelembapan_tanah"],
        "status_kelembapan": status_kelembapan(r["kelembapan_tanah"]),
        "suhu_c": r["suhu_c"],
        "status_suhu": status_suhu(r["suhu_c"], t["suhu_min"], t["suhu_max"]),
        "cahaya_lux": r["cahaya_lux"],
        "status_cahaya": status_cahaya(r["cahaya_lux"]),
        "catatan": "data simulasi",
    }, ensure_ascii=False)


@mcp.tool()
def tren_sensor(nama_tanaman: str, hari: int = 3) -> str:
    """Ringkas tren sensor sebuah tanaman selama beberapa hari terakhir
    (rata-rata, terendah, tertinggi, dan arah kelembapan naik/turun)."""
    hari = max(1, min(int(hari), 7))
    con = _koneksi()
    t = _cari_tanaman(con, nama_tanaman)
    if t is None:
        hasil = _tidak_ketemu(con, nama_tanaman)
        con.close()
        return hasil
    baris = con.execute(
        "SELECT * FROM sensor_log WHERE tanaman_id=? ORDER BY waktu DESC LIMIT ?",
        (t["id"], hari * 3),
    ).fetchall()
    con.close()
    if not baris:
        return json.dumps({"ditemukan": True, "pesan": "Belum ada data sensor."},
                          ensure_ascii=False)
    baris = list(reversed(baris))  # urut dari lama ke baru
    lembap = [b["kelembapan_tanah"] for b in baris]
    suhu = [b["suhu_c"] for b in baris]
    lux = [b["cahaya_lux"] for b in baris]
    selisih = lembap[-1] - lembap[0]
    arah = "naik" if selisih > 3 else "turun" if selisih < -3 else "stabil"
    return json.dumps({
        "ditemukan": True,
        "tanaman": t["nama"],
        "periode": f"{baris[0]['waktu']} sampai {baris[-1]['waktu']}",
        "jumlah_pembacaan": len(baris),
        "kelembapan_persen": {"rata2": round(sum(lembap) / len(lembap), 1),
                              "min": min(lembap), "maks": max(lembap),
                              "arah": arah, "perubahan": round(selisih, 1)},
        "suhu_c": {"rata2": round(sum(suhu) / len(suhu), 1),
                   "min": min(suhu), "maks": max(suhu)},
        "cahaya_lux": {"rata2": round(sum(lux) / len(lux)),
                       "min": min(lux), "maks": max(lux)},
        "catatan": "data simulasi",
    }, ensure_ascii=False)


@mcp.tool()
def cek_jadwal(nama_tanaman: str = "") -> str:
    """Lihat tugas perawatan yang belum selesai. Kosongkan nama untuk semua tanaman."""
    con = _koneksi()
    if nama_tanaman.strip():
        t = _cari_tanaman(con, nama_tanaman)
        if t is None:
            hasil = _tidak_ketemu(con, nama_tanaman)
            con.close()
            return hasil
        filt, arg = "AND j.tanaman_id = ?", (t["id"],)
    else:
        filt, arg = "", ()
    baris = [dict(r) for r in con.execute(
        "SELECT t.nama AS tanaman, j.tugas, j.tanggal FROM jadwal j "
        "JOIN tanaman t ON t.id = j.tanaman_id "
        f"WHERE j.selesai = 0 {filt} ORDER BY j.tanggal", arg)]
    con.close()
    return json.dumps({"ditemukan": True, "tugas_belum_selesai": baris,
                       "catatan": "data simulasi"}, ensure_ascii=False)


if __name__ == "__main__":
    mcp.run(transport="stdio")
