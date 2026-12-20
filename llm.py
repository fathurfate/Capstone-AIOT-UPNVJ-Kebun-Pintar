"""Pemanggil LLM API (format OpenAI-compatible, default Groq). Pengaturan dari .env."""
import os

import requests
from dotenv import load_dotenv

load_dotenv()


class LLMError(Exception):
    """Error yang pesannya aman ditampilkan ke pengguna."""


def chat(messages: list[dict], tools: list[dict] | None = None,
         temperature: float = 0.2) -> dict:
    """Kirim percakapan ke LLM, kembalikan pesan balasan (dict)."""
    key = os.getenv("LLM_API_KEY", "").strip()
    if not key:
        raise LLMError("LLM_API_KEY masih kosong. Isi dulu di file .env.")
    base = os.getenv("LLM_BASE_URL", "https://api.groq.com/openai/v1").rstrip("/")
    payload = {
        "model": os.getenv("LLM_MODEL", "llama-3.3-70b-versatile"),
        "messages": messages,
        "temperature": temperature,
    }
    if tools:
        payload["tools"] = tools
        payload["tool_choice"] = "auto"
    try:
        r = requests.post(
            f"{base}/chat/completions",
            headers={"Authorization": f"Bearer {key}"},
            json=payload,
            timeout=60,
        )
    except requests.RequestException as e:
        raise LLMError(f"Tidak bisa terhubung ke LLM API: {e.__class__.__name__}")
    if r.status_code == 401:
        raise LLMError("API key ditolak (401). Cek LLM_API_KEY di file .env.")
    if r.status_code == 429:
        raise LLMError("Kena batas pemakaian (429). Tunggu sebentar lalu coba lagi.")
    if r.status_code >= 400:
        raise LLMError(f"LLM API error {r.status_code}: {r.text[:200]}")
    return r.json()["choices"][0]["message"]
