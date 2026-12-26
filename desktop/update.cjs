// The window of a newer version (FR-DSK-061): what the app has to say, and the button pressed told back
// (CommonJS: a sandboxed preload)
const { contextBridge, ipcRenderer } = require('electron');

contextBridge.exposeInMainWorld('update', Object.freeze({
  onSaid: callback => { ipcRenderer.on('update:said', (_event, said) => callback(said)); },
  press: name => ipcRenderer.send('update:pressed', name),
}));
