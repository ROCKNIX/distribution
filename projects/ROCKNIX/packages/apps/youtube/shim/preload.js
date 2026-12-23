// SPDX-License-Identifier: GPL-2.0-or-later
// Chromium only knows the button order of common pads. For others, like the
// Pocket Duo's, it numbers the buttons in the order of their kernel codes, so
// the d-pad is off by one and the triggers land on the right stick. This reads
// the pad's real layout from sysfs and gives YouTube the standard order.

if (window.top === window && location.host === 'www.youtube.com' && location.pathname === '/tv') {
  const { ipcRenderer } = require('electron')
  const fs = require('fs')
  const SYS = process.env.DUO_SYS || '/sys/class/input'
  const RUN = process.env.DUO_RUN || '/run/duo-ui'

  // Evdev codes in the order of the standard layout, going by the Duo's
  // printed letters: A selects and B goes back, as in EmulationStation.
  const A = 0x131, B = 0x130, X = 0x133, Y = 0x134
  const ORDER = [A, B, X, Y, 0x136, 0x137, 0x138, 0x139, 0x13a, 0x13b, 0x13d, 0x13e,
    0x220, 0x221, 0x222, 0x223]
  const STANDARD = [B, A, X, Y] // what Chromium itself puts first
  const SELECT = 8, OK = 0, SEARCH = 3, RIGHT = 15
  const ABS = { X: 0, Y: 1, Z: 2, RX: 3, RY: 4, RZ: 5, HAT_X: 16, HAT_Y: 17 }

  const native = () => Navigator.prototype.getGamepads.call(navigator)
  const read = (file) => { try { return fs.readFileSync(file, 'utf8').trim() } catch { return '' } }

  // "7cdb0000 0 0": 64-bit words, highest first -> list of set bits, ascending
  function bits(text) {
    const out = []
    text.split(/\s+/).filter(Boolean).reverse().forEach((word, i) => {
      const v = BigInt('0x' + word)
      for (let b = 0; b < 64; b++) if (v >> BigInt(b) & 1n) out.push(i * 64 + b)
    })
    return out
  }

  const layouts = {} // pad id -> { buttons: [code...], axes: [code...] }
  function layout(id) {
    const known = layouts[id]
    if (known && (known.buttons || Date.now() - known.time < 2000)) return known
    layouts[id] = { time: Date.now() }
    const m = /Vendor: ([0-9a-f]{4}) Product: ([0-9a-f]{4})/i.exec(id)
    let nodes = []
    try { nodes = fs.readdirSync(SYS).filter((n) => /^js\d+$/.test(n)) } catch {}
    for (const n of nodes) {
      const dev = `${SYS}/${n}/device`
      if (!m || read(dev + '/id/vendor') !== m[1].toLowerCase() ||
          read(dev + '/id/product') !== m[2].toLowerCase()) continue
      const keys = bits(read(dev + '/capabilities/key'))
      // joydev numbers the codes from BTN_JOYSTICK (0x120) up first,
      // then the ones from BTN_MISC (0x100) up to there
      layouts[id] = {
        buttons: [...keys.filter((c) => c >= 0x120), ...keys.filter((c) => c >= 0x100 && c < 0x120)],
        axes: bits(read(dev + '/capabilities/abs')),
        seen: {}
      }
      break
    }
    return layouts[id]
  }

  function normal(pad) {
    const down = {}
    let axes = [0, 1, 2, 3].map((i) => pad.axes[i] || 0)
    if (pad.mapping === 'standard') {
      pad.buttons.forEach((b, i) => { down[STANDARD[i] ?? ORDER[i]] = b.pressed })
    } else {
      const l = layout(pad.id)
      if (!l.buttons) return pad // not found: leave it as it is
      l.buttons.forEach((code, i) => { down[code] = !!pad.buttons[i]?.pressed })
      const axis = (code) => { const i = l.axes.indexOf(code); return i < 0 ? 0 : pad.axes[i] || 0 }
      const has = (code) => l.axes.includes(code)
      if (has(ABS.RX)) {
        axes = [axis(ABS.X), axis(ABS.Y), axis(ABS.RX), axis(ABS.RY)]
        for (const [code, button] of [[ABS.Z, 0x138], [ABS.RZ, 0x139]]) { // analog triggers rest at -1
          if (axis(code) < -0.5) l.seen[code] = true
          if (l.seen[code] && axis(code) > 0) down[button] = true
        }
      } else {
        axes = [axis(ABS.X), axis(ABS.Y), axis(ABS.Z), axis(ABS.RZ)]
      }
      const hx = axis(ABS.HAT_X), hy = axis(ABS.HAT_Y)
      if (hy < -0.5) down[0x220] = true
      if (hy > 0.5) down[0x221] = true
      if (hx < -0.5) down[0x222] = true
      if (hx > 0.5) down[0x223] = true
    }
    return { pressed: ORDER.map((code) => !!down[code]), axes }
  }

  // ---------------------------------------------- bottom-screen keyboard

  let typing = false   // the keyboard has the buttons
  let wait = false     // ignore the pad until everything is let go
  let lastOk = 0
  let onSearch = false
  let offered = false  // the keyboard opened by itself during this visit to Search
  let lastPlace = ''
  const before = {}    // pad index -> buttons that were down
  const page = (re) => !!document.body && [...document.body.classList].some((c) => re.test(c))
  // Element names from the page down to what YouTube has highlighted
  const focused = () => [...document.querySelectorAll('.zylon-focus')].map((e) => e.localName)
  const isSearch = () => page(/PAGE_TYPE_SEARCH/) || /^#\/?search/i.test(location.hash) ||
    focused().some((name) => /search-page/.test(name))
  const isVideo = () => page(/PAGE_TYPE_(WATCH|SHORTS)/)
  const haveKeyboard = () => fs.existsSync(RUN + '/active')

  let top = null // YouTube's own keyboard and search bar, see search-page.js
  let searching = false // OK was pressed: the results need a moment
  ipcRenderer.on('duo-keyboard', (_, on) => {
    typing = on
    wait = true
    if (!on) setTimeout(() => { top?.leave(searching ? 1600 : 200); searching = false }, 50)
  })
  ipcRenderer.on('duo-typed', (_, text) => top?.typed(text))

  try {
    const submit = require('./panel-page')({ isSearch, isVideo, search: () => {
      lastOk = Date.now()
      if (isSearch() && !typing && haveKeyboard()) { offered = true; openKeyboard() }
    } })
    ipcRenderer.on('duo-search', (_, query, since) => { searching = true; submit(query, since) })
  } catch (e) { ipcRenderer.send('duo-log', 'panel: ' + e.message) } // YouTube itself goes on

  function openKeyboard() {
    wait = true
    ipcRenderer.send('duo-open')
  }

  const press = (keyCode) => ['keydown', 'keyup'].forEach((type) => {
    const event = new Event(type)
    event.keyCode = keyCode
    document.dispatchEvent(event)
  })
  const watchSearch = () => {
    try {
      top = require('./search-page')({ isSearch, haveKeyboard, press, isTyping: () => typing,
        openKeyboard: () => { offered = true; openKeyboard() } })
    } catch (e) { ipcRenderer.send('duo-log', 'search page: ' + e.message) }
  }
  document.readyState === 'loading' ? addEventListener('DOMContentLoaded', watchSearch) : watchSearch()

  setInterval(() => {
    const now = isSearch()
    const names = focused()
    const place = `search=${now} page=${document.body ? [...document.body.classList].filter((c) => /PAGE_TYPE/.test(c)) : ''} ` +
      `hash=${location.hash.split('?')[0]} focus=${names.slice(-4)}`
    if (place !== lastPlace) ipcRenderer.send('duo-log', lastPlace = place)
    if (now !== onSearch) {
      onSearch = now
      offered = false
      if (!now) ipcRenderer.send('duo-left-search')
    }
    // YouTube already shows Search while its menu entry is only highlighted,
    // so wait until it is entered: by a button, or by the highlight moving in
    const entered = Date.now() - lastOk < 2500 || (names.length > 0 && !names.some((n) => /guide/.test(n)))
    if (now && !offered && !typing && !wait && entered && haveKeyboard()) {
      offered = true
      openKeyboard()
    }
  }, 150)

  navigator.getGamepads = () => {
    if (process.env.DUO_BOTTOM) return []
    const pads = [...native()].map((pad) => pad && { pad, ...normal(pad) })
    const real = pads.filter((p) => p && p.pressed)
    for (const p of real) {
      const was = before[p.pad.index] || []
      const hit = (i) => p.pressed[i] && !was[i]
      before[p.pad.index] = p.pressed
      if (typing || wait) continue
      if (hit(OK) || hit(SEARCH) || (hit(RIGHT) && onSearch)) lastOk = Date.now()
      if (((hit(SELECT) && !isVideo()) || ((hit(SEARCH) || (hit(OK) && top?.onKeys())) && isSearch())) && haveKeyboard()) {
        offered = true
        openKeyboard()
      }
    }
    if (wait && !typing && !real.some((p) => p.pressed.includes(true))) wait = false
    const quiet = typing || wait
    return pads.map((p) => {
      if (!p || !p.pressed) return p && p.pad
      return {
        id: p.pad.id, index: p.pad.index, connected: p.pad.connected,
        timestamp: p.pad.timestamp, mapping: 'standard',
        axes: quiet ? [0, 0, 0, 0] : p.axes,
        buttons: p.pressed.map((d) => {
          const on = d && !quiet
          return { pressed: on, touched: on, value: on ? 1 : 0 }
        })
      }
    })
  }
}
