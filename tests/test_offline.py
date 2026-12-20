"""Tes tanpa internet. LLM diganti versi palsu; RAG, MCP server, dan SQLite berjalan asli.

Jalankan: python tests/test_offline.py
"""
import asyncio
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import agent  # noqa: E402
import llm  # noqa: E402
import rag  # noqa: E402
import seed_db  # noqa: E402


def tes_rag():
    ada = rag.cari_panduan("Kapan harus menyiram cabai?")
    assert any("01-penyiraman.md" in h["sumber"] for h in ada), ada
    kosong = rag.cari_panduan("Siapa presiden Indonesia?")
    assert kosong == [], kosong
    print("OK  RAG: pertanyaan relevan ketemu, di luar topik kosong")


def llm_palsu_dua_langkah(nama_tool, args, jawaban_akhir):
    """LLM palsu: putaran 1 minta tool, putaran 2 menjawab dari hasil tool."""
    state = {"n": 0, "pesan_terakhir": None}

    def palsu(messages, tools=None, temperature=0.2):
        state["n"] += 1
        state["pesan_terakhir"] = messages
        if state["n"] == 1:
            assert tools, "daftar tool MCP harus dikirim ke LLM"
            assert nama_tool in [t["function"]["name"] for t in tools]
            return {"role": "assistant", "content": "", "tool_calls": [{
                "id": "call_1", "type": "function",
                "function": {"name": nama_tool, "arguments": json.dumps(args)},
            }]}
        return {"role": "assistant", "content": jawaban_akhir}

    return palsu, state


async def tes_skenario_normal_mcp():
    palsu, state = llm_palsu_dua_langkah(
        "baca_sensor_terbaru", {"nama_tanaman": "cabai"}, "Cabai kering, siram.")
    llm.chat = palsu
    h = await agent.jawab("Bagaimana kondisi cabai sekarang?")
    assert h["error"] is None, h["error"]
    assert h["tool"][0]["nama"] == "baca_sensor_terbaru"
    data = json.loads(h["tool"][0]["hasil"])
    assert data["ditemukan"] is True
    assert data["kelembapan_tanah_persen"] < 30, data  # cabai sengaja dibuat kering
    assert "kering" in data["status_kelembapan"]
    assert h["jawaban"] == "Cabai kering, siram."
    # hasil tool harus ikut dikirim ke LLM pada putaran kedua
    assert any(m.get("role") == "tool" for m in state["pesan_terakhir"])
    print("OK  Skenario 1: pertanyaan normal -> tool MCP dipanggil lewat stdio")


async def tes_skenario_bukti_rag():
    def palsu(messages, tools=None, temperature=0.2):
        konteks = messages[0]["content"]
        assert "[01-penyiraman.md#" in konteks, "konteks RAG harus masuk ke prompt"
        return {"role": "assistant",
                "content": "Siram pagi atau sore [01-penyiraman.md#Kapan harus menyiram]."}

    llm.chat = palsu
    h = await agent.jawab("Kapan waktu terbaik menyiram tanaman?")
    assert h["sumber"] and "01-penyiraman.md" in h["sumber"][0]["sumber"]
    assert "Sumber panduan" in agent.format_bukti(h)
    print("OK  Skenario 2: jawaban membawa bukti sumber dokumen")


async def tes_skenario_tidak_tersedia():
    # 2a: tanaman tidak ada di database
    palsu, _ = llm_palsu_dua_langkah(
        "baca_sensor_terbaru", {"nama_tanaman": "mawar"},
        "Maaf, tanaman mawar tidak ada di data kebun.")
    llm.chat = palsu
    h = await agent.jawab("Bagaimana kondisi mawar?")
    data = json.loads(h["tool"][0]["hasil"])
    assert data["ditemukan"] is False and "Cabai Rawit" in data["tanaman_yang_tersedia"]
    # 2b: panduan tidak ada -> konteks kosong dikirim ke LLM
    def palsu2(messages, tools=None, temperature=0.2):
        assert "tidak ada bagian panduan yang relevan" in messages[0]["content"]
        return {"role": "assistant", "content": "Informasinya tidak ada di panduan."}

    llm.chat = palsu2
    h = await agent.jawab("Bagaimana merawat anggrek bulan?")
    assert h["sumber"] == []
    print("OK  Skenario 3: data/panduan tidak tersedia ditangani")



async def tes_jalur_tunggal():
    import os
    # JALUR=rag: tidak ada tool dikirim, konteks RAG ada
    os.environ["JALUR"] = "rag"
    def palsu_rag(messages, tools=None, temperature=0.2):
        assert not tools, "jalur rag tidak boleh mengirim tool"
        assert "KONTEKS PANDUAN" in messages[0]["content"]
        return {"role": "assistant", "content": "Siram pagi [01-penyiraman.md#...]"}
    llm.chat = palsu_rag
    h = await agent.jawab("Kapan waktu terbaik menyiram tanaman?")
    assert h["error"] is None and h["tool"] == [] and h["sumber"], h
    assert "Tool MCP" not in agent.format_bukti(h)
    # JALUR=mcp: tool ada, konteks RAG tidak ada
    os.environ["JALUR"] = "mcp"
    palsu, _ = llm_palsu_dua_langkah(
        "baca_sensor_terbaru", {"nama_tanaman": "basil"}, "Basil kurang cahaya.")
    pesan_awal = {}
    asli = palsu
    def palsu_mcp(messages, tools=None, temperature=0.2):
        pesan_awal.setdefault("sys", messages[0]["content"])
        return asli(messages, tools, temperature)
    llm.chat = palsu_mcp
    h = await agent.jawab("Bagaimana kondisi basil?")
    assert h["error"] is None and h["sumber"] == [] and h["tool"], h
    assert "KONTEKS PANDUAN" not in pesan_awal["sys"]
    assert "Sumber panduan" not in agent.format_bukti(h)
    os.environ["JALUR"] = "gabungan"
    print("OK  Jalur tunggal: JALUR=rag dan JALUR=mcp berfungsi terpisah")



async def tes_di_luar_topik():
    # aturan BATAS PERAN harus ada di prompt, dan input kosong tidak memanggil LLM
    def palsu(messages, tools=None, temperature=0.2):
        assert "BATAS PERAN" in messages[0]["content"]
        return {"role": "assistant",
                "content": "Maaf, aku hanya membantu soal tanaman."}
    llm.chat = palsu
    h = await agent.jawab("Siapa presiden Indonesia?")
    assert h["error"] is None and "tanaman" in h["jawaban"] and h["tool"] == []
    def terlarang(*a, **k):
        raise AssertionError("LLM tidak boleh dipanggil untuk input kosong")
    llm.chat = terlarang
    h = await agent.jawab("   ")
    assert h["error"] is None and "kosong" in h["jawaban"]
    print("OK  Skenario 3 (baru): di luar topik ditolak sopan, input kosong ditangani")


async def tes_error_llm():
    def rusak(messages, tools=None, temperature=0.2):
        raise llm.LLMError("API key ditolak (401).")

    llm.chat = rusak
    h = await agent.jawab("halo")
    assert h["error"] and "401" in h["error"]
    print("OK  Error LLM ditampilkan sebagai pesan, aplikasi tidak crash")


async def tes_semua_tool():
    async with agent.sesi_mcp() as s:
        nama = sorted(t.name for t in (await s.list_tools()).tools)
        assert nama == ["baca_sensor_terbaru", "cek_jadwal", "daftar_tanaman",
                        "tren_sensor"], nama
        tren = json.loads(agent.teks_hasil(
            await s.call_tool("tren_sensor", {"nama_tanaman": "kangkung", "hari": 3})))
        assert tren["kelembapan_persen"]["arah"] == "naik", tren
        jad = json.loads(agent.teks_hasil(await s.call_tool("cek_jadwal", {})))
        assert len(jad["tugas_belum_selesai"]) == 7
    print("OK  4 tool MCP terdaftar dan hasilnya sesuai skenario simulasi")


async def main():
    import os
    os.environ["JALUR"] = "gabungan"  # tes memakai jalur gabungan, abaikan isi .env
    seed_db.buat_db()
    tes_rag()
    await tes_skenario_normal_mcp()
    await tes_skenario_bukti_rag()
    await tes_skenario_tidak_tersedia()
    await tes_jalur_tunggal()
    await tes_di_luar_topik()
    await tes_error_llm()
    await tes_semua_tool()
    print("\nSEMUA TES LULUS")


if __name__ == "__main__":
    asyncio.run(main())
