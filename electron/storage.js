/**
 * Encrypted local storage using Electron safeStorage (Windows DPAPI).
 * Never logs user data.
 */

const { app, safeStorage } = require("electron");
const fs = require("fs");
const path = require("path");

function getDefaultState() {
  return {
    history: [],
    words: ["Veloscribe", "Lucknow"],
    links: [
      { name: "Gmail", phrase: "my gmail", value: "" },
      { name: "LinkedIn", phrase: "my linkedin", value: "" },
      { name: "Instagram", phrase: "my instagram", value: "" },
    ],
    stats: { words: 0, count: 0 },
    settings: {
      hotkey: "ControlRight",
      showPopup: true,
      saveHistory: true,
      pasteActive: true,
      lang: "Hinglish",
      tone: "Casual",
      modelsDownloaded: false,
    },
  };
}

function getStorePath() {
  return path.join(app.getPath("userData"), "veloscribe-data.enc");
}

function loadState() {
  const defaults = getDefaultState();
  const filePath = getStorePath();
  if (!fs.existsSync(filePath)) return defaults;

  try {
    const raw = fs.readFileSync(filePath);
    let jsonStr;
    if (safeStorage.isEncryptionAvailable()) {
      jsonStr = safeStorage.decryptString(raw);
    } else {
      jsonStr = raw.toString("utf8");
    }
    const parsed = JSON.parse(jsonStr);
    return {
      ...defaults,
      ...parsed,
      stats: { ...defaults.stats, ...(parsed.stats || {}) },
      settings: { ...defaults.settings, ...(parsed.settings || {}) },
    };
  } catch {
    return defaults;
  }
}

function saveState(nextState) {
  const filePath = getStorePath();
  fs.mkdirSync(path.dirname(filePath), { recursive: true });
  const payload = JSON.stringify(nextState);
  if (safeStorage.isEncryptionAvailable()) {
    const encrypted = safeStorage.encryptString(payload);
    fs.writeFileSync(filePath, encrypted);
  } else {
    fs.writeFileSync(filePath, payload, "utf8");
  }
  return true;
}

function clearHistory() {
  const current = loadState();
  current.history = [];
  saveState(current);
  return current;
}

function resetAll() {
  const filePath = getStorePath();
  if (fs.existsSync(filePath)) {
    fs.unlinkSync(filePath);
  }
  return getDefaultState();
}

module.exports = { getDefaultState, loadState, saveState, clearHistory, resetAll };
