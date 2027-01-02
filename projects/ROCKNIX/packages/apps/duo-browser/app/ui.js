const $ = (id) => document.getElementById(id)
$('new').onclick = () => bar.send('new')
$('quit').onclick = () => bar.send('quit')
$('address').onclick = () => bar.send('address')
bar.onState((s) => {
  document.body.classList.toggle('panel', s.panel)
  $('tabs').replaceChildren(...s.tabs.map((t, i) => {
    const tab = document.createElement('div')
    tab.className = 'tab' + (t.on ? ' on' : '') + (t.loading ? ' loading' : '')
    const name = document.createElement('span')
    name.textContent = t.title
    const close = document.createElement('div')
    close.className = 'b'
    close.textContent = '×'
    close.onclick = (e) => { e.stopPropagation(); bar.send('close', i) }
    tab.append(name, close)
    tab.onclick = () => bar.send('tab', i)
    return tab
  }))
  const a = $('address'), editing = s.editing !== null
  a.className = editing ? 'edit' : s.message || !s.url ? 'quiet' : ''
  a.textContent = editing ? s.editing + '|' : s.message || s.url.replace(/^https:\/\//, '') || 'Press X to search or type an address'
  if (editing) a.scrollLeft = a.scrollWidth
  $('ads').textContent = s.blocked ? `${s.blocked} ads and trackers blocked` : ''
})

// For the log: the screen's real refresh rate (the system reports 0 Hz)
setTimeout(() => {
  let frames = 0, start
  requestAnimationFrame(function count(t) {
    start ??= t
    if (t - start >= 2000) return bar.send('hz', Math.round(frames / (t - start) * 1000))
    frames++
    requestAnimationFrame(count)
  })
}, 2000)
