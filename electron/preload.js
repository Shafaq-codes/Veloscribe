const { contextBridge, ipcRenderer } = require("electron");

contextBridge.exposeInMainWorld("api", {
  download: (onPercent) => {
    const listener = (_e, pct) => onPercent(pct);
    ipcRenderer.on("download-progress", listener);
    return ipcRenderer.invoke("veloscribe:download").finally(() => {
      ipcRenderer.removeListener("download-progress", listener);
    });
  },
  start: () => ipcRenderer.invoke("veloscribe:start"),
  cancel: () => ipcRenderer.invoke("veloscribe:cancel"),
  stop: (opts) => ipcRenderer.invoke("veloscribe:stop", opts),
  paste: (text) => ipcRenderer.invoke("veloscribe:paste", text),
  setHotkey: (code) => ipcRenderer.invoke("veloscribe:set-hotkey", code),
  captureHotkey: () => ipcRenderer.invoke("veloscribe:capture-hotkey"),
  setShowPopup: (show) => ipcRenderer.invoke("veloscribe:set-show-popup", show),
  loadState: () => ipcRenderer.invoke("veloscribe:load-state"),
  saveState: (state) => ipcRenderer.invoke("veloscribe:save-state", state),
  clearHistory: () => ipcRenderer.invoke("veloscribe:clear-history"),
  resetAll: () => ipcRenderer.invoke("veloscribe:reset-all"),
  onHotkeyAction: (cb) => {
    const fn = (_e, action) => cb(action);
    ipcRenderer.on("hotkey-action", fn);
    return () => ipcRenderer.removeListener("hotkey-action", fn);
  },
});
