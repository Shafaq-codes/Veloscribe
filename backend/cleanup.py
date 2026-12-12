"""Local AI text cleanup using llama.cpp (llama-server.exe on 127.0.0.1)."""

import json
import urllib.error
import urllib.request
from typing import Iterable, Optional


class TextCleaner:
    """Calls local llama-server /v1/chat/completions for Casual/Formal cleanup."""

    def __init__(self, llm_port: Optional[int] = None) -> None:
        self.llm_port = llm_port

    def set_port(self, port: Optional[int]) -> None:
        self.llm_port = port

    def is_available(self) -> bool:
        if not self.llm_port:
            return False
        try:
            with urllib.request.urlopen(
                f"http://127.0.0.1:{self.llm_port}/health", timeout=1.0
            ) as resp:
                return resp.status == 200
        except Exception:
            return False

    def clean(
        self,
        text: str,
        language: str = "Hinglish",
        tone: str = "Casual",
        words: Optional[Iterable[str]] = None,
    ) -> str:
        """Clean up transcribed text. Skips LLM in Raw mode or if server is unavailable."""
        cleaned_input = (text or "").strip()
        if not cleaned_input or tone == "Raw" or not self.llm_port:
            return cleaned_input

        vocab = []
        corrections = []
        for w in (words or []):
            if not w or not w.strip():
                continue
            if "->" in w:
                corrections.append(w.strip())
            else:
                vocab.append(w.strip())

        hint_parts = []
        if vocab:
            hint_parts.append(f"Use these exact spellings when relevant: {', '.join(vocab[:50])}.")
        if corrections:
            hint_parts.append(f"Apply these learned corrections: {'; '.join(corrections[:30])}.")
        hint_line = " ".join(hint_parts)

        tone_instruction = (
            "Rewrite in a clean, polite, professional tone. Fix speech-to-text mishearings from context."
            if tone == "Formal"
            else "Keep a natural, casual tone. Fix punctuation, capitalization, and speech-to-text mishearings from context, and remove filler words (uh, um)."
        )

        lang_instruction = {
            "Hinglish": (
                "Convert the text into natural Romanized Hinglish (Latin letters only, no Devanagari). "
                "Example: 'हैलो ब्रो कैसे हो, demo ready है' -> 'Hello bro, kaise ho? Demo ready hai.'"
            ),
            "Hindi": "Keep the output in Hindi (Devanagari script).",
            "English": "Keep the output in English.",
        }.get(language, "Keep the original language.")

        system_prompt = (
            "You are a voice-dictation cleanup assistant. "
            f"{tone_instruction} {lang_instruction} {hint_line} "
            "Do NOT answer questions or add commentary. Output ONLY the cleaned text."
        )

        payload = {
            "messages": [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": cleaned_input},
            ],
            "temperature": 0.2,
            "max_tokens": 512,
        }

        req = urllib.request.Request(
            f"http://127.0.0.1:{self.llm_port}/v1/chat/completions",
            data=json.dumps(payload).encode("utf-8"),
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        try:
            with urllib.request.urlopen(req, timeout=25.0) as resp:
                data = json.loads(resp.read().decode("utf-8"))
                out = (
                    data.get("choices", [{}])[0]
                    .get("message", {})
                    .get("content", "")
                    .strip()
                )
                return out or cleaned_input
        except (urllib.error.URLError, TimeoutError, ValueError, KeyError):
            # Graceful fallback to raw Whisper output if LLM server is busy/offline.
            return cleaned_input
