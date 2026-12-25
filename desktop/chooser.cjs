// The app's own list to choose from, its window -- a device, or who rides: the list the app sends, the row chosen back,
// or the one whose account is to be deleted from this computer
// (CommonJS: a sandboxed preload)
const { contextBridge, ipcRenderer } = require('electron');

contextBridge.exposeInMainWorld('chooser', Object.freeze({
  words: ipcRenderer.sendSync('chooser:words'),
  onList: callback => { ipcRenderer.on('chooser:list', (_event, list) => callback(list)); },
  choose: id => ipcRenderer.send('chooser:choose', id),
  remove: id => ipcRenderer.send('chooser:remove', id),
}));
