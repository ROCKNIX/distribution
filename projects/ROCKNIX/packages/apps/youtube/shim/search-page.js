// SPDX-License-Identifier: GPL-2.0-or-later
// YouTube's Search page has its own keyboard on the top screen. With the
// bottom screen's keyboard it is only in the way: this hides it, centres the
// search bar and keeps the gamepad off the hidden keys. Nothing else changes,
// and if the parts are not found the page stays as YouTube made it.

const { ipcRenderer, webFrame } = require('electron')

const HIDE = 'data-duo-hidden', TILE = 'ytlr-tile-renderer, yt-lockup-view-model'
const RESULTS = 'ytlr-search-results'
const DOWN = 32781

const names = (el) => el.localName + ' ' + (el.getAttribute('class') || '')
const shown = (el) => { const r = el.getBoundingClientRect(); return r.width > 0 && r.height > 0 && r.bottom > 0 && r.top < innerHeight }
const label = (el) => (el.textContent || el.getAttribute('aria-label') || '').trim()

// The smallest block that holds a whole alphabet of one-letter keys
function findKeyboard() {
  const keys = new Map()
  for (const el of document.body.querySelectorAll('*')) {
    if (el.childElementCount || el.closest(TILE)) continue
    const s = label(el)
    if (/^\p{L}$/u.test(s) && shown(el) && !keys.has(s.toLowerCase())) keys.set(s.toLowerCase(), el)
  }
  if (keys.size < 20) return null
  const [first, ...others] = keys.values()
  let el = first
  while (el && !others.every((k) => el.contains(k))) el = el.parentElement
  if (!el || el === document.body) return null
  // its frame, which also holds space, delete and the like
  let named = null
  for (let p = el; p && p !== document.body; p = p.parentElement) if (/keyboard/i.test(p.localName)) named = p
  return named || el
}

function findBar(keyboard, typed) {
  const fits = (el) => {
    const r = el.getBoundingClientRect()
    return shown(el) && r.width > innerWidth * 0.1 && r.height < innerHeight * 0.25 &&
      !keyboard.contains(el) && !el.contains(keyboard) && !el.closest(TILE) && !el.closest('ytlr-guide-response')
  }
  const all = [...document.body.querySelectorAll('*')]
  const named = all.find((el) => /^[\w-]*(search|text)[\w-]*(box|bar|field|input)/i.test(el.localName) && fits(el))
  if (named) return named
  // else the line with what was typed, or the text right above the keyboard,
  // and the frame around it
  const words = all.filter((x) => !x.childElementCount && label(x) && shown(x) && !keyboard.contains(x) &&
    !x.closest(TILE) && !x.closest('ytlr-guide-response'))
  const query = typed.trim(), k = keyboard.getBoundingClientRect()
  let el = query && words.find((x) => label(x).startsWith(query) && label(x).length <= query.length + 2)
  if (!el) {
    el = words.map((x) => [x, x.getBoundingClientRect()])
      .filter(([, r]) => r.bottom <= k.top + 4 && r.right > k.left && r.left < k.right && k.top - r.bottom < innerHeight * 0.2)
      .sort((x, y) => y[1].bottom - x[1].bottom)[0]?.[0]
  }
  if (!el) return null
  const tall = Math.max(el.getBoundingClientRect().height * 2.5, innerHeight * 0.13)
  while (el.parentElement && el.parentElement !== document.body && !el.parentElement.contains(keyboard) &&
    el.parentElement.getBoundingClientRect().height <= tall && el.parentElement.getBoundingClientRect().height > 0) el = el.parentElement
  return fits(el) ? el : null
}

module.exports = ({ isSearch, isTyping, haveKeyboard, openKeyboard, press }) => {
  webFrame.insertCSS(`[${HIDE}], [${HIDE}] * { visibility: hidden !important }`)
  let keyboard = null, bar = null, typed = '', told = '', dumped = false, since = 0
  let inside = false, leaving = false

  const focusInside = () => !!keyboard?.isConnected && [...document.querySelectorAll('.zylon-focus'), document.activeElement]
    .some((el) => el && el !== document.body && keyboard.contains(el))

  // Is the highlight still above the results (microphone, suggestions, keys)?
  const above = () => {
    const results = document.querySelector(RESULTS)
    if (!results) return focusInside()
    return !!results.querySelector(TILE) && !results.querySelector('.zylon-focus')
  }

  function restore() {
    keyboard?.removeAttribute(HIDE)
    if (bar) bar.style.translate = ''
    keyboard = bar = null
    inside = leaving = false
  }

  function centre() {
    if (!bar?.isConnected || !shown(bar)) bar = findBar(keyboard, typed)
    if (!bar) return
    const r = bar.getBoundingClientRect()
    const off = innerWidth / 2 - (r.left + r.width / 2)
    if (Math.abs(off) > 2) bar.style.translate = Math.round((parseFloat(bar.style.translate) || 0) + off * (bar.offsetWidth / r.width || 1)) + 'px'
  }

  // What the page is built of, for fixing this file. No texts, only their length.
  function dump() {
    dumped = true
    const lines = []
    const walk = (el, depth) => {
      if (lines.length > 900 || depth > 40) return
      const r = el.getBoundingClientRect()
      const s = el.childElementCount ? '' : label(el)
      if (r.width && r.height) lines.push(' '.repeat(depth) + names(el).slice(0, 110) + ` [${[r.left, r.top, r.width, r.height].map(Math.round)}]` +
        (s ? ` text:${s.length}` : '') + (el === keyboard ? ' <KEYBOARD' : el === bar ? ' <BAR' : ''))
      if (!el.matches(TILE)) for (const c of el.children) walk(c, depth + 1)
    }
    walk(document.body, 0)
    ipcRenderer.send('duo-layout', `${innerWidth}x${innerHeight}\n` + lines.join('\n') + '\n')
  }

  setInterval(() => {
    if (!isSearch() || !haveKeyboard()) { since = 0; if (keyboard) restore(); return }
    since ||= Date.now()
    if (!keyboard?.isConnected) {
      restore()
      const found = findKeyboard()
      if (found && !found.querySelector(TILE)) { keyboard = found; keyboard.setAttribute(HIDE, '') }
    }
    if (keyboard) centre()
    const now = `keyboard=${keyboard ? keyboard.localName : 'not found'} bar=${bar ? bar.localName : 'not found'}`
    if (now !== told && Date.now() - since > 1500) ipcRenderer.send('duo-log', told = now)
    if (!dumped && Date.now() - since > 2500) dump()
    // the highlight comes back up from the results: type again
    const was = inside
    inside = focusInside()
    if (inside && !was && since && Date.now() - since > 3000 && !isTyping() && !leaving) openKeyboard()
  }, 200)

  // The bottom keyboard was closed: bring the highlight to the results
  function leave(wait) {
    if (!keyboard || leaving) return
    leaving = true
    let tries = 0
    const step = () => {
      if (!isSearch() || isTyping() || !above() || ++tries > 14) { inside = focusInside(); leaving = false; return }
      press(DOWN)
      setTimeout(step, 90)
    }
    setTimeout(step, wait)
  }

  return { typed: (s) => { typed = s }, leave, onKeys: () => !!keyboard && focusInside() }
}
