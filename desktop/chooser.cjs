// The device chooser's own window: the list the app sends, the device chosen back (CommonJS: a sandboxed preload)
const { contextBridge, ipcRenderer } = require('electron');

contextBridge.exposeInMainWorld('chooser', Object.freeze({
  words: ipcRenderer.sendSync('chooser:words'),
  onList: callback => { ipcRenderer.on('chooser:list', (_event, list) => callback(list)); },
  choose: id => ipcRenderer.send('chooser:choose', id),
}));
