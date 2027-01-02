// SPDX-License-Identifier: GPL-2.0-or-later
// Bottom-screen controls (youtube_panel.py, drawn by duo-shelf): writes what
// to show to /run/duo-ui/youtube and reads taps from /run/duo-ui/youtube-keys.

const { ipcMain, net } = require('electron')
const fs = require('fs')

module.exports = ({ RUN, openFifo }) => {
  const STATE = RUN + '/youtube', KEYS = RUN + '/youtube-keys'
  const PANEL = RUN + '/youtube-panel', THUMBS = RUN + '/youtube-thumbs'
  const thumbs = new Map() // video -> file, null while loading
  let page = null, state = null, on = false, fd, rest = '', written = '', soon = null

  const say = (e) => console.error('duo panel:', e.message)

  function write() {
    soon = null
    if (!on || !state) return
    const text = JSON.stringify({
      pid: process.pid, ...state,
      videos: state.videos.map((v) => ({ ...v, picture: thumbs.get(v.id) || null }))
    })
    if (text === written) return
    try {
      fs.writeFileSync(STATE + '.tmp', text)
      fs.renameSync(STATE + '.tmp', STATE)
      written = text
    } catch (e) { say(e) }
  }
  const writeSoon = () => { soon ??= setTimeout(write, 100) }

  async function thumb(id) {
    if (thumbs.has(id)) return
    thumbs.set(id, null)
    try {
      const r = await net.fetch(`https://i.ytimg.com/vi/${id}/mqdefault.jpg`)
      if (!r.ok) throw new Error('picture: HTTP ' + r.status)
      const data = Buffer.from(await r.arrayBuffer())
      if (data.length > 200000 || data[0] !== 0xff || data[1] !== 0xd8) throw new Error('picture: not a JPEG')
      const file = `${THUMBS}/${id}.jpg`
      fs.mkdirSync(THUMBS, { recursive: true })
      fs.writeFileSync(file + '.tmp', data)
      fs.renameSync(file + '.tmp', file)
      thumbs.set(id, file)
      const shown = new Set(state.videos.map((v) => v.id))
      for (const [old, path] of thumbs) { // keep the newest
        if (thumbs.size <= 120) break
        if (!path || shown.has(old)) continue
        thumbs.delete(old)
        fs.rmSync(path, { force: true })
      }
      writeSoon()
    } catch (e) { say(e) }
  }

  ipcMain.on('duo-panel', (event, now) => {
    page = event.sender
    state = now
    if (on) now.videos.forEach((v) => thumb(v.id))
    write()
  })

  function read() {
    const buf = Buffer.alloc(4096)
    let n = 0
    try { n = fs.readSync(fd, buf) } catch (e) { if (e.code !== 'EAGAIN') say(e) }
    if (!n) return
    const lines = (rest + buf.toString('utf8', 0, n)).split('\n')
    rest = lines.pop()
    for (const line of lines) {
      const [what, value] = line.split(' ')
      if (!page || page.isDestroyed()) return
      page.send('duo-tap', what, ['seek', 'section'].includes(what) ? Number(value) || 0 : value)
    }
  }

  function check() { // duo-shelf may start, stop or be an older one
    let now = false
    try { process.kill(+fs.readFileSync(PANEL, 'utf8'), 0); now = true } catch {}
    if (now === on) return
    try { if (now) fd ??= openFifo(KEYS) } catch (e) { return say(e) }
    on = now
    written = ''
    console.log('duo panel:', on ? 'on' : 'off')
    if (page && !page.isDestroyed()) page.send('duo-panel-again')
  }
  check()
  setInterval(check, 2000)
  setInterval(() => { if (on) read() }, 30)
}
