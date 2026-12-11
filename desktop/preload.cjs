// The page's way to the app (issue #618). A sandboxed preload runs no ES modules, hence CommonJS.
const { contextBridge, ipcRenderer } = require('electron');

contextBridge.exposeInMainWorld('desktop', Object.freeze({
  app: true,
  // a call to the site's virtual ride API, made by the app: { method, path, body, language, timeoutMs } -> { status, data } or { status: 0, error }
  site: request => ipcRenderer.invoke('desktop:site', request),
}));
