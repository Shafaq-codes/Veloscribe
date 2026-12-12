"""Local FastAPI server for Veloscribe (127.0.0.1 + secret token auth)."""

import argparse
import os
import secrets
import threading
from typing import List

import uvicorn
from fastapi import Depends, FastAPI, Header, HTTPException
from pydantic import BaseModel

from audio import AudioRecorder
from cleanup import TextCleaner
from clipboard_win import paste_text_at_cursor
from model_manager import ModelManager
from transcriber import Transcriber


def create_app(expected_token: str, llm_port: int = 0) -> FastAPI:
    app = FastAPI(title="Veloscribe Backend", docs_url=None, redoc_url=None)
    recorder = AudioRecorder()
    transcriber = Transcriber(model_size="large-v3-turbo")
    cleaner = TextCleaner(llm_port=llm_port or None)
    models = ModelManager()

    # Pre-warm Whisper in the background so the first dictation is fast.
    def _preload_whisper() -> None:
        try:
            transcriber.ensure_loaded()
        except Exception:
            pass

    threading.Thread(target=_preload_whisper, daemon=True).start()

    def verify_token(x_veloscribe_token: str = Header(default="")) -> None:
        if not secrets.compare_digest(x_veloscribe_token, expected_token):
            raise HTTPException(status_code=401, detail="Invalid or missing token")

    class StopRequest(BaseModel):
        lang: str = "Hinglish"
        tone: str = "Casual"
        words: List[str] = []

    class PasteRequest(BaseModel):
        text: str

    class LlmConfigRequest(BaseModel):
        llm_port: int

    class DownloadRequest(BaseModel):
        models_dir: str

    @app.get("/health", dependencies=[Depends(verify_token)])
    def health():
        return {
            "ok": True,
            "recording": recorder.is_recording,
            "whisper_loaded": transcriber.is_loaded,
            "llm_ready": cleaner.is_available(),
        }

    @app.post("/start", dependencies=[Depends(verify_token)])
    def start_recording():
        recorder.start()
        return {"ok": True}

    @app.get("/volume", dependencies=[Depends(verify_token)])
    def get_volume():
        return {"recording": recorder.is_recording, "level": recorder.level}

    @app.post("/cancel", dependencies=[Depends(verify_token)])
    def cancel_recording():
        recorder.cancel()
        return {"ok": True}

    @app.post("/stop", dependencies=[Depends(verify_token)])
    def stop_and_transcribe(req: StopRequest):
        wav_path = recorder.stop_to_wav()
        if not wav_path:
            return {"ok": True, "text": ""}

        # Note: Do not log dictated text for privacy.
        raw_text = transcriber.transcribe(wav_path, language=req.lang, words=req.words)
        text = cleaner.clean(raw_text, language=req.lang, tone=req.tone, words=req.words)
        return {"ok": True, "text": text}

    @app.post("/llm-config", dependencies=[Depends(verify_token)])
    def set_llm_config(req: LlmConfigRequest):
        cleaner.set_port(req.llm_port or None)
        return {"ok": True}

    @app.post("/download/start", dependencies=[Depends(verify_token)])
    def download_start(req: DownloadRequest):
        models.start_download(req.models_dir)
        return {"ok": True}

    @app.get("/download/status", dependencies=[Depends(verify_token)])
    def download_status():
        return models.status()

    @app.post("/paste", dependencies=[Depends(verify_token)])
    def paste_text(req: PasteRequest):
        ok = paste_text_at_cursor(req.text)
        return {"ok": ok}

    return app


def main() -> None:
    parser = argparse.ArgumentParser(description="Veloscribe local backend")
    parser.add_argument("--port", type=int, default=8765)
    parser.add_argument("--llm-port", type=int, default=0)
    parser.add_argument("--token", type=str, default=os.environ.get("VELOSCRIBE_TOKEN", ""))
    args = parser.parse_args()

    token = args.token or secrets.token_hex(24)
    if not args.token:
        print(f"VELOSCRIBE_TOKEN={token}", flush=True)

    app = create_app(token, llm_port=args.llm_port)
    uvicorn.run(app, host="127.0.0.1", port=args.port, log_level="warning")


if __name__ == "__main__":
    main()
