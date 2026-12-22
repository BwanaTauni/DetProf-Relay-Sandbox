// Конфиг Magma — Sandbox Demo DB mode.
// Локальные переопределения (не попадают в git и dist): config.local.js
// может задать window.MAGMA_CONFIG_LOCAL = {...} до загрузки модулей.
const local = (typeof window !== "undefined" && window.MAGMA_CONFIG_LOCAL) || {};

export const CONFIG = {
  version: "3.3",
  dbMode: "demo",
  storageKey: "magma_demo_db_v1",
  sessionKey: "magma_demo_admin",
  demoAdmin: {
    login: "admin",
    password: "magma-demo",
    note: "демо-вход для проверки двух ролей: гость и админ"
  },
  accentPresets: ["#e8590c", "#2f6f4e", "#3b5bdb", "#b03060"],
  ...local
};
