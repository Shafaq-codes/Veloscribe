"""Offline speech-to-text using faster-whisper."""

import os
import threading
import wave
from typing import Iterable, Optional

import ctranslate2
import numpy as np
from faster_whisper import WhisperModel


class Transcriber:
    """Lazy-loading faster-whisper wrapper that deletes audio after use."""

    def __init__(self, model_size: str = "large-v3-turbo") -> None:
        self._model_size = model_size
        self._model: Optional[WhisperModel] = None
        self._lock = threading.Lock()

    @property
    def is_loaded(self) -> bool:
        return self._model is not None

    def ensure_loaded(self) -> WhisperModel:
        """Load Whisper on CUDA (float16) if runtime DLLs work, otherwise CPU (int8)."""
        with self._lock:
            if self._model is None:
                if ctranslate2.get_cuda_device_count() > 0:
                    try:
                        candidate = WhisperModel(
                            self._model_size,
                            device="cuda",
                            compute_type="float16",
                        )
                        # Verify CUDA runtime DLLs (e.g., cublas64_12.dll) actually work.
                        segs, _ = candidate.transcribe(
                            np.zeros(1600, dtype=np.float32),
                            language="en",
                            vad_filter=False,
                            beam_size=1,
                        )
                        list(segs)
                        self._model = candidate
                        return self._model
                    except Exception:
                        pass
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
            # Use Hindi acoustic mode for both Hindi and Hinglish so Hindi words
            # like "kaise ho" aren't forced into fake English words.
            lang_code = "en" if language == "English" else "hi"

            hints = []
            for w in (words or []):
                if not w or not w.strip():
                    continue
                part = w.split("->", 1)[1].strip() if "->" in w else w.strip()
                if part:
                    hints.append(part)
            prompt_parts = []
            if language == "Hinglish":
                prompt_parts.append("Hello bro, kaise ho? Aaj ka demo ready hai.")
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
                vad_parameters={"min_silence_duration_ms": 500},
                temperature=0.0,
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
