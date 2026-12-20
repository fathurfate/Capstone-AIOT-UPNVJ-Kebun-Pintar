"""RAG sederhana dengan TF-IDF: mencari potongan dokumen yang paling mirip dengan pertanyaan."""
import math
import re
from collections import Counter
from pathlib import Path

DOK_DIR = Path(__file__).parent / "data" / "dokumen"
AMBANG = 0.12  # skor minimal agar potongan dianggap relevan

STOPWORD = set(
    "yang dan di ke dari untuk pada adalah itu ini dengan atau apa bagaimana "
    "kenapa mengapa kapan berapa saya aku kamu kita ada bisa dapat harus akan "
    "sudah tidak jika agar karena saat lalu juga lebih sangat cara sih dong "
    "nih gimana apakah yg dgn utk hari rawat merawat perawatan".split()
)

# Aturan awalan: (awalan, pengganti, jika huruf berikutnya vokal saja)
AWALAN = [
    ("meny", "s", False), ("peny", "s", False),
    ("mem", "p", True), ("pem", "p", True),
    ("men", "t", True), ("pen", "t", True),
    ("meng", "", False), ("peng", "", False),
    ("mem", "", False), ("pem", "", False),
    ("men", "", False), ("pen", "", False),
    ("ber", "", False), ("ter", "", False), ("me", "", False), ("pe", "", False),
    ("di", "", False), ("se", "", False), ("ke", "", False),
]
AKHIRAN = ("nya", "kan", "lah", "an", "i")


def stem(kata: str) -> str:
    """Stemmer sederhana untuk bahasa Indonesia."""
    if len(kata) <= 4:
        return kata
    for ak in AKHIRAN:
        if kata.endswith(ak) and len(kata) - len(ak) >= 4:
            kata = kata[: -len(ak)]
            break
    for awal, ganti, vokal_saja in AWALAN:
        if kata.startswith(awal):
            sisa = kata[len(awal):]
            if vokal_saja and not (sisa and sisa[0] in "aiueo"):
                continue
            hasil = ganti + sisa
            if len(hasil) >= 4:
                return hasil
    return kata


def tokenisasi(teks: str) -> list[str]:
    """Pecah teks jadi kata (kata asli dan bentuk dasarnya)."""
    hasil = []
    for kata in re.findall(r"[a-z0-9]+", teks.lower()):
        if kata in STOPWORD or len(kata) < 2:
            continue
        hasil.append(kata)
        akar = stem(kata)
        if akar != kata:
            hasil.append(akar)
    return hasil


def muat_potongan(folder: Path = DOK_DIR) -> list[dict]:
    """Baca semua .md lalu pecah per judul '## '."""
    potongan = []
    for berkas in sorted(folder.glob("*.md")):
        judul_dok = berkas.stem
        bagian = None
        isi: list[str] = []

        def simpan():
            teks = " ".join(isi).strip()
            if bagian and teks:
                potongan.append({
                    "dokumen": berkas.name,
                    "bagian": bagian,
                    "teks": teks,
                })

        for baris in berkas.read_text(encoding="utf-8").splitlines():
            if baris.startswith("## "):
                simpan()
                bagian, isi = baris[3:].strip(), []
            elif baris.startswith("# "):
                judul_dok = baris[2:].strip()
            elif baris.strip():
                isi.append(baris.strip())
        simpan()
    return potongan


class Pencari:
    def __init__(self, folder: Path = DOK_DIR):
        self.potongan = muat_potongan(folder)
        daftar = [tokenisasi(p["bagian"] + " " + p["teks"]) for p in self.potongan]
        n = len(daftar)
        df = Counter(k for toks in daftar for k in set(toks))
        self.idf = {k: math.log((1 + n) / (1 + v)) + 1 for k, v in df.items()}
        # kata yang tidak ada di dokumen diberi bobot terbesar agar skor pertanyaan di luar topik turun
        self.idf_asing = max(self.idf.values())
        self.vektor = [self._vektor(toks) for toks in daftar]

    def _vektor(self, tokens: list[str]) -> dict[str, float]:
        tf = Counter(tokens)
        vek = {k: (1 + math.log(c)) * self.idf.get(k, self.idf_asing) for k, c in tf.items()}
        norma = math.sqrt(sum(v * v for v in vek.values())) or 1.0
        return {k: v / norma for k, v in vek.items()}

    def cari(self, pertanyaan: str, k: int = 3, ambang: float = AMBANG) -> list[dict]:
        q = self._vektor(tokenisasi(pertanyaan))
        skor = []
        for i, vek in enumerate(self.vektor):
            s = sum(w * vek.get(t, 0.0) for t, w in q.items())
            skor.append((s, i))
        skor.sort(reverse=True)
        hasil = []
        for s, i in skor[:k]:
            if s >= ambang:
                p = self.potongan[i]
                hasil.append({**p, "skor": round(s, 3),
                              "sumber": f"{p['dokumen']}#{p['bagian']}"})
        return hasil


_pencari: Pencari | None = None


def cari_panduan(pertanyaan: str, k: int = 3) -> list[dict]:
    """Dipakai aplikasi; indeks dibuat sekali."""
    global _pencari
    if _pencari is None:
        _pencari = Pencari()
    return _pencari.cari(pertanyaan, k=k)


if __name__ == "__main__":
    import sys

    tanya = " ".join(sys.argv[1:]) or "Kapan harus menyiram cabai?"
    print("Pertanyaan:", tanya)
    for h in cari_panduan(tanya):
        print(f"- {h['sumber']} (skor {h['skor']})")
    print("(kosong = informasi tidak ditemukan)")
