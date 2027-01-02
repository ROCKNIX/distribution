// SPDX-License-Identifier: GPL-2.0-or-later
// The Pocket Duo's bottom-screen keyboard (duo-shelf). It shows while
// /run/duo-ui/keyboard exists and sends one command per line through the
// /run/duo-ui/keys FIFO: "t <char>", "b" (backspace), "reveal <0|1>", "ok", "cancel".

const { execFileSync } = require('child_process')
const fs = require('fs')

const RUN = process.env.DUO_RUN || '/run/duo-ui'
const STATE = RUN + '/keyboard', KEYS = RUN + '/keys', GAME = RUN + '/game'
const remove = (file) => { try { fs.unlinkSync(file) } catch {} }

let kb = null

function openFifo(file) {
  if (!fs.existsSync(file)) {
    const env = { ...process.env }
    delete env.LD_LIBRARY_PATH // Electron's libraries are not for python
    execFileSync('python3', ['-c', 'import os, sys; os.mkfifo(sys.argv[1])', file], { env })
  }
  // read and write: opening never blocks and never sees an end of file
  const fd = fs.openSync(file, fs.constants.O_RDWR | fs.constants.O_NONBLOCK)
  const old = Buffer.alloc(4096)
  try { while (fs.readSync(fd, old) > 0); } catch {} // leftovers
  return fd
}

function writeState() {
  const { title, secret, reveal, length } = kb
  fs.writeFileSync(STATE + '.tmp', JSON.stringify({ pid: process.pid, title, length: length(), secret, reveal }))
  fs.renameSync(STATE + '.tmp', STATE)
}

// opts: title, secret, length(), key(char), erase(), show(on), done(ok)
function open(opts) {
  if (kb) return true
  if (!fs.existsSync(RUN + '/active')) return false // duo-shelf isn't running
  let fd
  try {
    fd = openFifo(KEYS)
    kb = { secret: false, reveal: false, ...opts, fd, rest: '', hadGame: fs.existsSync(GAME) }
    writeState()
  } catch (e) {
    console.error('keyboard:', e.message)
    if (fd !== undefined) fs.closeSync(fd)
    kb = null
    return false
  }
  // duo-shelf hides while a game runs: show it once it can see the keyboard
  // file and the button that opened the keyboard is up again
  kb.hide = setTimeout(() => { if (kb && kb.hadGame) remove(GAME) }, 200)
  kb.timer = setInterval(read, 15)
  return true
}

function close(ok = false) {
  if (!kb) return
  const k = kb
  kb = null
  clearInterval(k.timer)
  clearTimeout(k.hide)
  if (k.hadGame) fs.closeSync(fs.openSync(GAME, 'a')) // hide the shelf again
  remove(STATE)
  fs.closeSync(k.fd)
  k.done(ok)
}

function read() {
  const buf = Buffer.alloc(4096)
  let n = 0
  try { n = fs.readSync(kb.fd, buf) } catch (e) { if (e.code !== 'EAGAIN') return close() }
  if (!n) return
  const lines = (kb.rest + buf.toString('utf8', 0, n)).split('\n')
  kb.rest = lines.pop()
  for (const line of lines) {
    if (!kb) return
    if (line.startsWith('t ') && line.length > 2) kb.key(line.slice(2))
    else if (line === 'b') kb.erase()
    else if (line.startsWith('reveal ')) { kb.reveal = line.endsWith('1'); kb.show?.(kb.reveal) }
    else if (line === 'ok' || line === 'cancel') { close(line === 'ok'); return }
    writeState()
  }
}

module.exports = { RUN, openFifo, open, close, isOpen: () => !!kb }
