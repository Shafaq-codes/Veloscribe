const { app, BrowserWindow, Tray, Menu, ipcMain, screen, nativeImage } = require("electron");
const fs = require("fs");
const path = require("path");
const net = require("net");
const crypto = require("crypto");
const { spawn } = require("child_process");
const { GlobalHotkey } = require("./hotkey");
const storage = require("./storage");

let mainWin = null;
let popupWin = null;
let tray = null;
let backendProc = null;
let llmProc = null;
let backendPort = 0;
let llmPort = 0;
let backendToken = "";
let volumeTimer = null;
let showPopupEnabled = true;
let isQuitting = false;

const hotkey = new GlobalHotkey();

const gotLock = app.requestSingleInstanceLock();
if (!gotLock) {
  app.quit();
} else {
  app.on("second-instance", () => {
    if (mainWin) {
      if (mainWin.isMinimized()) mainWin.restore();
      mainWin.show();
      mainWin.focus();
    }
  });
}

function getFreePort() {
  return new Promise((resolve, reject) => {
    const srv = net.createServer();
    srv.unref();
    srv.on("error", reject);
    srv.listen(0, "127.0.0.1", () => {
      const { port } = srv.address();
      srv.close(() => resolve(port));
    });
  });
}

async function backendFetch(endpoint, method = "GET", body = null) {
  const res = await fetch(`http://127.0.0.1:${backendPort}${endpoint}`, {
    method,
    headers: {
      "X-Veloscribe-Token": backendToken,
      ...(body ? { "Content-Type": "application/json" } : {}),
    },
    body: body ? JSON.stringify(body) : undefined,
  });
  if (!res.ok) {
    throw new Error(`Backend ${endpoint} failed: ${res.status}`);
  }
  return res.json();
}

async function waitForBackend(timeoutMs = 20000) {
  const deadline = Date.now() + timeoutMs;
  while (Date.now() < deadline) {
    try {
      const data = await backendFetch("/health");
      if (data.ok) return;
    } catch {
      await new Promise((r) => setTimeout(r, 250));
    }
  }
  throw new Error("Python backend did not start in time");
}

function getModelsDir() {
  return path.join(app.getPath("userData"), "models");
}

function getLlmModelPath() {
  return path.join(getModelsDir(), "qwen2.5-3b-instruct-q4_k_m.gguf");
}

function getLlamaServerPath() {
  if (app.isPackaged) {
    return path.join(process.resourcesPath, "bin", "llama-server.exe");
  }
  const localBin = path.join(__dirname, "..", "bin", "llama-server.exe");
  if (fs.existsSync(localBin)) return localBin;
  return path.join(getModelsDir(), "llama-server.exe");
}

async function startLlmServerIfReady() {
  if (llmProc && !llmProc.killed) return llmPort;
  const serverExe = getLlamaServerPath();
  const modelPath = getLlmModelPath();
  if (!fs.existsSync(serverExe) || !fs.existsSync(modelPath)) return 0;

  llmPort = await getFreePort();
  llmProc = spawn(
    serverExe,
    ["--host", "127.0.0.1", "--port", String(llmPort), "-m", modelPath, "-c", "2048", "-t", "6"],
    { stdio: ["ignore", "ignore", "pipe"], windowsHide: true }
  );
  return llmPort;
}

function startBackend() {
  const isPackaged = app.isPackaged;
  const cmd = isPackaged
    ? path.join(process.resourcesPath, "backend", "veloscribe-backend.exe")
    : path.join(__dirname, "..", "backend", ".venv", "Scripts", "python.exe");
  const args = isPackaged
    ? ["--port", String(backendPort), "--llm-port", String(llmPort), "--token", backendToken]
    : [path.join(__dirname, "..", "backend", "server.py"), "--port", String(backendPort), "--llm-port", String(llmPort), "--token", backendToken];

  backendProc = spawn(cmd, args, {
    stdio: ["ignore", "pipe", "pipe"],
    windowsHide: true,
  });
  backendProc.stderr.on("data", (chunk) => {
    // Only log startup/system errors, never dictated text.
    const msg = chunk.toString().trim();
    if (msg && msg.toLowerCase().includes("error")) {
      console.error("[backend]", msg);
    }
  });
}

function setTrayListening(listening) {
  if (!tray) return;
  const iconName = listening ? "tray-listening.png" : "tray-idle.png";
  const img = nativeImage.createFromPath(path.join(__dirname, "..", "assets", iconName));
  tray.setImage(img);
  tray.setToolTip(listening ? "Veloscribe — Listening..." : "Veloscribe");
}

function startVolumePoll() {
  stopVolumePoll();
  volumeTimer = setInterval(async () => {
    try {
      const { level } = await backendFetch("/volume");
      if (popupWin && !popupWin.isDestroyed()) {
        popupWin.webContents.send("popup-volume", level);
      }
    } catch {
      // Ignore transient poll errors.
    }
  }, 80);
}

function stopVolumePoll() {
  if (volumeTimer) {
    clearInterval(volumeTimer);
    volumeTimer = null;
  }
}

function showPopup() {
  if (!showPopupEnabled || !popupWin || popupWin.isDestroyed()) return;
  const { workArea } = screen.getPrimaryDisplay();
  const width = 390;
  const height = 64;
  const x = Math.round(workArea.x + (workArea.width - width) / 2);
  const y = Math.round(workArea.y + workArea.height - height - 18);
  popupWin.setBounds({ x, y, width, height });
  popupWin.showInactive();
}

function hidePopup() {
  if (popupWin && !popupWin.isDestroyed()) {
    popupWin.hide();
  }
}

function createWindows() {
  mainWin = new BrowserWindow({
    width: 1020,
    height: 740,
    minWidth: 720,
    minHeight: 560,
    title: "Veloscribe",
    autoHideMenuBar: true,
    icon: path.join(__dirname, "..", "assets", "icon.ico"),
    webPreferences: {
      preload: path.join(__dirname, "preload.js"),
      contextIsolation: true,
      nodeIntegration: false,
    },
  });

  mainWin.loadFile(path.join(__dirname, "..", "renderer", "veloscribe-ui.html"));

  mainWin.on("close", (e) => {
    if (!isQuitting) {
      e.preventDefault();
      mainWin.hide();
    }
  });

  popupWin = new BrowserWindow({
    width: 390,
    height: 64,
    frame: false,
    transparent: true,
    alwaysOnTop: true,
    focusable: false,
    skipTaskbar: true,
    resizable: false,
    show: false,
    webPreferences: {
      preload: path.join(__dirname, "popup-preload.js"),
      contextIsolation: true,
      nodeIntegration: false,
    },
  });
  popupWin.setAlwaysOnTop(true, "screen-saver");
  popupWin.loadFile(path.join(__dirname, "popup.html"));
}

function createTray() {
  const iconPath = path.join(__dirname, "..", "assets", "tray-idle.png");
  tray = new Tray(nativeImage.createFromPath(iconPath));
  tray.setToolTip("Veloscribe");
  const menu = Menu.buildFromTemplate([
    {
      label: "Open Veloscribe",
      click: () => {
        if (mainWin) {
          mainWin.show();
          mainWin.focus();
        }
      },
    },
    { type: "separator" },
    {
      label: "Quit",
      click: () => {
        isQuitting = true;
        app.quit();
      },
    },
  ]);
  tray.setContextMenu(menu);
  tray.on("click", () => {
    if (mainWin) {
      mainWin.show();
      mainWin.focus();
    }
  });
}

function registerIpc() {
  ipcMain.handle("veloscribe:start", async () => {
    await backendFetch("/start", "POST");
    hotkey.setListening(true);
    setTrayListening(true);
    showPopup();
    startVolumePoll();
    return { ok: true };
  });

  ipcMain.handle("veloscribe:cancel", async () => {
    stopVolumePoll();
    hidePopup();
    hotkey.setListening(false);
    setTrayListening(false);
    await backendFetch("/cancel", "POST");
    return { ok: true };
  });

  ipcMain.handle("veloscribe:stop", async (_e, opts) => {
    stopVolumePoll();
    hidePopup();
    hotkey.setListening(false);
    setTrayListening(false);
    const data = await backendFetch("/stop", "POST", opts || {});
    return data.text || "";
  });

  ipcMain.handle("veloscribe:paste", async (_e, text) => {
    return backendFetch("/paste", "POST", { text: String(text || "") });
  });

  ipcMain.handle("veloscribe:set-hotkey", (_e, code) => {
    hotkey.setHotkey(code);
    return true;
  });

  ipcMain.handle("veloscribe:capture-hotkey", () => {
    return new Promise((resolve) => {
      hotkey.removeAllListeners("captured");
      hotkey.once("captured", (code) => resolve(code));
      hotkey.startCapture();
    });
  });

  ipcMain.handle("veloscribe:set-show-popup", (_e, show) => {
    showPopupEnabled = Boolean(show);
    if (!showPopupEnabled) hidePopup();
    return true;
  });

  ipcMain.handle("veloscribe:load-state", () => storage.loadState());
  ipcMain.handle("veloscribe:save-state", (_e, nextState) => storage.saveState(nextState));
  ipcMain.handle("veloscribe:clear-history", () => storage.clearHistory());
  ipcMain.handle("veloscribe:reset-all", () => {
    const fresh = storage.resetAll();
    hotkey.setHotkey(fresh.settings.hotkey);
    showPopupEnabled = fresh.settings.showPopup;
    return fresh;
  });

  ipcMain.handle("veloscribe:download", async () => {
    await backendFetch("/download/start", "POST", { models_dir: getModelsDir() });
    while (true) {
      await new Promise((r) => setTimeout(r, 400));
      const st = await backendFetch("/download/status");
      if (mainWin && !mainWin.isDestroyed()) {
        mainWin.webContents.send("download-progress", st.percent || 0);
      }
      if (st.error) {
        throw new Error(st.error);
      }
      if (st.done) {
        const port = await startLlmServerIfReady();
        if (port) {
          await backendFetch("/llm-config", "POST", { llm_port: port });
        }
        return true;
      }
    }
  });

  ipcMain.on("popup-action", (_e, type) => {
    if (type === "hide") {
      showPopupEnabled = false;
      hidePopup();
      if (mainWin && !mainWin.isDestroyed()) {
        mainWin.webContents.send("hotkey-action", "hide-popup");
      }
      return;
    }
    if (mainWin && !mainWin.isDestroyed()) {
      mainWin.webContents.send("hotkey-action", type);
    }
  });
}

if (gotLock) {
app.whenReady().then(async () => {
  const saved = storage.loadState();
  hotkey.setHotkey(saved.settings.hotkey);
  showPopupEnabled = saved.settings.showPopup;

  backendPort = await getFreePort();
  backendToken = crypto.randomBytes(24).toString("hex");
  await startLlmServerIfReady();
  startBackend();
  await waitForBackend();

  registerIpc();
  createWindows();
  createTray();

  hotkey.on("start", () => {
    if (mainWin && !mainWin.isDestroyed()) {
      mainWin.webContents.send("hotkey-action", "start");
    }
  });
  hotkey.on("stop", () => {
    if (mainWin && !mainWin.isDestroyed()) {
      mainWin.webContents.send("hotkey-action", "stop");
    }
  });
  hotkey.on("cancel", () => {
    if (mainWin && !mainWin.isDestroyed()) {
      mainWin.webContents.send("hotkey-action", "cancel");
    }
  });
  hotkey.start();
});
}

app.on("before-quit", () => {
  isQuitting = true;
  stopVolumePoll();
  hotkey.stop();
  if (llmProc && !llmProc.killed) {
    llmProc.kill();
  }
  if (backendProc && !backendProc.killed) {
    backendProc.kill();
  }
});
