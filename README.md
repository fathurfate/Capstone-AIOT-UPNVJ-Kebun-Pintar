# Kebun Pintar di Sudut Kota

Asisten chat untuk perawatan tanaman pot (cabai, tomat, kangkung, basil). Proyek akhir AIoT, tema
Perawatan & Penyiraman Tanaman. Jalur utama: **MCP**, dengan RAG sebagai fitur tambahan.

## Masalah yang dipilih

Pemula berkebun di pot sering bingung kapan harus menyiram, kenapa daun menguning, atau apakah
tanamannya kurang cahaya. Aplikasi ini menjawab pertanyaan tersebut berdasarkan data sensor tanaman
(lewat tool MCP) dan, jika diaktifkan, dokumen panduan perawatan (RAG).

Data sensor adalah **data simulasi** yang dibuat oleh `seed_db.py`. Tidak ada perangkat fisik.

## Cara kerja

1. Pengguna mengetik pertanyaan di UI chat (Gradio).
2. `agent.py` mengirim pertanyaan dan daftar tool MCP ke LLM (Groq).
3. Jika perlu data, LLM meminta tool, lalu `mcp_server.py` membaca SQLite (`data/kebun.db`).
4. Hasil tool dikirim kembali ke LLM yang menyusun jawaban.
5. UI menampilkan jawaban dan bagian **Bukti** (tool yang dipanggil, serta sumber dokumen jika RAG aktif).

Tool MCP: `daftar_tanaman`, `baca_sensor_terbaru`, `tren_sensor`, `cek_jadwal`.

## Setup

Butuh Python 3.10 atau lebih baru.

```bash
python -m venv .venv
.venv\Scripts\activate           # Mac/Linux: source .venv/bin/activate
pip install -r requirements.txt
copy .env.example .env           # Mac/Linux: cp .env.example .env
python seed_db.py
```

Isi `LLM_API_KEY` di file `.env` dengan API key Groq (https://console.groq.com).

## Menjalankan

```bash
python app.py
```

Buka http://127.0.0.1:7860.

Jalur diatur lewat `JALUR` di `.env`:

| `JALUR` | Fitur aktif |
|---|---|
| `mcp` | Tool MCP membaca data sensor (default di `.env.example`) |
| `rag` | Jawaban dari dokumen di `data/dokumen/`, menyebut sumbernya |
| `gabungan` | MCP dan RAG |

## Contoh pertanyaan

- Bagaimana kondisi Cabai Rawit sekarang?
- Bagaimana tren kelembapan Kangkung 3 hari terakhir?
- Tugas perawatan apa yang belum selesai?
- Bagaimana kondisi mawar? (data tidak tersedia)
- Siapa presiden Indonesia? (di luar topik)

## Hasil uji coba 3 skenario

| Skenario | Screenshot |
|---|---|
| 1. Pertanyaan normal dengan bukti | ![skenario 1](docs/skenario-1.png) |
| 2. Informasi tidak tersedia | ![skenario 2](docs/skenario-2.png) |
| 3. Di luar topik | ![skenario 3](docs/skenario-3.png) |

## Tes

```bash
python tests/test_offline.py
```

Tes ini tidak butuh internet atau API key (LLM diganti versi palsu).

## Batasan

- RAG memakai TF-IDF (kecocokan kata), belum memakai embedding, sehingga tidak paham sinonim.
- MCP server dijalankan ulang untuk setiap pertanyaan.
- Ambang status sensor (kering/ideal/basah) sama untuk semua tanaman.
- Data hanya simulasi.

## Struktur

```
app.py          UI chat
agent.py        alur LLM + tool MCP + RAG
mcp_server.py   MCP server (tool sensor)
rag.py          pencari dokumen (TF-IDF)
llm.py          pemanggil LLM API
seed_db.py      pembuat data simulasi
data/dokumen/   dokumen panduan
docs/           screenshot uji coba
tests/          tes offline
```
