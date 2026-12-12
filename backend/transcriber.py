"""Offline speech-to-text using faster-whisper."""

import os
import threading
import wave
from typing import Iterable, Optional

import numpy as np
from faster_whisper import WhisperModel


class Transcriber:
    """Lazy-loading faster-whisper wrapper that deletes audio after use."""

    def __init__(self, model_size: str = "small") -> None:
        self._model_size = model_size
        self._model: Optional[WhisperModel] = None
        self._lock = threading.Lock()

    @property
    def is_loaded(self) -> bool:
        return self._model is not None

    def ensure_loaded(self) -> WhisperModel:
        """Load the Whisper model on CPU (int8) if not already loaded."""
        with self._lock:
            if self._model is None:
                self._model = WhisperModel(
                    self._model_size,
                    device="cpu",
                    compute_type="int8",
                )
            return self._model

    def transcribe(
        self,
        wav_path: str,
        language: str = "Hinglish",
        words: Optional[Iterable[str]] = None,
    ) -> str:
        """Transcribe a WAV file and always delete it afterwards."""
        try:
            model = self.ensure_loaded()
            lang_code = "hi" if language == "Hindi" else ("en" if language == "English" else None)

            hints = [w.strip() for w in (words or []) if w and w.strip()]
            prompt_parts = []
            if language == "Hinglish":
                prompt_parts.append("Hinglish Roman script: bhai, yaar, aaj, kal, theek hai, samajh gaya.")
            if hints:
                prompt_parts.append("Vocabulary: " + ", ".join(hints[:40]) + ".")
            initial_prompt = " ".join(prompt_parts) if prompt_parts else None

            with wave.open(wav_path, "rb") as wf:
                pcm = np.frombuffer(wf.readframes(wf.getnframes()), dtype=np.int16)
            audio_f32 = pcm.astype(np.float32) / 32768.0

            segments, _ = model.transcribe(
                audio_f32,
                language=lang_code,
                initial_prompt=initial_prompt,
                vad_filter=True,
                beam_size=5,
                best_of=5,
            )
            text = " ".join(seg.text.strip() for seg in segments if seg.text.strip())
            return text.strip()
        finally:
            # Privacy: always remove the temporary audio file.
            if wav_path and os.path.exists(wav_path):
                try:
                    os.remove(wav_path)
                except OSError:
                    pass
