// The page's way to the app (issue #618). A sandboxed preload runs no ES modules, hence CommonJS.
const { contextBridge } = require('electron');

contextBridge.exposeInMainWorld('desktop', Object.freeze({ app: true }));
