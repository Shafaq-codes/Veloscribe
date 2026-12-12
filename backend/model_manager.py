"""First-run offline model downloader with real progress and error handling."""

import io
import os
import threading
import zipfile
from typing import Optional

import requests
from faster_whisper import download_model as download_whisper_model

LLM_GGUF_URL = (
    "https://huggingface.co/Qwen/Qwen2.5-3B-Instruct-GGUF/resolve/main/"
    "qwen2.5-3b-instruct-q4_k_m.gguf"
)
LLM_FILENAME = "qwen2.5-3b-instruct-q4_k_m.gguf"
LLAMA_RELEASES_API = "https://api.github.com/repos/ggml-org/llama.cpp/releases?per_page=10"


class ModelManager:
    """Downloads Whisper small, Qwen2.5-3B Q4_K_M GGUF, and llama-server.exe."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._running = False
        self._percent = 0
        self._stage = "Not started"
        self._done = False
        self._error: Optional[str] = None

    def status(self) -> dict:
        with self._lock:
            return {
                "running": self._running,
                "percent": self._percent,
                "stage": self._stage,
                "done": self._done,
                "error": self._error,
            }

    def _set_state(self, **kwargs) -> None:
        with self._lock:
            for k, v in kwargs.items():
                setattr(self, f"_{k}", v)

    def start_download(self, models_dir: str) -> None:
        with self._lock:
            if self._running:
                return
            self._running = True
            self._percent = 1
            self._stage = "Starting..."
            self._done = False
            self._error = None

        thread = threading.Thread(target=self._run, args=(models_dir,), daemon=True)
        thread.start()

    def _download_file(self, url: str, dest_path: str, p_start: int, p_end: int, label: str) -> None:
        if os.path.exists(dest_path) and os.path.getsize(dest_path) > 1024 * 1024:
            self._set_state(percent=p_end, stage=f"{label} already downloaded")
            return

        part_path = dest_path + ".part"
        with requests.get(url, stream=True, timeout=60, allow_redirects=True) as resp:
            resp.raise_for_status()
            total = int(resp.headers.get("Content-Length") or 0)
            downloaded = 0
            with open(part_path, "wb") as f:
                for chunk in resp.iter_content(chunk_size=1024 * 256):
                    if not chunk:
                        continue
                    f.write(chunk)
                    downloaded += len(chunk)
                    if total > 0:
                        frac = min(1.0, downloaded / total)
                        pct = p_start + int(frac * (p_end - p_start))
                        self._set_state(percent=pct, stage=f"Downloading {label}...")
        os.replace(part_path, dest_path)

    def _download_llama_server(self, models_dir: str) -> None:
        exe_path = os.path.join(models_dir, "llama-server.exe")
        if os.path.exists(exe_path):
            return

        self._set_state(percent=95, stage="Fetching llama-server.exe...")
        resp = requests.get(LLAMA_RELEASES_API, timeout=30)
        resp.raise_for_status()

        zip_url = None
        for rel in resp.json():
            for asset in rel.get("assets", []):
                name = asset.get("name", "").lower()
                if "llama-" in name and "win-cpu-x64" in name and name.endswith(".zip"):
                    zip_url = asset.get("browser_download_url")
                    break
            if zip_url:
                break
        if not zip_url:
            raise RuntimeError("Could not find Windows x64 llama.cpp release asset")

        zip_resp = requests.get(zip_url, timeout=120)
        zip_resp.raise_for_status()
        with zipfile.ZipFile(io.BytesIO(zip_resp.content)) as zf:
            for member in zf.infolist():
                base = os.path.basename(member.filename)
                if base.lower() == "llama-server.exe" or base.lower().endswith(".dll"):
                    target = os.path.join(models_dir, base)
                    with zf.open(member) as src, open(target, "wb") as dst:
                        dst.write(src.read())

        if not os.path.exists(exe_path):
            raise RuntimeError("llama-server.exe missing from release archive")

    def _run(self, models_dir: str) -> None:
        try:
            os.makedirs(models_dir, exist_ok=True)
            self._set_state(percent=5, stage="Downloading Whisper large-v3-turbo...")
            download_whisper_model("large-v3-turbo")
            self._set_state(percent=35, stage="Whisper large-v3-turbo ready")

            llm_dest = os.path.join(models_dir, LLM_FILENAME)
            self._download_file(LLM_GGUF_URL, llm_dest, 35, 94, "3B cleanup LLM")

            self._download_llama_server(models_dir)
            self._set_state(percent=100, stage="All offline models ready", done=True, running=False)
        except Exception as exc:
            self._set_state(running=False, done=False, error=str(exc), stage="Download failed")
