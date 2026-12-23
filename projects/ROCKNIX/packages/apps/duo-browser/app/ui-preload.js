const { contextBridge, ipcRenderer } = require('electron')
contextBridge.exposeInMainWorld('bar', {
  send: (what, n) => ipcRenderer.send('ui', what, n),
  onState: (f) => ipcRenderer.on('state', (_, s) => f(s))
})
