// The page's way to the app (issue #618). A sandboxed preload runs no ES modules, hence CommonJS.
const { contextBridge, ipcRenderer } = require('electron');

contextBridge.exposeInMainWorld('desktop', Object.freeze({
  app: true,
  // a call to the site's virtual ride API, made by the app: { method, path, body, language, timeoutMs } -> { status, data } or { status: 0, error }
  site: request => ipcRenderer.invoke('desktop:site', request),
  // the site's address, for the links the page builds to it (a share link, a page of the site)
  siteAddress: ipcRenderer.sendSync('desktop:site-address'),
  // the app's version, which the setup page's last line names
  version: ipcRenderer.sendSync('desktop:version'),
  // the window regained focus: the member may be back from the site's page in the browser
  onFocus: callback => { ipcRenderer.on('desktop:focus', () => callback()); },
  // "Sign in": the app's own sign-in through the site, in the system browser
  signIn: () => ipcRenderer.invoke('desktop:sign-in'),
  // a finished ride, kept on this computer first and sent when it can: the site's answer, or { kept } / { refused }
  keepRide: body => ipcRenderer.invoke('desktop:keep-ride', body),
  // the rides still on this computer, for the history: { waiting: [...], refused: [... with the site's reason] }
  waitingRides: () => ipcRenderer.invoke('desktop:waiting-rides'),
  // Guest's settings the member chose to carry into their empty account, once; else null
  guestSettings: () => ipcRenderer.invoke('desktop:guest-settings'),
  // a remembered device about to be asked for again by its name: taken at once if it is the only one found
  expectDevice: name => ipcRenderer.send('desktop:expect-device', String(name || '').slice(0, 100)),
  // the app's own search for remembered devices that are away, by their names: no window, ended by itself; the one
  // found comes to the page as one it asked for. stopSearch ends it at once, for the member's own search
  searchDevices: names => ipcRenderer.invoke('desktop:search-devices', names),
  stopSearch: () => ipcRenderer.invoke('desktop:stop-search'),
  // the graphics this computer draws with (low, medium, high); choosing another draws the page anew
  quality: ipcRenderer.sendSync('desktop:quality'),
  setQuality: value => ipcRenderer.invoke('desktop:set-quality', value),
  // a snapshot: the window as it is, a JPEG's bytes (js/shots.js)
  capture: () => ipcRenderer.invoke('desktop:capture'),
  // a ride's snapshots, [{ name, bytes }], into a folder the member chooses: { saved } or { cancelled }
  saveShots: files => ipcRenderer.invoke('desktop:save-shots', files),
  // a double click where the page has no control: the window full screen or back, as the View menu's own item
  toggleFullScreen: () => ipcRenderer.send('desktop:toggle-full-screen'),
  // an asset of the packs, by pack and file: its address in the app, or null -- then the page draws medium
  asset: (pack, file) => {
    const packs = ipcRenderer.sendSync('desktop:packs');
    return packs[pack] && packs[pack].includes(file) ? `app://trainer/packs/${pack}/${file}` : null;
  },
  // the packs the high preset draws with, downloaded when the computer lacks them: for the next ride
  fetchPacks: ids => ipcRenderer.invoke('desktop:fetch-packs', ids),
}));
