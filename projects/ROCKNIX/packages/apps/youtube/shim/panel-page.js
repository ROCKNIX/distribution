// SPDX-License-Identifier: GPL-2.0-or-later
// The page's half of the bottom-screen controls (youtube_panel.py): collects
// the videos YouTube loads and what is playing, and does what is tapped.

const path = require('path')
const { ipcRenderer } = require('electron')
const util = (name) => require(path.join(__dirname, '..', 'youtube.asar', 'src', 'preload', 'util', name))

const HOME = { browseEndpoint: { browseId: 'FEtopics' } }

// "Title" or { simpleText } or { runs: [{ text }] }
const text = (t) => typeof t === 'string' ? t : t?.simpleText || (t?.runs || []).map((r) => r.text).join('') || ''

function tile(t) {
  const id = t.contentId, command = t.onSelectCommand
  if (t.contentType !== 'TILE_CONTENT_TYPE_VIDEO' || !/^[\w-]{11}$/.test(id)) return null
  const meta = t.metadata?.tileMetadataRenderer
  const title = text(meta?.title)
  if (!title) return null
  const from = (meta.lines?.[0]?.lineRenderer?.items || []).map((i) => text(i.lineItemRenderer?.text)).join('')
  const length = (t.header?.tileHeaderRenderer?.thumbnailOverlays || [])
    .map((o) => text(o.thumbnailOverlayTimeStatusRenderer?.text)).find(Boolean) || ''
  return { id, title, from, length, command: command?.watchEndpoint ? command : { watchEndpoint: { videoId: id } } }
}

// The newer kind of card, used in search results
function lockup(l) {
  const id = l.contentId
  if (l.contentType !== 'LOCKUP_CONTENT_TYPE_VIDEO' || !/^[\w-]{11}$/.test(id)) return null
  const meta = l.metadata?.lockupMetadataViewModel
  const title = meta?.title?.content
  if (!title) return null
  const rows = meta.metadata?.contentMetadataViewModel?.metadataRows || []
  const from = rows.flatMap((r) => r.metadataParts || []).map((p) => p.text?.content).find(Boolean) || ''
  let length = ''
  const badges = (n) => {
    if (length || !n || typeof n !== 'object') return
    if (n.thumbnailBadgeViewModel?.text) length = String(n.thumbnailBadgeViewModel.text)
    else Object.values(n).forEach(badges)
  }
  badges(l.contentImage?.thumbnailViewModel?.overlays)
  const command = l.rendererContext?.commandContext?.onTap?.innertubeCommand
  return { id, title, from, length, command: command?.watchEndpoint ? command : { watchEndpoint: { videoId: id } } }
}

// Every video in a response, in the order YouTube shows them, without ads
function videosIn(node, out = new Map()) {
  if (Array.isArray(node)) node.forEach((n) => videosIn(n, out))
  else if (node && typeof node === 'object') {
    for (const [key, value] of Object.entries(node)) {
      if (key === 'tileRenderer' || key === 'lockupViewModel') {
        const v = key === 'tileRenderer' ? tile(value) : lockup(value)
        if (v && !out.has(v.id)) out.set(v.id, v)
      } else if (!/^(ad[A-Z]|promo)/.test(key)) videosIn(value, out)
    }
  }
  return out
}

module.exports = ({ isSearch, isVideo, search }) => {
  const xhr = util('xhrModifiers'), commands = util('resolveCommandModifiers')
  const lists = { browse: new Map(), search: new Map(), watch: new Map() }
  let sections = [], searchCommand = { searchEndpoint: { query: '' } }
  let searched = 0, sent = ''

  const run = (command) => { try { commands.resolveCommand(command) } catch (e) { ipcRenderer.send('duo-log', 'command: ' + e.message) } }
  const press = (keyCode) => ['keydown', 'keyup'].forEach((type) => {
    const event = new Event(type)
    event.keyCode = keyCode
    document.dispatchEvent(event)
  })

  function guide(json) {
    const entries = (json.items || []).flatMap((s) => s.guideSectionRenderer?.items || []).map((i) => i.guideEntryRenderer).filter(Boolean)
    searchCommand = entries.find((e) => e.navigationEndpoint?.searchEndpoint)?.navigationEndpoint || searchCommand
    sections = entries.filter((e) => e.navigationEndpoint?.browseEndpoint?.browseId)
      .map((e) => ({ title: text(e.formattedTitle) || text(e.title), icon: e.icon?.iconType, command: e.navigationEndpoint }))
      .filter((s) => s.title).slice(0, 5)
  }

  xhr.addResponseModifier((url, body) => { // only looks: returns nothing
    const what = /^(?:https:\/\/www\.youtube\.com)?\/youtubei\/v1\/(browse|search|next|guide)(?:\?|$)/.exec(url)?.[1]
    if (!what) return
    const json = JSON.parse(body)
    if (what === 'guide') guide(json)
    else {
      const found = videosIn(json)
      const more = !!json.continuationContents
      const key = what === 'next' ? 'watch' : what
      if (what === 'search') searched = Date.now()
      if (found.size) lists[key] = more ? new Map([...lists[key], ...found]) : found
    }
    tell()
  })

  const player = () => isVideo() && [...document.querySelectorAll('.html5-video-player')].find((p) => p.getVideoData?.()?.video_id)

  function tell() {
    const p = player(), data = p && p.getVideoData()
    const view = isVideo() ? 'watch' : isSearch() ? 'search' : 'browse'
    const state = {
      view,
      sections: sections.map((s) => s.title),
      videos: [...lists[view].values()].filter((v) => v.id !== data?.video_id).slice(0, 40)
        .map(({ id, title, from, length }) => ({ id, title, from, length })),
      media: p ? {
        title: data.title || '', time: Math.floor(p.getCurrentTime?.() || 0),
        length: data.isLive ? 0 : Math.floor(p.getDuration?.() || 0), paused: p.getPlayerState?.() === 2
      } : null
    }
    const now = JSON.stringify(state)
    if (now !== sent) ipcRenderer.send('duo-panel', JSON.parse(sent = now))
  }
  setInterval(tell, 500)
  ipcRenderer.on('duo-panel-again', () => { sent = ''; tell() })

  ipcRenderer.on('duo-tap', (_, what, value) => {
    const p = player()
    if (what === 'video') {
      const v = Object.values(lists).map((l) => l.get(value)).find(Boolean)
      if (v) run(v.command)
    } else if (what === 'section') {
      if (sections[value]) run(sections[value].command)
    } else if (what === 'home') run(sections.find((s) => s.icon === 'WHAT_TO_WATCH')?.command || HOME)
    else if (what === 'return') press(32769) // B
    else if (what === 'find') {
      search()
      if (isSearch()) return
      run(searchCommand)
      setTimeout(() => { if (!isSearch()) { search(); press(32771) } }, 1200) // Y
    } else if (what === 'play' && p) p.getPlayerState() === 2 ? p.playVideo() : p.pauseVideo()
    else if (what === 'seek' && p) p.seekTo(value, true)
    setTimeout(tell, 150)
  })

  // OK on the keyboard: search, unless YouTube did while it was typed
  return (query, since) => {
    if (!query.trim() || !isSearch()) return
    setTimeout(() => { if (searched < since && isSearch()) run({ searchEndpoint: { query } }) }, 700)
  }
}
