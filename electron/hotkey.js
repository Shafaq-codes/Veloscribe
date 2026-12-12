/**
 * Global hotkey listener using uiohook-napi.
 * - Double-press chosen key -> start
 * - Single-press chosen key while listening -> stop
 * - Escape while listening -> cancel
 * - Ignores the key if used in a combo shortcut (e.g., Ctrl+C)
 */

const { EventEmitter } = require("events");
const { uIOhook, UiohookKey } = require("uiohook-napi");

const KEY_MAP = {
  ControlRight: UiohookKey.CtrlRight,
  ControlLeft: UiohookKey.Ctrl,
  ShiftRight: UiohookKey.ShiftRight,
  ShiftLeft: UiohookKey.Shift,
  F1: UiohookKey.F1,
  F2: UiohookKey.F2,
  F3: UiohookKey.F3,
  F4: UiohookKey.F4,
  F5: UiohookKey.F5,
  F6: UiohookKey.F6,
  F7: UiohookKey.F7,
  F8: UiohookKey.F8,
  F9: UiohookKey.F9,
  F10: UiohookKey.F10,
  F11: UiohookKey.F11,
  F12: UiohookKey.F12,
};

const CODE_BY_KEYCODE = Object.fromEntries(
  Object.entries(KEY_MAP).map(([code, keycode]) => [keycode, code])
);

class GlobalHotkey extends EventEmitter {
  constructor() {
    super();
    this.targetCode = "ControlRight";
    this.isListening = false;
    this.capturing = false;
    this.cleanTap = false;
    this.lastTap = 0;
    this.started = false;
  }

  setHotkey(code) {
    if (KEY_MAP[code]) {
      this.targetCode = code;
      this.lastTap = 0;
      this.cleanTap = false;
    }
  }

  setListening(listening) {
    this.isListening = Boolean(listening);
  }

  startCapture() {
    this.capturing = true;
    this.cleanTap = false;
  }

  stopCapture() {
    this.capturing = false;
  }

  start() {
    if (this.started) return;
    this.started = true;

    uIOhook.on("keydown", (e) => {
      if (this.capturing) {
        if (e.keycode === UiohookKey.Escape) {
          this.capturing = false;
          this.emit("captured", null);
          return;
        }
        const matched = CODE_BY_KEYCODE[e.keycode];
        if (matched) {
          this.capturing = false;
          this.setHotkey(matched);
          this.emit("captured", matched);
        }
        return;
      }

      if (e.keycode === UiohookKey.Escape && this.isListening) {
        this.lastTap = 0;
        this.cleanTap = false;
        this.emit("cancel");
        return;
      }

      const targetKeycode = KEY_MAP[this.targetCode];
      if (e.keycode === targetKeycode) {
        // Only mark cleanTap if not already held down with another key.
        if (!this.cleanTap && this.lastTap >= 0) {
          this.cleanTap = true;
        }
      } else {
        // Another key was pressed -> this is a shortcut combo, not a clean tap.
        this.cleanTap = false;
        this.lastTap = 0;
      }
    });

    uIOhook.on("keyup", (e) => {
      const targetKeycode = KEY_MAP[this.targetCode];
      if (e.keycode !== targetKeycode || !this.cleanTap) return;
      this.cleanTap = false;

      const now = Date.now();
      if (this.isListening) {
        this.lastTap = 0;
        this.emit("stop");
      } else if (now - this.lastTap < 400) {
        this.lastTap = 0;
        this.emit("start");
      } else {
        this.lastTap = now;
      }
    });

    uIOhook.start();
  }

  stop() {
    if (!this.started) return;
    this.started = false;
    try {
      uIOhook.stop();
    } catch {
      // Ignore shutdown errors.
    }
  }
}

module.exports = { GlobalHotkey, KEY_MAP };
