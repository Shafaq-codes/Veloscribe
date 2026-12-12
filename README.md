# Veloscribe

Free, open-source, offline AI voice typing for Windows laptops (16 GB RAM).

## Features
- **Offline Speech-to-Text + Cleanup:** Uses `faster-whisper` (`large-v3-turbo`) and `llama.cpp` (`Qwen2.5-3B-Instruct Q4_K_M`) locally after first-run model download.
- **Global Hotkey:** Double-press your chosen key (`Right Ctrl` by default, or `Left Ctrl`, `Shift`, `F1–F12`) anywhere on Windows to start; single-press to stop; `Esc` to cancel. Combo shortcuts like `Ctrl+C` are ignored.
- **Always-on-top Pop-up:** Non-focusing floating bar with live mic volume bars, Stop, Cancel, and Hide.
- **Languages & Tones:** Hinglish, English, and Hindi in `Casual`, `Formal`, or `Raw` (skips AI cleanup).
- **My Links:** Say `"my gmail"`, `"my linkedin"`, `"my instagram"`, or custom phrases. Expanded locally **after** AI cleanup so the LLM never sees your private details.
- **Personal Dictionary:** Add custom words or save corrections from the output box to improve future transcriptions.

## Privacy
- **100% Local:** No accounts, no analytics, no telemetry, no cloud uploads.
- **Audio Deleted Immediately:** Temporary WAV files are deleted right after transcription.
- **No Text Logging:** Dictated text is never written to logs or console.
- **Encrypted Storage:** History, dictionary, links, stats, and settings are encrypted locally using Electron `safeStorage` (Windows DPAPI).
- **Clipboard Protection:** Restores your previous clipboard after pasting and marks dictated text to stay out of Windows `Win + V` clipboard history.
- **Local Server Auth:** The local backend binds strictly to `127.0.0.1` and requires a per-session random secret token.

## Installation (Windows)
> **Note on Windows SmartScreen:** Because Veloscribe is a zero-budget open-source project without a paid code-signing certificate, Windows may show *"Windows protected your PC"* when running the `.exe`. Click **More info → Run anyway**, and verify the `SHA256SUMS.txt` checksum before running.

1. Download the latest `Veloscribe Setup *.exe` from **[GitHub Releases](https://github.com/Shafaq-codes/Veloscribe/releases/latest)**.
2. Verify the SHA256 checksum against `SHA256SUMS.txt`:
   ```powershell
   Get-FileHash .\Veloscribe-Setup-0.1.0.exe -Algorithm SHA256
   ```
3. Run the installer (no Python or extra tools required).
4. Open Veloscribe, go to **Setup**, and click **Download models** once. After that, dictation works completely offline.

## Development Setup
```powershell
python -m venv backend\.venv
backend\.venv\Scripts\pip.exe install -r backend\requirements.txt
npm install
# Note: clear ELECTRON_RUN_AS_NODE if set by your editor terminal
Remove-Item Env:ELECTRON_RUN_AS_NODE -ErrorAction SilentlyContinue
npm start
```

## Open-Source & Model Licenses
| Component | License |
| --- | --- |
| Veloscribe | MIT |
| Electron | MIT |
| uiohook-napi | MIT |
| faster-whisper | MIT |
| llama.cpp | MIT |
| Whisper `large-v3-turbo` weights | MIT |
| Qwen2.5-3B-Instruct (GGUF) | Apache 2.0 |
