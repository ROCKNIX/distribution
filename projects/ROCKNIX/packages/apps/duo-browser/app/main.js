// SPDX-License-Identifier: GPL-2.0-or-later
// Space Rabbit, a gamepad browser for the Pocket Duo. Tabs, address and player are on the
// bottom screen (duo-shelf with browser_panel.py); without that, and while an
// address is typed, the window's own bar (ui.html) shows on top. Every tab is
// a WebContentsView, the pointer a tiny see-through view moved over the page.

const { app, session, net, screen, ipcMain, BrowserWindow, WebContentsView } = require('electron')
const { spawn } = require('child_process')
const fs = require('fs')
const path = require('path')
const { pathToFileURL } = require('url')
const { toUrl, host, parseList, isAd, isDangerous, BUILTIN } = require('./lib')
const keyboard = require('./keyboard')

const BAR_HEIGHT = 44
const PANEL = keyboard.RUN + '/browser-panel' // duo-shelf can show our controls
const STATE = keyboard.RUN + '/browser'       // what it shows
const COMMANDS = keyboard.RUN + '/browser-keys' // and what was tapped there
const CURSOR = 28
const HOME = pathToFileURL(path.join(__dirname, 'home.html')).href
const SITES = [ // the tiles; home.html has the same ones for when there is no bottom screen
  ['YouTube', 'https://www.youtube.com/', 'b3261e'], ['DuckDuckGo', 'https://duckduckgo.com/', 'b4501b'],
  ['Wikipedia', 'https://www.wikipedia.org/', '4b5468'], ['Reddit', 'https://www.reddit.com/', 'a63d12'],
  ['GitHub', 'https://github.com/', '3b3f8f'], ['GameFAQs', 'https://gamefaqs.gamespot.com/', '2c5fa8'],
  ['Internet Archive', 'https://archive.org/', '2b6b5f'], ['ROCKNIX', 'https://rocknix.org/', '6a3d8f']
].map(([title, url, colour], i) => ({ id: i + 1, title, url, colour }))
const WARNING = pathToFileURL(path.join(__dirname, 'blocked.html')).href
const DAY = 864e5
const LISTS = [ // smallest believable size, how often to renew
  { name: 'ads', file: 'easylist.txt', url: 'https://easylist.to/easylist/easylist.txt', least: 1000, age: 4 * DAY },
  { name: 'trackers', file: 'easyprivacy.txt', url: 'https://easylist.to/easylist/easyprivacy.txt', least: 1000, age: 4 * DAY },
  { name: 'dangerous', file: 'threats.txt', url: 'https://cdn.jsdelivr.net/gh/hagezi/dns-blocklists@latest/adblock/tif.mini.txt', least: 20000, age: DAY }
]
const A = 0x131, B = 0x130, X = 0x133, Y = 0x134, L1 = 0x136, R1 = 0x137, L2 = 0x138,
  R2 = 0x139, SELECT = 0x13a, START = 0x13b, L3 = 0x13d, R3 = 0x13e
const ARROWS = { 0x220: 'Up', 0x221: 'Down', 0x222: 'Left', 0x223: 'Right' }

// The Duo's graphics driver can't make the shared video buffers Chromium asks
// for ("Cannot create bo with format=(Y_UV, 420 ..."): use plain textures.
app.commandLine.appendSwitch('disable-gpu-memory-buffer-video-frames')
app.once('gpu-info-update', () => setTimeout(() => {
  const s = app.getGPUFeatureStatus()
  console.log('gpu:', ['gpu_compositing', 'rasterization', 'video_decode'].map((k) => `${k}=${s[k]}`).join(' '))
}, 3000))

app.setPath('userData', process.env.BROWSER_DATA || '/storage/.config/duo-browser')

let win, cursor
const tabs = [] // { id, view, loading, zoom, media }
let lastTab = 0
let current = null
let full = false          // a page (a video) fills the screen
let editing = null        // text in the address bar while typing
let ads = BUILTIN, trackers = new Set(), threats = new Set(['dangerous.test']), message = '', messageTimer

const none = () => ({ ads: 0, trackers: 0, dangerous: 0, results: 0 })
const own = (url) => url.startsWith(HOME) || url.startsWith(WARNING)
const home = () => HOME + (panel ? '#panel' : '') // without its tiles: they are on the bottom screen
const page = () => current.view.webContents
const alive = (wc) => wc && !wc.isDestroyed()

// ------------------------------------------------------------ the bar

let panel = false // the bottom screen has the controls
const atHome = () => !!current && page().getURL().startsWith(HOME)
// the start page has its own search bar
const bar = () => full || (panel && (editing === null || atHome())) ? 0 : BAR_HEIGHT

function refresh() {
  if (!win || win.isDestroyed() || !current) return
  const url = page().getURL()
  win.webContents.send('state', {
    tabs: panel ? [] : tabs.map((t) => ({ title: title(t), on: t === current, loading: t.loading })),
    url: own(url) ? '' : url, editing, blocked: current.blocked.ads + current.blocked.trackers, message, panel
  })
  if (atHome()) page().send('typing', editing, message)
  writeState()
}

const title = (t) => t.view.webContents.getTitle() || 'New tab'

// ------------------------------------------------------------ bottom screen

let written = '', commandFd, commandRest = ''
const mediaTab = () => (current.media ? current : tabs.find((t) => t.media && !t.media.paused))

function writeState() {
  if (commandFd === undefined || quitting) return
  const url = page().getURL(), h = page().navigationHistory, m = mediaTab()
  const text = JSON.stringify({
    pid: process.pid,
    tabs: tabs.map((t) => {
      const u = t.view.webContents.getURL()
      return { id: t.id, title: title(t).slice(0, 120), host: own(u) ? '' : host(u), on: t === current, loading: t.loading }
    }),
    url: own(url) ? '' : url.slice(0, 300), back: h.canGoBack(), forward: h.canGoForward(), loading: current.loading,
    videos: onYouTube(url) ? current.videos || [] : null, start: atHome(),
    sites: SITES.map(({ id, title, colour }) => ({ id, title, colour })),
    saved: bookmarks.some((x) => x.url === url), bookmarks: bookmarks.map(({ id, title, url }) => ({ id, title, host: host(url) })),
    media: m ? { ...m.media, title: title(m).slice(0, 120) } : null, message, blocked: current.blocked, search: current.search || null, total
  })
  if (text === written) return
  try {
    fs.writeFileSync(STATE + '.tmp', text)
    fs.renameSync(STATE + '.tmp', STATE)
    written = text
  } catch (e) { console.error('bottom screen:', e.message) }
}

const onYouTube = (url) => /^(www|m)\.youtube\.com$/.test(host(url))

// The bottom screen shows pictures from files: the browser fetches them
const THUMBS = keyboard.RUN + '/thumbs'
const thumbs = new Map() // id -> file, null while loading
async function thumb(id) {
  if (thumbs.has(id)) return
  thumbs.set(id, null)
  try {
    const r = await net.fetch(`https://i.ytimg.com/vi/${id}/mqdefault.jpg`)
    if (!r.ok) throw new Error('HTTP ' + r.status)
    const data = Buffer.from(await r.arrayBuffer())
    if (data.length > 200000 || data[0] !== 0xff || data[1] !== 0xd8) throw new Error('not a JPEG')
    fs.mkdirSync(THUMBS, { recursive: true })
    const file = `${THUMBS}/${id}.jpg`
    fs.writeFileSync(file + '.tmp', data)
    fs.renameSync(file + '.tmp', file)
    thumbs.set(id, file)
    for (const [old, path] of thumbs) { // keep the newest
      if (thumbs.size <= 120) break
      thumbs.delete(old)
      if (path) fs.rmSync(path, { force: true })
    }
    for (const t of tabs) for (const v of t.videos || []) if (v.id === id) v.picture = file
    writeSoon()
  } catch (e) { console.error('picture:', e.message) }
}
let soon = null
const writeSoon = () => { soon ??= setTimeout(() => { soon = null; writeState() }, 150) }

function checkPanel() { // duo-shelf may start, stop or be an older one
  let on = false
  try { process.kill(+fs.readFileSync(PANEL, 'utf8'), 0); on = true } catch {}
  if (on === panel) return
  panel = on
  console.log('bottom-screen controls:', on ? 'on' : 'off')
  for (const t of tabs) { // the start page has tiles only without the bottom screen
    if (t.view.webContents.getURL().startsWith(HOME)) t.view.webContents.loadURL(home()).catch(() => {})
  }
  layout()
  refresh()
}

function startPanel() {
  try { commandFd = keyboard.openFifo(COMMANDS) } catch (e) { console.error('bottom screen:', e.message); return }
  setInterval(checkPanel, 1000)
  setInterval(() => {
    const buf = Buffer.alloc(4096)
    let n = 0
    try { n = fs.readSync(commandFd, buf) } catch {}
    if (!n) return
    const lines = (commandRest + buf.toString('utf8', 0, n)).split('\n')
    commandRest = lines.pop()
    for (const line of lines) command(...line.split(' '))
  }, 25)
  checkPanel()
  refresh()
}

function command(what, value) {
  const n = Number(value)
  const tab = tabs.find((t) => t.id === n)
  if (what === 'tab' && tab) show(tab)
  else if (what === 'close' && tab) closeTab(tab)
  else if (what === 'new') newTab()
  else if (what === 'address') editAddress()
  else if (what === 'back') back()
  else if (what === 'forward') page().navigationHistory.goForward()
  else if (what === 'reload') current.loading ? page().stop() : page().reload()
  else if (what === 'home') page().loadURL(home()).catch(() => {})
  else if (what === 'save') toggleBookmark()
  else if (what === 'forget') { bookmarks = bookmarks.filter((x) => x.id !== n); storeBookmarks(); refresh() }
  else if (what === 'video' && /^[\w-]{11}$/.test(value) && onYouTube(page().getURL())) page().send('open-video', value)
  else if (what === 'find') editAddress(true)
  else if (what === 'site') {
    const site = SITES.find((x) => x.id === n)
    if (site) page().loadURL(site.url).catch(() => {})
  } else if (what === 'open') {
    const mark = bookmarks.find((x) => x.id === n)
    if (mark) page().loadURL(mark.url).catch(() => {})
  } else if (what === 'play' || (what === 'seek' && Number.isFinite(n))) mediaTab()?.view.webContents.send('media', what, n)
  else if (what === 'return') { // the Return key: one step back, at the end out
    if (full || page().navigationHistory.canGoBack() || tabs.length > 1) back()
    else app.quit()
  } else if (what === 'quit') app.quit()
}

const MARKS = path.join(app.getPath('userData'), 'bookmarks.json')
let bookmarks = []
try {
  bookmarks = JSON.parse(fs.readFileSync(MARKS, 'utf8'))
    .filter((x) => /^https?:/i.test(x.url)).map((x, i) => ({ id: i + 1, title: String(x.title), url: x.url }))
} catch {}

function toggleBookmark() {
  const url = page().getURL()
  if (!/^https?:/i.test(url)) return say('Open a page first, then save it.')
  const had = bookmarks.some((x) => x.url === url)
  if (had) bookmarks = bookmarks.filter((x) => x.url !== url)
  else bookmarks.push({ id: Math.max(0, ...bookmarks.map((x) => x.id)) + 1, title: title(current).slice(0, 120), url })
  if (storeBookmarks()) say(had ? 'Removed from favourites' : 'Added to favourites')
}

function storeBookmarks() {
  try {
    fs.mkdirSync(path.dirname(MARKS), { recursive: true })
    fs.writeFileSync(MARKS + '.tmp', JSON.stringify(bookmarks, null, 1))
    fs.renameSync(MARKS + '.tmp', MARKS)
    return true
  } catch (e) { console.error('favourites:', e.message); say('Favourites could not be saved.') }
}

function say(text) {
  message = text
  clearTimeout(messageTimer)
  messageTimer = setTimeout(() => { message = ''; refresh() }, 4000)
  refresh()
}

function layout() {
  if (!win || !current) return
  const { width, height } = win.getContentBounds()
  const top = bar()
  current.view.setBounds({ x: 0, y: top, width, height: Math.max(1, height - top) })
  pos.x = Math.min(pos.x, width - 1)
  pos.y = Math.min(pos.y, height - 1)
  drawCursor()
}

// ------------------------------------------------------------ tabs

function newTab(url = home(), background = false) {
  const view = new WebContentsView({ webPreferences: { preload: path.join(__dirname, 'preload.js'), contextIsolation: true, nodeIntegration: false } })
  const wc = view.webContents
  const tab = { id: ++lastTab, view, loading: false, zoom: 1.25, media: null, blocked: none() }
  tabs.push(tab)
  wc.setWindowOpenHandler(({ url: to, disposition }) => {
    if (/^https?:/i.test(to)) setImmediate(() => newTab(to, disposition === 'background-tab'))
    return { action: 'deny' }
  })
  wc.on('will-navigate', (e) => { if (!/^https?:/i.test(e.url)) e.preventDefault() })
  wc.on('did-start-loading', () => { tab.loading = true; refresh() })
  wc.on('did-stop-loading', () => { tab.loading = false; refresh() })
  wc.on('did-navigate', () => { tab.media = null; tab.blocked = none(); tab.search = null; tab.videos = null; wc.setZoomFactor(tab.zoom); if (tab === current) keyboard.close(); refresh() })
  wc.on('did-navigate-in-page', refresh)
  wc.on('page-title-updated', () => setImmediate(refresh))
  wc.on('did-fail-load', (_, code, text, failed, main) => {
    if (main && code !== -3 && code !== -20) // -20: we stopped it
      say(`Could not open ${host(failed) || 'the page'} (${text})`)
  })
  wc.on('render-process-gone', (_, d) => {
    console.error('page crashed:', d.reason, wc.getURL())
    if (tab === current) say('This page crashed. Press Select to load it again.')
  })
  wc.on('enter-html-full-screen', () => { if (tab === current) { full = true; layout() } })
  wc.on('leave-html-full-screen', () => { full = false; layout() })
  if (!background || !current) show(tab)
  wc.loadURL(url).catch(() => {}) // did-fail-load reports it
  refresh()
}

function show(tab) {
  keyboard.close()
  if (current && current !== tab) {
    if (full) leaveFull()
    win.contentView.removeChildView(current.view)
  }
  current = tab
  full = false
  win.contentView.addChildView(tab.view)
  win.contentView.addChildView(cursor) // adding again keeps it on top
  layout()
  tab.view.webContents.focus()
  refresh()
}

function closeTab(tab = current) {
  const i = tabs.indexOf(tab)
  if (i < 0) return
  if (tabs.length === 1) return void page().loadURL(home())
  if (tab === current) show(tabs[i + 1] || tabs[i - 1])
  tabs.splice(i, 1)
  tab.view.webContents.close()
  refresh()
}

const step = (n) => show(tabs[(tabs.indexOf(current) + n + tabs.length) % tabs.length])
const leaveFull = () => page().executeJavaScript('document.exitFullscreen().catch(() => {})').catch(() => {})

function back() {
  if (full) return void leaveFull()
  const h = page().navigationHistory
  if (h.canGoBack()) h.goBack()
  else if (tabs.length > 1) closeTab()
}

function zoom(by) {
  current.zoom = Math.min(3, Math.max(0.5, current.zoom + by))
  page().setZoomFactor(current.zoom)
  say(`Zoom ${Math.round(current.zoom * 100)}%`)
}

// ------------------------------------------------------------ typing

function editAddress(youtube = false) {
  if (keyboard.isOpen()) return
  if (full) leaveFull()
  editing = ''
  const ok = keyboard.open({
    title: youtube ? 'Search YouTube' : 'Search or address',
    length: () => editing.length,
    key: (c) => { editing += c; refresh() },
    erase: () => { editing = editing.slice(0, -1); refresh() },
    done: (go) => {
      const url = go && (youtube ? editing.trim() && 'https://www.youtube.com/results?search_query=' + encodeURIComponent(editing.trim()) : toUrl(editing))
      typed()
      editing = null
      layout()
      if (url) page().loadURL(url).catch(() => {})
      refresh()
    }
  })
  if (!ok) { editing = null; say('The bottom-screen keyboard is not running.') }
  layout()
  refresh()
}

function typed() { // the keyboard closed
  waitRelease = true // the press that closed it is not for the page
  setTimeout(() => { if (!down.size) waitRelease = false }, 100)
  win.focus()
  page().focus()
}

const PUNCTUATION = {
  ' ': 32, ';': 186, ':': 186, '=': 187, '+': 187, ',': 188, '<': 188, '-': 189, '_': 189,
  '.': 190, '>': 190, '/': 191, '?': 191, '`': 192, '~': 192, '[': 219, '{': 219, '\\': 220,
  '|': 220, ']': 221, '}': 221, "'": 222, '"': 222, '!': 49, '@': 50, '#': 51, '$': 52,
  '%': 53, '^': 54, '&': 55, '*': 56, '(': 57, ')': 48
}

function typeInPage(wc, field) {
  let n = field.length
  const debug = (method, params) => alive(wc) && wc.debugger.isAttached() &&
    wc.debugger.sendCommand(method, params).catch((e) => console.error('typing:', e.message))
  const press = (key, code, text) => {
    const event = { key, windowsVirtualKeyCode: code, nativeVirtualKeyCode: code }
    debug('Input.dispatchKeyEvent', { type: 'keyDown', ...event, ...(text ? { text } : {}) })
    debug('Input.dispatchKeyEvent', { type: 'keyUp', ...event })
  }
  const ok = keyboard.open({
    title: field.label || host(wc.getURL()) || 'Type',
    secret: field.secret,
    length: () => n,
    key: (c) => { n++; press(c, /^[a-z0-9]$/i.test(c) ? c.toUpperCase().charCodeAt(0) : PUNCTUATION[c] || 0, c) },
    erase: () => { if (n) n--; press('Backspace', 8) },
    show: (on) => { if (alive(wc)) wc.send('reveal', on) },
    done: (go) => {
      if (go && field.submit) press('Enter', 13, '\r')
      if (alive(wc)) {
        wc.send('reveal', false)
        setTimeout(() => { if (alive(wc) && wc.debugger.isAttached() && !keyboard.isOpen()) wc.debugger.detach() }, 300)
      }
      typed()
    }
  })
  if (!ok) return say('The bottom-screen keyboard is not running.')
  try {
    if (!wc.debugger.isAttached()) wc.debugger.attach('1.3')
    debug('Emulation.setFocusEmulationEnabled', { enabled: true }) // the shelf may take the focus
  } catch (e) { console.error('typing:', e.message); keyboard.close() }
}

ipcMain.on('field', (e, field) => {
  if (current && e.sender === page() && !keyboard.isOpen()) typeInPage(e.sender, field)
})
ipcMain.on('search', (e) => { if (current && e.sender === page() && atHome()) editAddress() })
ipcMain.on('videos', (e, list) => {
  const tab = tabs.find((t) => t.view.webContents === e.sender)
  if (!tab || !Array.isArray(list) || !onYouTube(e.sender.getURL())) return
  tab.videos = list.slice(0, 30).filter((v) => v && /^[\w-]{11}$/.test(v.id)).map((v) => ({
    id: v.id, title: String(v.title).slice(0, 120), from: String(v.from).slice(0, 60),
    length: String(v.length).slice(0, 9), picture: thumbs.get(v.id) || null
  }))
  tab.videos.forEach((v) => thumb(v.id))
  writeState()
})
ipcMain.on('media', (e, m) => {
  const tab = tabs.find((t) => t.view.webContents === e.sender)
  if (!tab) return
  tab.media = m && { time: Number(m.time) || 0, length: Number(m.length) || 0, paused: !!m.paused }
  writeState()
})
ipcMain.on('video', async (e, text) => {
  let codec = ''
  if (/(^|\.)youtube\.com$/.test(host(e.sender.getURL()))) { // YouTube's own "Stats for nerds"
    codec = await e.sender.executeJavaScript(
      "String(document.querySelector('#movie_player')?.getStatsForNerds?.()?.codecs || '')").catch(() => '')
  }
  console.log('video:', String(text).slice(0, 200), String(codec).slice(0, 80))
  console.log('  load:', load(), '| decoder:', await decoder(e.sender))
})

// For the log: what decodes the video, and how busy the Duo is
function decoder(wc) {
  return new Promise((done) => {
    if (!alive(wc) || keyboard.isOpen() || wc.debugger.isAttached()) return done('not checked')
    const found = {}
    const note = (_, method, params) => {
      if (method !== 'Media.playerPropertiesChanged') return
      for (const { name, value } of params.properties) found[name] = value
    }
    try { wc.debugger.attach('1.3') } catch (e) { return done(e.message) }
    wc.debugger.on('message', note)
    wc.debugger.sendCommand('Media.enable').catch(() => {})
    setTimeout(() => {
      if (alive(wc)) {
        wc.debugger.off('message', note)
        if (wc.debugger.isAttached() && !keyboard.isOpen()) wc.debugger.detach()
      }
      done(`${found.kVideoDecoderName || 'unknown'} (hardware: ${found.kIsPlatformVideoDecoder || 'unknown'})`)
    }, 1000)
  })
}

function load() { // CPU use per part since the last line, and each cluster's speed
  const use = {}
  for (const m of app.getAppMetrics()) use[m.type] = (use[m.type] || 0) + m.cpu.percentCPUUsage
  const parts = Object.entries(use).filter(([, v]) => v >= 1).map(([k, v]) => `${k} ${Math.round(v)}%`)
  const cpus = []
  try {
    const dir = '/sys/devices/system/cpu/cpufreq/'
    const get = (n, f) => fs.readFileSync(dir + n + '/' + f, 'utf8').trim()
    for (const n of fs.readdirSync(dir).filter((x) => x.startsWith('policy')).sort()) {
      const mhz = (f) => Math.round(get(n, f) / 1000)
      cpus.push(`${mhz('scaling_cur_freq')}/${mhz('cpuinfo_max_freq')} MHz ${get(n, 'scaling_governor')}`)
    }
  } catch {}
  return [...parts, ...cpus].join(', ')
}
ipcMain.handle('dangerous', (e, sites) => Array.isArray(sites)
  ? sites.slice(0, 500).filter((h) => typeof h === 'string' && isDangerous(threats, 'https://' + h)) : [])
ipcMain.on('results', (e, checked, removed, now) => { // a search page was checked
  const tab = tabs.find((t) => t.view.webContents === e.sender)
  const num = (n) => Math.min(Math.max(Math.floor(Number(n)) || 0, 0), 10000)
  if (!tab) return
  tab.search = { checked: num(checked), removed: num(removed) }
  console.log(`search ${host(e.sender.getURL())}: ${num(checked)} sites checked, ${num(removed)} results removed`)
  if (num(now)) count(null, 'results', num(now))
  writeState()
})
ipcMain.on('ui', (e, what, n) => { // taps on the bar
  if (e.sender !== win.webContents) return
  if (what === 'tab' && tabs[n]) show(tabs[n])
  else if (what === 'close') closeTab(tabs[n])
  else if (what === 'new') newTab()
  else if (what === 'address') editAddress()
  else if (what === 'quit') app.quit()
  else if (what === 'hz') console.log('screen refresh:', Number(n), 'Hz (measured)')
})

// ------------------------------------------------------------ gamepad

const pos = { x: 200, y: 200 }
let sticks = [0, 0, 0, 0], held = false, target = null
let waitRelease = false
const down = new Set()
let ticker = null, hideTimer = null, repeat = null

function drawCursor() {
  cursor.setBounds({ x: Math.round(pos.x), y: Math.round(pos.y), width: CURSOR, height: CURSOR })
}

function wakeCursor() {
  cursor.setVisible(true)
  clearTimeout(hideTimer)
  hideTimer = setTimeout(() => cursor.setVisible(false), 3000)
}

function under() { // what the pointer is over, and where in it
  if (pos.y < bar()) return { wc: win.webContents, x: Math.round(pos.x), y: Math.round(pos.y) }
  return { wc: page(), x: Math.round(pos.x), y: Math.round(pos.y - bar()) }
}

function mouse(type, extra = {}) {
  let u = under()
  // a drag stays with what it started on
  if (target && target !== u.wc && alive(target)) {
    u = { wc: target, x: u.x, y: Math.round(pos.y - (target === win.webContents ? 0 : bar())) }
  }
  if (alive(u.wc)) u.wc.sendInputEvent({ type, x: u.x, y: u.y, ...extra })
  return u.wc
}

function tick() {
  const [lx, ly, rx, ry] = sticks
  if (!lx && !ly && !rx && !ry) { clearInterval(ticker); ticker = null; return }
  if (keyboard.isOpen()) return
  const { width, height } = win.getContentBounds()
  if (lx || ly) {
    const curve = (v) => Math.sign(v) * v * v * width / 80 // slow near the middle
    pos.x = Math.min(width - 2, Math.max(0, pos.x + curve(lx)))
    pos.y = Math.min(height - 2, Math.max(0, pos.y + curve(ly)))
    drawCursor()
    wakeCursor()
    mouse('mouseMove', held ? { button: 'left', modifiers: ['leftButtonDown'] } : {})
  }
  if (rx || ry) {
    mouse('mouseWheel', { deltaX: -rx * Math.abs(rx) * 34, deltaY: -ry * Math.abs(ry) * 34, canScroll: true, hasPreciseScrollingDeltas: true })
  }
}

function key(code) {
  page().sendInputEvent({ type: 'keyDown', keyCode: code })
  page().sendInputEvent({ type: 'keyUp', keyCode: code })
}

function button(code, on) {
  on ? down.add(code) : down.delete(code)
  if (!on && ARROWS[code]) { clearTimeout(repeat); repeat = null }
  if (code === A && !on && held) { // always let go, whatever happened since
    held = false
    mouse('mouseUp', { button: 'left', clickCount: 1 })
    target = null
    return
  }
  if (keyboard.isOpen()) return // the shelf has the buttons
  if (waitRelease) { if (!down.size) waitRelease = false; return }
  if (!on) return
  if (ARROWS[code]) {
    const again = (wait) => { repeat = setTimeout(() => { if (!keyboard.isOpen()) key(ARROWS[code]); again(90) }, wait) }
    clearTimeout(repeat)
    key(ARROWS[code])
    again(400)
    return
  }
  switch (code) {
    case A:
      wakeCursor()
      held = true
      mouse('mouseMove')
      target = mouse('mouseDown', { button: 'left', clickCount: 1 })
      break
    case B: back(); break
    case X: editAddress(); break
    case Y: newTab(); break
    case L1: step(-1); break
    case R1: step(1); break
    case L2: closeTab(); break
    case R2: page().navigationHistory.goForward(); break
    case SELECT: page().reload(); break
    case START: page().loadURL(home()); break
    case L3: zoom(-0.25); break
    case R3: zoom(0.25); break
  }
}

let padProcess, quitting = false
function startPad() {
 if (process.env.DUO_BOTTOM) return
  const env = { ...process.env }
  delete env.LD_LIBRARY_PATH // Electron's libraries are not for python
  padProcess = spawn('python3', [path.join(__dirname, 'pad.py')], { env, stdio: ['ignore', 'pipe', 'inherit'] })
  let rest = ''
  padProcess.stdout.on('data', (data) => {
    const lines = (rest + data).split('\n')
    rest = lines.pop()
    for (const line of lines) {
      const [kind, ...v] = line.split(' ')
      if (kind === 'b') button(+v[0], v[1] === '1')
      else if (kind === 'a') { sticks = v.map(Number); ticker ??= setInterval(tick, 16) }
    }
  })
  padProcess.on('error', (e) => console.error('pad:', e.message))
  padProcess.on('exit', () => { if (!quitting) setTimeout(startPad, 2000) })
}

// ------------------------------------------------------------ filters

const lists = {}

function useLists() {
  ads = new Set([...BUILTIN, ...(lists.ads || [])])
  trackers = lists.trackers || trackers
  // dangerous.test does not exist (.test never does): a safe way to try the warning
  if (lists.dangerous) threats = new Set(lists.dangerous).add('dangerous.test')
}

async function loadList(l) {
  const file = path.join(app.getPath('userData'), l.file)
  const use = (text) => {
    const set = parseList(text)
    if (set.size < l.least) return false
    lists[l.name] = set
    useLists()
    return true
  }
  let age = Infinity
  try { if (use(fs.readFileSync(file, 'utf8'))) age = Date.now() - fs.statSync(file).mtimeMs } catch {}
  if (age > l.age) {
    try {
      const r = await net.fetch(l.url)
      if (!r.ok) throw new Error('HTTP ' + r.status)
      const text = await r.text()
      if (!use(text)) throw new Error('not a filter list')
      fs.writeFileSync(file + '.tmp', text)
      fs.renameSync(file + '.tmp', file)
    } catch (e) { console.error(`filter ${l.name}:`, e.message) }
  }
  console.log(`filter ${l.name}:`, lists[l.name]?.size || 0, 'sites')
}

const loadLists = () => LISTS.forEach(loadList)

// How much was stopped: per page, and in total since the first start
const TOTAL = path.join(app.getPath('userData'), 'blocked.json')
const total = none()
try {
  const old = JSON.parse(fs.readFileSync(TOTAL, 'utf8'))
  for (const k in total) total[k] = Math.max(0, Math.floor(Number(old[k]) || 0))
} catch {}
let countTimer = null

function count(tab, kind, n = 1) {
  total[kind] += n
  if (tab) tab.blocked[kind] += n
  countTimer ??= setTimeout(() => { // not for every single one
    countTimer = null
    refresh()
    try { fs.writeFileSync(TOTAL + '.tmp', JSON.stringify(total)); fs.renameSync(TOTAL + '.tmp', TOTAL) } catch (e) { console.error('counts:', e.message) }
  }, 1000)
}

function warn(wc, url) {
  console.log('dangerous site stopped:', host(url))
  setImmediate(() => { if (alive(wc)) wc.loadURL(WARNING + '#' + encodeURIComponent(host(url))).catch(() => {}) })
}

function setupSession() {
  const s = session.defaultSession
  s.webRequest.onBeforeRequest({ urls: ['http://*/*', 'https://*/*'] }, (d, done) => {
    const from = d.webContents && !d.webContents.isDestroyed() ? d.webContents.getURL() : d.referrer
    const main = d.resourceType === 'mainFrame'
    const kind = isDangerous(threats, d.url) ? 'dangerous'
      : !main && isAd(ads, d.url, from) ? 'ads' : !main && isAd(trackers, d.url, from) ? 'trackers' : null
    if (kind === 'dangerous' && main && d.webContents) warn(d.webContents, d.url)
    if (kind) count(tabs.find((t) => t.view.webContents.id === d.webContentsId), kind)
    done({ cancel: !!kind })
  })
  // nothing gets the camera, location, notifications or other programs
  const allowed = ['fullscreen', 'pointerLock', 'clipboard-sanitized-write']
  s.setPermissionRequestHandler((_, what, done) => done(allowed.includes(what)))
  s.setPermissionCheckHandler((_, what) => allowed.includes(what))
  s.on('will-download', (e) => { e.preventDefault(); say('Downloads are not supported yet.') })
}

// ------------------------------------------------------------ start

app.on('before-quit', () => {
  keyboard.close()
  quitting = true
  try { fs.unlinkSync(STATE) } catch {}
  fs.rmSync(THUMBS, { recursive: true, force: true })
  padProcess?.kill()
})
app.on('window-all-closed', () => app.quit())

app.whenReady().then(() => {
  setupSession()
  loadLists()
  setInterval(loadLists, DAY / 4)
  win = new BrowserWindow({
    fullscreen: true, frame: false, backgroundColor: '#14161c', title: process.env.DUO_BOTTOM ? 'Space Rabbit Bottom' : 'Space Rabbit',
    webPreferences: { preload: path.join(__dirname, 'ui-preload.js'), contextIsolation: true, nodeIntegration: false }
  })
  if (process.env.DUO_BOTTOM) win.on('page-title-updated', (e) => e.preventDefault())
  win.loadFile(path.join(__dirname, 'ui.html'))
  win.webContents.on('did-finish-load', refresh)
  cursor = new WebContentsView()
  cursor.setBackgroundColor('#00000000')
  cursor.webContents.loadFile(path.join(__dirname, 'cursor.html'))
  win.on('resize', layout)
  try { process.kill(+fs.readFileSync(PANEL, 'utf8'), 0); panel = true } catch {}
  newTab((process.argv.slice(1).find((a) => /^https?:/i.test(a))) || home())
  wakeCursor()
  startPad()
  startPanel()
  for (const d of screen.getAllDisplays()) console.log(`screen: ${d.size.width}x${d.size.height} ${d.displayFrequency} Hz, scale ${d.scaleFactor}`)
  console.log(`engine: Chromium ${process.versions.chrome}, Electron ${process.versions.electron}`)
})
