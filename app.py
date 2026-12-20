"""UI chat Gradio."""
import gradio as gr

import agent

PEMISAH_BUKTI = "\n\n---\n**Bukti**\n"

CONTOH = [
    "Bagaimana kondisi Cabai Rawit sekarang?",
    "Kapan waktu terbaik menyiram tanaman?",
    "Kangkungku kelembapannya tinggi, harus bagaimana?",
    "Basil di jendela dapur kurang cahaya, sarannya apa?",
    "Bagaimana cara merawat anggrek bulan?",
    "Siapa presiden Indonesia?",
]


def ke_riwayat(history) -> list[dict]:
    """Ubah riwayat Gradio (format lama atau baru) jadi format LLM."""
    hasil = []
    for h in history or []:
        if isinstance(h, dict):
            peran, isi = h.get("role"), h.get("content")
            if peran in ("user", "assistant") and isinstance(isi, str):
                hasil.append({"role": peran, "content": isi.split(PEMISAH_BUKTI)[0]})
        elif isinstance(h, (list, tuple)) and len(h) == 2:
            user, bot = h
            if isinstance(user, str):
                hasil.append({"role": "user", "content": user})
            if isinstance(bot, str):
                hasil.append({"role": "assistant",
                              "content": bot.split(PEMISAH_BUKTI)[0]})
    return hasil


async def balas(pesan, history):
    hasil = await agent.jawab(pesan, ke_riwayat(history))
    if hasil["error"]:
        return f"Maaf, ada masalah: {hasil['error']}"
    return hasil["jawaban"] + PEMISAH_BUKTI + agent.format_bukti(hasil)


demo = gr.ChatInterface(
    fn=balas,
    title="Kebun Pintar di Sudut Kota",
    description=(
        "Asisten perawatan tanaman pot. Jalur aktif: **" + agent.jalur_aktif() + "** "
        "(rag = panduan dokumen, mcp = data sensor lewat tool). "
        "**Data sensor adalah simulasi.**"
    ),
    examples=CONTOH,
)

if __name__ == "__main__":
    demo.launch()
