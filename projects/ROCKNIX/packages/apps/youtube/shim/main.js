// SPDX-License-Identifier: GPL-2.0-or-later
// Starts the unmodified VacuumTube (../youtube.asar) with two additions:
//  - preload.js puts the handheld's buttons in the order YouTube expects
//  - the Pocket Duo's bottom-screen keyboard (duo-shelf) types into YouTube
// duo-shelf shows its keyboard while /run/duo-ui/keyboard exists and sends
// what is typed through the /run/duo-ui/keys FIFO, one command per line.

// On the bottom screen (DUO_BOTTOM) every window of the app is created hidden
// with its title already set, so the compositor places it before its first frame.
if (process.env.DUO_BOTTOM) {
  const Module = require('module')
  const load = Module._load
  let wrapped
  Module._load = function (request, ...rest) {
    const mod = load.call(this, request, ...rest)
    if (request !== 'electron') return mod
    if (!wrapped) {
      const Orig = mod.BrowserWindow
      class Bottom extends Orig {
        constructor (o = {}) {
          super({ ...o, fullscreen: false, kiosk: false, title: 'YouTube Bottom', show: false })
          this.on('page-title-updated', (e) => e.preventDefault())
          let shown = false
          const realFs = this.setFullScreen.bind(this)
          this.setFullScreen = () => {}
          this.maximize = () => {}
          this.setKiosk = () => {}
          const reveal = () => { if (!shown && !this.isDestroyed()) { shown = true; realFs(true); this.showInactive() } }
          this.show = () => { if (shown) this.showInactive() }
          this.focus = () => {}
          // YouTube marks its page once it has drawn a screen: show the window then
          const probe = setInterval(() => {
            if (shown || this.isDestroyed()) return clearInterval(probe)
            this.webContents.executeJavaScript('!!document.body && [...document.body.classList].some((c) => /PAGE_TYPE/.test(c))')
              .then((ok) => { if (ok) { clearInterval(probe); setTimeout(() => { reveal(); try { require('fs').writeFileSync('/run/duo-ui/bottom-ready', '1') } catch (e) {} }, 500) } }).catch(() => {})
          }, 250)
          setTimeout(() => { reveal(); try { require('fs').writeFileSync('/run/duo-ui/bottom-ready', '1') } catch (e) {} }, 30000)
        }
      }
      wrapped = Object.create(mod, { BrowserWindow: { value: Bottom, enumerable: true } })
    }
    return wrapped
  }
}

const { app, session, ipcMain, BrowserWindow } = require('electron')
const { execFileSync } = require('child_process')
const fs = require('fs')
const path = require('path')

const upstream = path.join(__dirname, '..', 'youtube.asar')
const RUN = process.env.DUO_RUN || '/run/duo-ui'
const STATE = RUN + '/keyboard'
const KEYS = RUN + '/keys'
const GAME = RUN + '/game'

let kb = null // { fd, timer, hideTimer, page, hadGame, rest }
let typed = ''
let typedAt = 0

app.setVersion(JSON.parse(fs.readFileSync(path.join(upstream, 'package.json'), 'utf8')).version)

app.whenReady().then(() => {
  session.defaultSession.registerPreloadScript({
    type: 'frame', id: 'duo', filePath: path.join(__dirname, 'preload.js')
  })
})

const remove = (file) => { try { fs.unlinkSync(file) } catch {} }

function writeState() {
  if (kb) kb.page.send('duo-typed', typed)
  fs.writeFileSync(STATE + '.tmp', JSON.stringify({
    pid: process.pid, title: 'YouTube', length: typed.length, secret: false, reveal: false
  }))
  fs.renameSync(STATE + '.tmp', STATE)
}

const debug = (page, method, params) =>
  page.debugger.sendCommand(method, params).catch((e) => console.error('duo keyboard:', e.message))

function makeFifo(file) {
  if (fs.existsSync(file)) return
  try {
    execFileSync('mkfifo', [file])
  } catch { // not every image has mkfifo
    const env = { ...process.env }
    delete env.LD_LIBRARY_PATH
    execFileSync('python3', ['-c', 'import os, sys; os.mkfifo(sys.argv[1])', file], { env })
  }
}

// read and write: opening never blocks and never sees an end of file
function openFifo(file) {
  makeFifo(file)
  const fd = fs.openSync(file, fs.constants.O_RDWR | fs.constants.O_NONBLOCK)
  const old = Buffer.alloc(4096)
  try { while (fs.readSync(fd, old) > 0); } catch {} // leftovers
  return fd
}

function openKeyboard(page) {
  if (kb) return
  console.log('duo keyboard: opening')
  let fd
  try {
    fd = openFifo(KEYS)
    if (!page.debugger.isAttached()) page.debugger.attach('1.3')
    writeState()
  } catch (e) {
    console.error('duo keyboard:', e.message)
    if (fd !== undefined) fs.closeSync(fd)
    return
  }
  typedAt = Date.now()
  kb = { fd, page, hadGame: fs.existsSync(GAME), rest: '' }
  debug(page, 'Emulation.setFocusEmulationEnabled', { enabled: true }) // the shelf may take the focus
  // duo-shelf hides while a game runs: show it, once it can see the keyboard
  // file and the button that opened the keyboard is up again
  kb.hideTimer = setTimeout(() => { if (kb && kb.hadGame) remove(GAME) }, 200)
  kb.timer = setInterval(readKeys, 15)
  page.send('duo-keyboard', true)
}

function closeKeyboard() {
  if (!kb) return
  const { fd, page, timer, hideTimer, hadGame } = kb
  kb = null
  clearInterval(timer)
  clearTimeout(hideTimer)
  if (hadGame) fs.closeSync(fs.openSync(GAME, 'a')) // hide the shelf again
  remove(STATE)
  fs.closeSync(fd)
  if (!page.isDestroyed()) {
    page.send('duo-keyboard', false)
    BrowserWindow.fromWebContents(page)?.focus()
  }
}

function readKeys() {
  const buf = Buffer.alloc(4096)
  let n = 0
  try { n = fs.readSync(kb.fd, buf) } catch (e) { if (e.code !== 'EAGAIN') closeKeyboard() }
  if (!n) return
  const lines = (kb.rest + buf.toString('utf8', 0, n)).split('\n')
  kb.rest = lines.pop()
  for (const line of lines) {
    if (!kb) return
    command(line)
  }
}

function command(line) {
  const { page } = kb
  if (line.startsWith('t ') && line.length > 2) {
    press(page, line.slice(2))
    typed += line.slice(2)
    writeState()
  } else if (line === 'b') {
    if (!typed) return // on an empty box YouTube could take it as "go back"
    typed = [...typed].slice(0, -1).join('')
    press(page, 'Backspace')
    writeState()
  } else if (line === 'ok' || line === 'cancel') {
    closeKeyboard()
    if (line === 'ok') page.send('duo-search', typed, typedAt)
  }
}

const PUNCTUATION = {
  ' ': 32, ';': 186, ':': 186, '=': 187, '+': 187, ',': 188, '<': 188, '-': 189, '_': 189,
  '.': 190, '>': 190, '/': 191, '?': 191, '`': 192, '~': 192, '[': 219, '{': 219, '\\': 220,
  '|': 220, ']': 221, '}': 221, "'": 222, '"': 222, '!': 49, '@': 50, '#': 51, '$': 52,
  '%': 53, '^': 54, '&': 55, '*': 56, '(': 57, ')': 48
}

function press(page, key) {
  const erase = key === 'Backspace'
  const code = erase ? 8 : /^[a-z0-9]$/i.test(key) ? key.toUpperCase().charCodeAt(0) : PUNCTUATION[key] || 0
  const event = { key, windowsVirtualKeyCode: code, nativeVirtualKeyCode: code }
  debug(page, 'Input.dispatchKeyEvent', { type: 'keyDown', ...event, ...(erase ? {} : { text: key }) })
  debug(page, 'Input.dispatchKeyEvent', { type: 'keyUp', ...event })
}

ipcMain.on('duo-open', (event) => openKeyboard(event.sender))
// the Search page's layout, see search-page.js
ipcMain.on('duo-layout', (_, text) => {
  try { fs.writeFileSync(process.env.DUO_LAYOUT || '/storage/youtube-search.txt', String(text)) } catch (e) { console.error('duo layout:', e.message) }
})
ipcMain.on('duo-log', (_, text) => console.log('duo keyboard:', text))
ipcMain.on('duo-left-search', () => { typed = ''; closeKeyboard() })
app.on('web-contents-created', (_, page) => {
  page.on('destroyed', () => { if (kb && kb.page === page) closeKeyboard() })
})
app.on('will-quit', closeKeyboard)

// VacuumTube ignores the pad while its window has no focus. The shelf takes the
// focus for its keyboard, and the compositor may not hand it back. YouTube is
// the only thing on the top screen while it runs, so it always keeps the pad.
app.on('browser-window-blur', (_, win) => {
  setImmediate(() => { if (!win.isDestroyed()) win.webContents.send('focus') })
})

if (process.env.DUO_BOTTOM) {
  app.on('browser-window-created', (_, w) => {
    w.setTitle('YouTube Bottom')
    w.on('page-title-updated', (e) => { e.preventDefault(); w.setTitle('YouTube Bottom') })
    w.show = () => w.showInactive() // never takes the focus from the game
    w.focus = () => {}
  })
}
app.whenReady().then(() => require('./panel-main')({ RUN, openFifo }))

// The big round touch buttons are not needed next to a gamepad: off, once.
// Settings > Touch Overlay still turns them back on for good.
function hideTouchButtons() {
  app.setName('VacuumTube')
  const dir = app.getPath('userData')
  const file = path.join(dir, 'config.json'), done = path.join(dir, '.duo-touch-overlay')
  if (fs.existsSync(done)) return
  const config = fs.existsSync(file) ? JSON.parse(fs.readFileSync(file, 'utf8')) : {}
  fs.mkdirSync(dir, { recursive: true })
  fs.writeFileSync(file + '.duo', JSON.stringify({ ...config, touch_overlay: false }, null, 4))
  fs.renameSync(file + '.duo', file)
  fs.writeFileSync(done, '')
}
try { hideTouchButtons() } catch (e) { console.error('duo touch buttons:', e.message) }

require(upstream)
