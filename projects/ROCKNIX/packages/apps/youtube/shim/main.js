// SPDX-License-Identifier: GPL-2.0-or-later
// Starts the unmodified VacuumTube (../youtube.asar) with two additions:
//  - preload.js puts the handheld's buttons in the order YouTube expects
//  - the Pocket Duo's bottom-screen keyboard (duo-shelf) types into YouTube
// duo-shelf shows its keyboard while /run/duo-ui/keyboard exists and sends
// what is typed through the /run/duo-ui/keys FIFO, one command per line.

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
let typed = 0

app.setVersion(JSON.parse(fs.readFileSync(path.join(upstream, 'package.json'), 'utf8')).version)

app.whenReady().then(() => {
  session.defaultSession.registerPreloadScript({
    type: 'frame', id: 'duo', filePath: path.join(__dirname, 'preload.js')
  })
})

const remove = (file) => { try { fs.unlinkSync(file) } catch {} }

function writeState() {
  fs.writeFileSync(STATE + '.tmp', JSON.stringify({
    pid: process.pid, title: 'YouTube', length: typed, secret: false, reveal: false
  }))
  fs.renameSync(STATE + '.tmp', STATE)
}

const debug = (page, method, params) =>
  page.debugger.sendCommand(method, params).catch((e) => console.error('duo keyboard:', e.message))

function makeFifo() {
  if (fs.existsSync(KEYS)) return
  try {
    execFileSync('mkfifo', [KEYS])
  } catch { // not every image has mkfifo
    const env = { ...process.env }
    delete env.LD_LIBRARY_PATH
    execFileSync('python3', ['-c', 'import os, sys; os.mkfifo(sys.argv[1])', KEYS], { env })
  }
}

function openKeyboard(page) {
  if (kb) return
  console.log('duo keyboard: opening')
  let fd
  try {
    makeFifo()
    // read and write: opening never blocks and never sees an end of file
    fd = fs.openSync(KEYS, fs.constants.O_RDWR | fs.constants.O_NONBLOCK)
    const old = Buffer.alloc(4096)
    try { while (fs.readSync(fd, old) > 0); } catch {} // leftovers
    if (!page.debugger.isAttached()) page.debugger.attach('1.3')
    writeState()
  } catch (e) {
    console.error('duo keyboard:', e.message)
    if (fd !== undefined) fs.closeSync(fd)
    return
  }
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
    debug(page, 'Emulation.setFocusEmulationEnabled', { enabled: false })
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
    typed++
    writeState()
  } else if (line === 'b') {
    if (!typed) return // on an empty box YouTube could take it as "go back"
    typed--
    press(page, 'Backspace')
    writeState()
  } else if (line === 'ok' || line === 'cancel') {
    closeKeyboard()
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
ipcMain.on('duo-log', (_, text) => console.log('duo keyboard:', text))
ipcMain.on('duo-left-search', () => { typed = 0; closeKeyboard() })
app.on('web-contents-created', (_, page) => {
  page.on('destroyed', () => { if (kb && kb.page === page) closeKeyboard() })
})
app.on('will-quit', closeKeyboard)

require(upstream)
