"""Microphone audio recorder with live RMS volume level."""

import os
import tempfile
import threading
import wave
from typing import Optional

import numpy as np
import sounddevice as sd


class AudioRecorder:
    """Records 16 kHz mono int16 audio from the default microphone."""

    SAMPLE_RATE = 16000
    CHANNELS = 1

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._chunks: list[np.ndarray] = []
        self._stream: Optional[sd.InputStream] = None
        self._recording = False
        self._level = 0.0

    @property
    def is_recording(self) -> bool:
        with self._lock:
            return self._recording

    @property
    def level(self) -> float:
        """Current normalized mic volume in [0.0, 1.0]."""
        with self._lock:
            return self._level

    def _callback(self, indata: np.ndarray, frames: int, time_info, status) -> None:
        del frames, time_info, status
        # Convert float32 [-1.0, 1.0] to int16 and compute RMS level.
        rms = float(np.sqrt(np.mean(np.square(indata, dtype=np.float32))))
        scaled = min(1.0, (rms * 30.0) ** 0.75) if rms > 0.0 else 0.0
        pcm16 = (np.clip(indata[:, 0], -1.0, 1.0) * 32767.0).astype(np.int16)
        with self._lock:
            if self._recording:
                self._chunks.append(pcm16)
                self._level = scaled

    def start(self) -> None:
        """Start capturing microphone audio."""
        with self._lock:
            if self._recording:
                return
            self._chunks = []
            self._level = 0.0
            self._recording = True
            self._stream = sd.InputStream(
                samplerate=self.SAMPLE_RATE,
                channels=self.CHANNELS,
                dtype="float32",
                callback=self._callback,
            )
            self._stream.start()

    def _stop_stream(self) -> list[np.ndarray]:
        with self._lock:
            self._recording = False
            self._level = 0.0
            stream = self._stream
            self._stream = None
            chunks = self._chunks
            self._chunks = []

        if stream is not None:
            try:
                stream.stop()
            finally:
                stream.close()
        return chunks

    def cancel(self) -> None:
        """Stop recording and discard all captured audio."""
        self._stop_stream()

    def stop_to_wav(self) -> Optional[str]:
        """Stop recording and write audio to a temporary WAV file.

        Returns the temp file path, or None if no audio was captured.
        """
        chunks = self._stop_stream()
        if not chunks:
            return None

        audio = np.concatenate(chunks)
        if audio.size < self.SAMPLE_RATE // 5:
            # Ignore accidental sub-200ms taps.
            return None

        fd, path = tempfile.mkstemp(prefix="veloscribe_", suffix=".wav")
        os.close(fd)
        with wave.open(path, "wb") as wf:
            wf.setnchannels(self.CHANNELS)
            wf.setsampwidth(2)  # 16-bit PCM
            wf.setframerate(self.SAMPLE_RATE)
            wf.writeframes(audio.tobytes())
        return path
