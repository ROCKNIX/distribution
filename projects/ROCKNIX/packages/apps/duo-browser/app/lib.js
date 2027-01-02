// SPDX-License-Identifier: GPL-2.0-or-later
// The parts that don't need Electron: addresses and the ad filter.

const SEARCH = 'https://duckduckgo.com/?q='

function toUrl(text) {
  const s = text.trim()
  if (!s) return null
  if (/^https?:\/\/\S+$/i.test(s)) return s
  const local = /^(localhost|\d{1,3}(\.\d{1,3}){3})(:\d+)?(\/\S*)?$/i.test(s)
  if (local) return 'http://' + s
  if (/^[^\s/:?#]+\.[a-z]{2,}(:\d+)?([/?#]\S*)?$/i.test(s)) return 'https://' + s
  return SEARCH + encodeURIComponent(s)
}

const host = (url) => { try { return new URL(url).hostname } catch { return '' } }

// "||ads.example.com^" and "||ads.example.com^$third-party" from EasyList
function parseList(text) {
  const out = new Set()
  for (const line of text.split('\n')) {
    const m = /^\|\|([a-z0-9.-]+\.[a-z]{2,})\^(\$third-party)?\s*$/i.exec(line)
    if (m) out.add(m[1].toLowerCase())
  }
  return out
}

function listed(set, name) {
  for (let h = name; h.includes('.'); h = h.slice(h.indexOf('.') + 1)) if (set.has(h)) return true
  return false
}

// Rough "same site" test: the last two labels, three for names like bbc.co.uk
function site(name) {
  const p = name.split('.')
  const n = p.length > 2 && p[p.length - 1].length === 2 && p[p.length - 2].length <= 3 ? 3 : 2
  return p.slice(-n).join('.')
}

function isAd(set, url, pageUrl) {
  const h = host(url)
  return !!h && site(h) !== site(host(pageUrl)) && listed(set, h)
}

// Malware, scams, spyware: blocked everywhere, the page itself included
const isDangerous = (set, url) => { const h = host(url); return !!h && listed(set, h) }

// Used until EasyList has been downloaded
const BUILTIN = new Set(['doubleclick.net', 'googlesyndication.com', 'googleadservices.com',
  'adservice.google.com', 'amazon-adsystem.com', 'adnxs.com', 'taboola.com', 'outbrain.com',
  'criteo.com', 'criteo.net', 'pubmatic.com', 'rubiconproject.com', 'openx.net',
  'scorecardresearch.com', 'popads.net', 'propellerads.com', 'adsterra.com', 'exoclick.com'])

module.exports = { toUrl, host, parseList, isAd, isDangerous, BUILTIN }
