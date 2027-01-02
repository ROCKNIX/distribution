// SPDX-License-Identifier: GPL-2.0-or-later
// Runs in every page: opens the keyboard for text boxes, gives drop-down
// lists a gamepad-friendly menu, reports how video plays, and removes ads
// from YouTube's own data before its player reads it.

const { ipcRenderer, contextBridge } = require('electron')

// ------------------------------------------------ text boxes

const NOT_TEXT = /^(button|checkbox|color|date|datetime-local|file|hidden|image|month|radio|range|reset|submit|time|week)$/
const isText = (e) => !!e && !e.disabled && !e.readOnly &&
  ((e.localName === 'input' && !NOT_TEXT.test(e.type)) || e.localName === 'textarea' || e.isContentEditable)
let pressed = 0, asked = 0, hidden = null

function deepActive() {
  let e = document.activeElement
  while (e && e.shadowRoot && e.shadowRoot.activeElement) e = e.shadowRoot.activeElement
  return e
}

function offer() { // only after the user pressed something: pages also focus by themselves
  const e = deepActive()
  if (!isText(e) || Date.now() - pressed > 800 || Date.now() - asked < 500) return
  asked = Date.now()
  hidden = e.type === 'password' ? e : null
  const search = e.type === 'search' || e.enterKeyHint === 'search' || e.enterKeyHint === 'go' ||
    /^(q|query|search|search_query)$/i.test(e.name || '') || e.getAttribute('role') === 'searchbox'
  ipcRenderer.send('field', {
    label: String(e.getAttribute('aria-label') || e.placeholder || '').slice(0, 40),
    secret: e.type === 'password', submit: search,
    length: String(e.value ?? e.textContent ?? '').length
  })
}
window.addEventListener('mousedown', (e) => { if (e.isTrusted) pressed = Date.now() }, true)
window.addEventListener('touchstart', (e) => { if (e.isTrusted) pressed = Date.now() }, true)
window.addEventListener('mouseup', () => setTimeout(offer, 60), true)
window.addEventListener('focusin', () => setTimeout(offer, 120), true)
ipcRenderer.on('reveal', (_, on) => { if (hidden) hidden.type = on ? 'text' : 'password' })

// ------------------------------------------------ drop-down lists
// The system's own menu is a separate window that the pad can't reach.

window.addEventListener('mousedown', (e) => {
  const list = e.composedPath().find((n) => n.localName === 'select')
  if (!list || list.multiple || list.size > 1 || list.disabled) return
  e.preventDefault()
  menu(list)
}, true)

function menu(list) {
  const root = document.createElement('div')
  const shadow = root.attachShadow({ mode: 'closed' })
  root.style.cssText = 'all:initial;position:fixed;inset:0;z-index:2147483647'
  const back = document.createElement('div')
  back.style.cssText = 'position:absolute;inset:0;background:#0009;display:flex;align-items:center;justify-content:center'
  const box = document.createElement('div')
  box.style.cssText = 'max-height:80%;min-width:40%;max-width:80%;overflow:auto;background:#1d2029;color:#f2f3f7;border-radius:12px;font:18px sans-serif;padding:6px 0'
  for (const o of list.options) {
    if (o.disabled || o.hidden) continue
    const row = document.createElement('div')
    row.textContent = o.label
    row.style.cssText = 'padding:12px 22px;cursor:pointer;' + (o.selected ? 'background:#3a63d8' : '')
    row.addEventListener('click', () => {
      list.value = o.value
      list.selectedIndex = o.index
      list.dispatchEvent(new Event('input', { bubbles: true }))
      list.dispatchEvent(new Event('change', { bubbles: true }))
    })
    box.append(row)
  }
  back.append(box)
  back.addEventListener('click', () => root.remove())
  shadow.append(back)
  ;(document.fullscreenElement || document.documentElement).append(root)
}

// ------------------------------------------------ player, for the bottom screen

let told = 'null'
function player() { // the video that matters: not a small preview
  return [...document.querySelectorAll('video')]
    .filter((v) => v.readyState > 0 && v.videoWidth && v.getBoundingClientRect().width >= innerWidth * 0.35)
    .sort((a, b) => a.paused - b.paused || b.clientWidth * b.clientHeight - a.clientWidth * a.clientHeight)[0]
}
function tell() {
  const v = player()
  const s = v ? { time: Math.floor(v.currentTime), length: isFinite(v.duration) ? Math.floor(v.duration) : 0, paused: v.paused } : null
  const text = JSON.stringify(s)
  if (text !== told) { told = text; ipcRenderer.send('media', s) }
}
setInterval(tell, 1000)
for (const what of ['play', 'pause', 'seeked', 'emptied']) window.addEventListener(what, tell, true)
ipcRenderer.on('media', (_, what, n) => {
  const v = player()
  if (!v) return
  if (what === 'play') v.paused ? v.play().catch(() => {}) : v.pause()
  else if (what === 'seek' && isFinite(v.duration)) v.currentTime = Math.min(Math.max(n, 0), v.duration)
})

// ------------------------------------------------ video report, for the log

// Pauses in drawing the page itself, while a video plays: if they match the
// dropped frames, the whole picture hangs and not just the video.
let last = null, gaps = 0, longest = 0, drawn = 0
function draw(t) {
  if (!last) { drawn = 0; return }
  if (drawn && t - drawn > 20) gaps++
  if (drawn) longest = Math.max(longest, t - drawn)
  drawn = t
  requestAnimationFrame(draw)
}
setInterval(() => {
  const v = [...document.querySelectorAll('video')].find((x) => !x.paused && x.videoWidth)
  if (!v) { last = null; return }
  const q = v.getVideoPlaybackQuality()
  if (last && last.v === v && q.totalVideoFrames >= last.total) { // counters restart with every new video
    const shown = q.totalVideoFrames - last.total
    ipcRenderer.send('video', `${location.hostname} ${v.videoWidth}x${v.videoHeight} ` +
      `${(shown / 10).toFixed(1)} fps, dropped ${q.droppedVideoFrames - last.dropped} of ${shown}` +
      (document.fullscreenElement ? ', fullscreen' : '') +
      `, page pauses ${gaps} (longest ${Math.round(longest)} ms)`)
  }
  const first = !last
  last = { v, total: q.totalVideoFrames, dropped: q.droppedVideoFrames }
  gaps = longest = 0
  if (first && !drawn) requestAnimationFrame(draw)
}, 10000)

// ------------------------------------------------ search results
// Takes results that lead to known dangerous sites off the page, and only
// those. The browser compares them with its own list: nothing is sent out.

const SEARCH_SITES = /(^|\.)(duckduckgo\.com|google\.[a-z.]{2,6}|bing\.com|search\.brave\.com|startpage\.com|ecosia\.org|search\.yahoo\.com|qwant\.com)$/

function target(a) { // the site a result leads to, also behind the engine's own redirect
  try {
    let u = new URL(a.href)
    const q = u.searchParams
    let to = q.get('uddg') || (/^\/(url|aclk)$/.test(u.pathname) && (q.get('q') || q.get('url')))
    if (!to && u.pathname.startsWith('/ck/') && /^a1/.test(q.get('u') || '')) {
      to = atob(q.get('u').slice(2).replace(/-/g, '+').replace(/_/g, '/')) // Bing
    }
    if (to) u = new URL(to)
    return /^https?:$/.test(u.protocol) && !SEARCH_SITES.test(u.hostname) ? u.hostname : ''
  } catch { return '' }
}

function cleanResults() {
  const known = new Map() // site -> dangerous?
  const boxes = new Set() // the results taken off
  let hidden = 0, told = '', timer = null
  const sitesIn = (e) => new Set([...e.querySelectorAll('a[href]')].map(target).filter(Boolean))
  // Searching for "dangerous test" plants one fake result, a copy of a real
  // one that leads to dangerous.test (no such site): it has to disappear.
  let query = null, planted = true
  function plant() {
    const a = [...document.querySelectorAll('a[href]')].find((x) => target(x) && x.offsetHeight)
    if (!a) return
    planted = true
    const box = resultOf(a), copy = box.cloneNode(true)
    for (const x of [copy, ...copy.querySelectorAll('a[href]')]) if (x.localName === 'a') x.href = 'https://dangerous.test/'
    box.after(copy)
  }
  function resultOf(a) { // the whole result: as far up as it holds links to this site alone
    let box = a
    while (box.localName !== 'li' && box.parentElement && !box.parentElement.matches('ol, ul, main, section, body') &&
           !box.parentElement.querySelector('input, form, nav') && sitesIn(box.parentElement).size === 1) box = box.parentElement
    return box
  }
  async function check() {
    timer = null
    const p = new URLSearchParams(location.search), q = (p.get('q') || p.get('query') || p.get('p') || '').trim()
    if (q !== query) { // also when the page swaps its results without loading again
      query = q
      hidden = 0
      known.clear()
      planted = !/^dangerous\s+test$/i.test(q)
    }
    if (!planted) plant()
    const links = [...document.querySelectorAll('a[href]')].map((a) => [a, target(a)]).filter((x) => x[1])
    const ask = [...new Set(links.map((x) => x[1]))].filter((h) => !known.has(h))
    if (ask.length) {
      const bad = new Set(await ipcRenderer.invoke('dangerous', ask))
      for (const h of ask) known.set(h, bad.has(h))
    }
    for (const box of boxes) { // the page may use the same place for another result
      const inside = [box, ...box.querySelectorAll('a[href]')].filter((x) => x.localName === 'a')
      if (box.isConnected && inside.some((x) => known.get(target(x)))) continue
      boxes.delete(box)
      box.style.removeProperty('display')
      for (const x of inside) delete x.dataset.duoOff
    }
    let now = 0
    for (const [a, h] of links) {
      if (!known.get(h) || a.dataset.duoOff) continue
      const box = resultOf(a)
      for (const x of [a, ...box.querySelectorAll('a[href]')]) x.dataset.duoOff = '1'
      box.style.setProperty('display', 'none', 'important')
      boxes.add(box)
      now++
    }
    hidden += now
    const state = known.size + ' ' + hidden
    if (known.size && state !== told) { told = state; ipcRenderer.send('results', known.size, hidden, now) }
  }
  const soon = () => { timer ??= setTimeout(() => check().catch((e) => console.error('results:', e.message)), 60) }
  new MutationObserver(soon).observe(document, { childList: true, subtree: true, attributes: true, attributeFilter: ['href'] })
  soon()
}
if (SEARCH_SITES.test(location.hostname)) cleanResults()

// ------------------------------------------------ our start page

if (location.protocol === 'file:' && location.pathname.endsWith('/home.html')) {
  window.addEventListener('click', (e) => {
    if (e.isTrusted && e.target.closest?.('#search')) ipcRenderer.send('search')
  }, true)
  ipcRenderer.on('typing', (_, text, message) => {
    const box = document.getElementById('search'), words = document.getElementById('words')
    if (!box) return
    box.classList.toggle('on', text !== null)
    words.textContent = text !== null ? text : message || 'Search or type an address'
    words.classList.toggle('typed', text !== null)
  })
}

// ------------------------------------------------ YouTube's videos, for the bottom screen

if (/^(www|m)\.youtube\.com$/.test(location.hostname)) {
  const CARDS = 'ytd-video-renderer, yt-lockup-view-model, ytd-rich-item-renderer, ytd-compact-video-renderer, ytd-grid-video-renderer, ytd-playlist-panel-video-renderer'
  // YouTube keeps the pages you left in the background: only look at this one
  const area = () => document.querySelector(location.pathname === '/watch' ? 'ytd-watch-flexy'
    : location.pathname === '/results' ? 'ytd-search' : 'ytd-browse:not([hidden])')
  const idOf = (a) => { try { return new URL(a.href).searchParams.get('v') } catch { return null } }
  let sent = ''
  function list() {
    const here = new URLSearchParams(location.search).get('v'), out = new Map()
    for (const card of area()?.querySelectorAll(CARDS) || []) {
      if (out.size >= 30) break
      const id = [...card.querySelectorAll('a[href*="/watch?v="]')].map(idOf).find(Boolean)
      const head = card.querySelector('h3, #video-title') // ads have no heading
      const title = (head?.title || head?.innerText || head?.textContent || '').trim().replace(/\s+/g, ' ')
      if (!id || !title || id === here || out.has(id)) continue
      const badges = [...card.querySelectorAll('badge-shape, ytd-thumbnail-overlay-time-status-renderer')].map((b) => b.textContent.trim())
      const from = [...card.querySelectorAll('ytd-channel-name a, ytd-channel-name #text, yt-content-metadata-view-model span')].map((x) => x.textContent.trim()).find(Boolean)
      out.set(id, { id, title: title.slice(0, 120), from: (from || '').slice(0, 60), length: badges.find((b) => /^\d+(:\d\d)+$/.test(b)) || '' })
    }
    const text = JSON.stringify([...out.values()])
    if (text !== sent) { sent = text; ipcRenderer.send('videos', [...out.values()]) }
  }
  setInterval(list, 1500)
  window.addEventListener('yt-navigate-finish', () => setTimeout(list, 400), true)
  ipcRenderer.on('open-video', (_, id) => {
    const a = [...area()?.querySelectorAll('a[href*="/watch?v="]') || []].find((x) => idOf(x) === id)
    if (a) a.click() // YouTube's own way: no reload, and fullscreen stays
    else location.href = '/watch?v=' + id
  })
}

// ------------------------------------------------ YouTube

function cleanYouTube() {
  const KEYS = ['adPlacements', 'adSlots', 'playerAds', 'adBreakHeartbeatParams']
  const clean = (o) => {
    if (o && typeof o === 'object') {
      for (const part of [o, o.playerResponse]) {
        if (part && typeof part === 'object') for (const k of KEYS) if (k in part) delete part[k]
      }
    }
    return o
  }
  const parse = JSON.parse
  JSON.parse = function (...a) { return clean(parse.apply(this, a)) }
  const json = Response.prototype.json
  Response.prototype.json = function () { return json.call(this).then(clean) }
  let first
  Object.defineProperty(window, 'ytInitialPlayerResponse', {
    configurable: true, get: () => first, set: (v) => { first = clean(v) }
  })
}

if (/(^|\.)youtube(-nocookie)?\.com$/.test(location.hostname)) {
  try { contextBridge.executeInMainWorld({ func: cleanYouTube }) } catch (e) { console.error('YouTube filter:', e.message) }
  setInterval(() => { // what still gets through
    document.querySelector('.ytp-skip-ad-button, .ytp-ad-skip-button-modern, .ytp-ad-skip-button')?.click()
  }, 700)
}
