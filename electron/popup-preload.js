const { contextBridge, ipcRenderer } = require("electron");

contextBridge.exposeInMainWorld("popupApi", {
  onVolume: (cb) => ipcRenderer.on("popup-volume", (_e, level) => cb(level)),
  action: (type) => ipcRenderer.send("popup-action", type),
});
