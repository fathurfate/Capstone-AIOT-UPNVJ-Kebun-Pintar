"""Alur utama: RAG (opsional) + tool MCP + LLM, lalu mengembalikan jawaban beserta buktinya."""
import asyncio
import json
import os
import sys
from contextlib import asynccontextmanager
from pathlib import Path

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

import llm
import rag

ROOT = Path(__file__).parent
MAKS_PUTARAN = 4

JALUR_VALID = ("gabungan", "rag", "mcp")


def jalur_aktif() -> str:
    """Baca JALUR dari .env: gabungan (default), rag, atau mcp."""
    j = os.getenv("JALUR", "gabungan").strip().lower()
    return j if j in JALUR_VALID else "gabungan"


def _system_inti(jalur: str) -> str:
    atas = ('Kamu adalah asisten "Kebun Pintar", pembantu merawat tanaman pot di rumah.\n'
            "Jawab dalam bahasa Indonesia yang singkat dan jelas.\n\nATURAN:\n")
    aturan_rag = (
        "- Untuk cara/panduan merawat tanaman, HANYA pakai bagian KONTEKS PANDUAN di bawah. "
        "Sebutkan sumbernya di akhir kalimat dengan format [nama-file#bagian].\n"
        "- Kalau konteks panduan kosong, katakan terus terang bahwa informasinya tidak "
        "tersedia di panduan. Jangan menebak.\n")
    aturan_mcp = (
        "- Untuk kondisi tanaman saat ini (kelembapan, suhu, cahaya, tren, jadwal), "
        "WAJIB panggil tool. Jangan mengarang angka.\n"
        "- Kalau tool bilang data atau tanaman tidak ada, katakan terus terang. "
        "Data sensor adalah SIMULASI; sebut singkat jika relevan.\n")
    gabung = ('- Kalau pertanyaan butuh panduan dan data, gabungkan keduanya dan bedakan jelas: '
              '"Menurut panduan: ..." dan "Menurut data sensor: ...".\n')
    if jalur == "rag":
        return atas + aturan_rag + ("- Kamu tidak punya akses data sensor. Kalau ditanya kondisi "
                                    "tanaman saat ini, katakan fitur itu tidak tersedia.\n")
    if jalur == "mcp":
        return atas + aturan_mcp + ("- Kamu tidak punya dokumen panduan. Kalau ditanya cara merawat "
                                    "yang tidak bisa dijawab dari data, katakan tidak tersedia.\n")
    return atas + aturan_rag + aturan_mcp + gabung


@asynccontextmanager
async def sesi_mcp():
    """Jalankan MCP server sebagai proses anak, lalu buka sesi klien."""
    params = StdioServerParameters(
        command=sys.executable, args=[str(ROOT / "mcp_server.py")], cwd=str(ROOT)
    )
    async with stdio_client(params) as (baca, tulis):
        async with ClientSession(baca, tulis) as sesi:
            await sesi.initialize()
            yield sesi


def skema_input(tool) -> dict:
    """mcp 1.x menamai atributnya inputSchema, mcp 2.x input_schema."""
    return getattr(tool, "input_schema", None) or getattr(tool, "inputSchema", None) \
        or {"type": "object", "properties": {}}


def ke_skema_llm(daftar_tool) -> list[dict]:
    """Ubah daftar tool MCP ke format 'function calling' LLM."""
    return [{
        "type": "function",
        "function": {
            "name": t.name,
            "description": t.description or "",
            "parameters": skema_input(t),
        },
    } for t in daftar_tool]


def teks_hasil(hasil) -> str:
    return "".join(getattr(c, "text", "") for c in hasil.content) or "(kosong)"


def _akar(e: BaseException) -> BaseException:
    """Ambil error asli dari dalam ExceptionGroup (dibuat oleh anyio/TaskGroup)."""
    while getattr(e, "exceptions", None):
        e = e.exceptions[0]
    return e


BATAS_PERAN = (
    "- BATAS PERAN: kamu HANYA membahas perawatan tanaman dan kondisi kebun. Jika pertanyaan "
    "di luar topik (misalnya politik, matematika, tugas kuliah, kode program) atau inputnya "
    "tidak jelas, tolak dengan sopan dalam 1-2 kalimat, jelaskan bahwa kamu hanya membantu "
    "soal tanaman, dan tawarkan contoh pertanyaan yang bisa dijawab. Jangan memanggil tool "
    "dan jangan menjawab isi pertanyaan di luar topik itu.\n"
)


def buat_system(jalur: str) -> str:
    return _system_inti(jalur) + BATAS_PERAN


def bangun_konteks(hits: list[dict]) -> str:
    if not hits:
        return "KONTEKS PANDUAN: (tidak ada bagian panduan yang relevan)"
    bagian = [f"[{h['sumber']}] {h['teks']}" for h in hits]
    return "KONTEKS PANDUAN:\n" + "\n\n".join(bagian)


async def _putaran(pesan_llm, skema, sesi, log_tool) -> str:
    """Loop LLM <-> tool. sesi/skema boleh None (jalur RAG saja, tanpa tool)."""
    for _ in range(MAKS_PUTARAN):
        balasan = await asyncio.to_thread(llm.chat, pesan_llm, skema)
        panggilan = balasan.get("tool_calls") or [] if sesi else []
        if not panggilan:
            return balasan.get("content") or "(tidak ada jawaban)"
        pesan_llm.append({"role": "assistant", "content": balasan.get("content") or "",
                          "tool_calls": panggilan})
        for p in panggilan:
            nama = p["function"]["name"]
            try:
                args = json.loads(p["function"].get("arguments") or "{}")
            except json.JSONDecodeError:
                args = {}
            try:
                keluar = teks_hasil(await sesi.call_tool(nama, args))
            except Exception as e:  # tool gagal: beri tahu LLM, jangan crash
                keluar = json.dumps({"error": f"Tool gagal: {e}"})
            log_tool.append({"nama": nama, "argumen": args, "hasil": keluar})
            pesan_llm.append({"role": "tool", "tool_call_id": p["id"], "content": keluar})
    return ("Maaf, aku belum bisa menyelesaikan pertanyaan ini. "
            "Coba pertanyaan yang lebih spesifik.")


async def jawab(pesan: str, riwayat: list[dict] | None = None) -> dict:
    """Jawab satu pertanyaan sesuai JALUR (gabungan / rag / mcp). Mengembalikan dict:
    jawaban, sumber (list), tool (list), jalur, error (str | None)."""
    jalur = jalur_aktif()
    if not (pesan or "").strip():  # input kosong: tidak perlu memanggil LLM
        return {"jawaban": "Pertanyaannya masih kosong. Coba tanya soal tanaman, "
                           "misalnya: Bagaimana kondisi Cabai Rawit sekarang?",
                "sumber": [], "tool": [], "jalur": jalur, "error": None}
    pakai_rag = jalur in ("rag", "gabungan")
    pakai_mcp = jalur in ("mcp", "gabungan")
    hits = rag.cari_panduan(pesan) if pakai_rag else []
    log_tool: list[dict] = []
    hasil = {"jawaban": "", "sumber": hits, "tool": log_tool, "jalur": jalur, "error": None}

    system = buat_system(jalur)
    if pakai_rag:
        system += "\n" + bangun_konteks(hits)
    pesan_llm = [{"role": "system", "content": system}]
    pesan_llm += (riwayat or [])[-6:]  # ingat 6 pesan terakhir saja
    pesan_llm.append({"role": "user", "content": pesan})

    try:
        if pakai_mcp:
            async with sesi_mcp() as sesi:
                skema = ke_skema_llm((await sesi.list_tools()).tools)
                hasil["jawaban"] = await _putaran(pesan_llm, skema, sesi, log_tool)
        else:
            hasil["jawaban"] = await _putaran(pesan_llm, None, None, log_tool)
    except Exception as e:
        akar = _akar(e)  # error di dalam sesi MCP dibungkus ExceptionGroup
        if isinstance(akar, llm.LLMError):
            hasil["error"] = str(akar)
        else:
            hasil["error"] = f"Terjadi kesalahan: {akar.__class__.__name__}: {akar}"
    return hasil


def format_bukti(hasil: dict) -> str:
    """Teks markdown berisi bukti (sumber dokumen + tool) untuk ditampilkan di UI."""
    jalur = hasil.get("jalur", "gabungan")
    baris = []
    if jalur in ("rag", "gabungan"):
        if hasil["sumber"]:
            baris.append("**Sumber panduan (RAG):**")
            baris += [f"- `{h['sumber']}` (skor {h['skor']})" for h in hasil["sumber"]]
        else:
            baris.append("**Sumber panduan (RAG):** tidak ada yang relevan")
    if jalur in ("mcp", "gabungan"):
        if hasil["tool"]:
            baris.append("\n**Tool MCP yang dipanggil:**")
            for t in hasil["tool"]:
                args = ", ".join(f"{k}={v!r}" for k, v in t["argumen"].items()) or "-"
                baris.append(f"- `{t['nama']}({args})`")
        else:
            baris.append("\n**Tool MCP yang dipanggil:** tidak ada")
    return "\n".join(baris)
