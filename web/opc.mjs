import {fields, sum, pct, parse, fragment, summarize, selectedCSV} from './opc-model.mjs'

const get = id => document.getElementById(id)
const data = JSON.parse(get('payload').textContent)
const num = n => n.toLocaleString('en-CA')
const dateFormat = new Intl.DateTimeFormat('en-CA', {month:'short', year:'numeric', timeZone:'UTC'})
const date = m => dateFormat.format(new Date(m+'-01T00:00:00Z'))
const period = (a,b) => a === b ? date(a) : date(a) + ' – ' + date(b)
const notes = {
  breach:'The type describes what was reported. The cause, sector and number of Canadians affected were withheld.',
  status:'Status at extraction. A file could close and still receive follow-up. Recent reports had less time to close.',
  category:'These are the labels in the “Complainant” column. The release does not clearly define P&E or CMU.',
  risk:'RROSH means real risk of significant harm. A historical procedure allowed a reporting label without a full assessment (p. 260).',
  notification:'A blank does not establish whether anyone was notified. Some procedures tied completion of this field to the risk assessment.',
  effort:'Approximate team effort, from minimal review to more involved work. These are bands, not logged hours.',
  influence:'Historical follow-up codes range from no influence to setting future expectations. They do not measure harm prevented.'
}
function el(tag, text, cls) {
  const node = document.createElement(tag)
  if (text !== undefined) node.textContent = text
  if (cls) node.className = cls
  return node
}
function header(text,scope='col') {
  const th = el('th',text)
  th.scope = scope
  return th
}
function table(id,caption,cols) {
  const t = get(id)
  t.replaceChildren()
  t.createCaption().textContent = caption
  t.createTHead().insertRow().append(...cols.map(c => header(c)))
  return t.createTBody()
}

function drawChart(view) {
  const {rows,compare,name} = view
  const first = rows[0], last = rows.at(-1)
  const peak = Math.max(...rows.map(r => Math.max(r.n,r.prior ?? 0)))
  const tick = peak <= 8 ? 2 : peak <= 40 ? 10 : 20
  const bound = tick*Math.max(1, Math.ceil(peak/tick))
  const chart = get('chart')
  chart.replaceChildren()
  get('axis').replaceChildren(...[bound,bound/2,0].map(n => el('span',n)))
  const ticks = [date(first.month)]
  if (rows.length > 7) ticks.push(date(rows[Math.floor(rows.length/2)].month))
  if (rows.length > 1) ticks.push(date(last.month))
  get('ticks').replaceChildren(...ticks.map(t => el('span',t)))
  get('legend').replaceChildren(el('span',compare ? period(first.month,last.month) : 'Rows received','now'))
  if (compare) get('legend').append(el('span',period(first.previous,last.previous),'prior'))
  const tbody = table('rows',name + ' by month of receipt',
    ['Month','Selected','All rows',...(compare ? ['Earlier month','Earlier selected'] : [])])
  let active
  function read(button) {
    if (active === button) return
    if (active) {
      active.tabIndex = -1
      active.classList.remove('point')
    }
    active = button
    active.tabIndex = 0
    active.classList.add('point')
    get('reading').textContent = active.getAttribute('aria-label')
  }
  rows.forEach((r,i) => {
    const month = date(r.month)+(r.partial ? ' (through Nov 16)' : '')
    const contents = [num(r.n),num(r.total)]
    if (compare) contents.push(date(r.previous),num(r.prior))
    tbody.insertRow().append(header(month,'row'),...contents.map(c => el('td',c)))
    const button = el('button')
    button.type = 'button'
    button.tabIndex = -1
    button.setAttribute('aria-label',month + ' · ' + num(r.n) + (r.n===1?' row':' rows') +
      (compare ? '   /   ' + date(r.previous) + ' · ' + num(r.prior) + (r.prior===1?' row':' rows') : ''))
    function bar(n,cls) {
      const rect = el('span',undefined,cls)
      rect.style.height = (100*n/bound)+'%'
      button.append(rect)
    }
    bar(r.n,r.partial ? 'now incomplete' : 'now')
    if (compare) bar(r.prior,'prior')
    for (const event of ['focus','click','pointerenter']) button.addEventListener(event, () => read(button))
    button.addEventListener('keydown', event => {
      const pos = new Map([['ArrowRight',i+1],['ArrowLeft',i-1],['Home',0],['End',rows.length-1]])
      if (!pos.has(event.key)) return
      event.preventDefault()
      chart.children[pos.get(event.key)]?.focus()
    })
    chart.append(button)
  })
  read(chart.lastElementChild)
}

function render() {
  const {start,end,by,value} = state
  const view = summarize(data,state)
  const {total,selected,before,delta,change,groups,rows,compare,partial} = view
  get('from').value = data.months[start].month
  get('to').value = data.months[end].month
  get('by').value = by
  get('manual-link').hidden = true
  get('copy-status').textContent = ''
  get('period').textContent = period(rows[0].month,rows.at(-1).month) + (partial ? ' · to Nov 16' : '')
  get('series').textContent = view.name
  get('selected-total').replaceChildren(el('strong',num(selected)),el('span',
    value===null ? 'rows received' : 'of '+num(total)+' rows'))
  get('break-caption').textContent = data.fields[by]
  get('partial').hidden = !partial
  get('field-note').textContent = notes[by]
  get('comparison').hidden = !compare && partial
  if (compare) {
    const diff = delta > 0 ? '+' + num(delta) : num(delta)
    get('comparison').textContent = 'Same months a year earlier  ·  ' + num(before) + ' → ' + num(selected) +
      '  (' + diff + (change ? ', ' + change : '') + ')'
  } else {
    get('comparison').textContent = 'Select up to 12 complete months starting April 2024 or later to compare years.'
  }
  drawChart(view)
  const choices = get('choices')
  choices.replaceChildren()
  function add(label,n,index) {
    const choice = el('button')
    choice.type = 'button'
    choice.setAttribute('aria-pressed',String(index === value))
    const track = el('span',undefined,'track')
    track.style.width = (total ? n*100/total : 0)+'%'
    choice.append(el('span',label),el('b',num(n)),el('span',pct(n,total),'share'),track)
    choice.addEventListener('click',() => {
      update({...state,value:index})
      choices.querySelector('[aria-pressed=true]').focus({preventScroll:true})
      if (get('series').getBoundingClientRect().top < 0 && matchMedia('(max-width:810px)').matches) {
        get('period').scrollIntoView({block:'start'})
      }
    })
    choices.append(choice)
  }
  add('All records',total,null)
  groups.forEach(({label,n},i) => add(label,n,i))
  for (const a of document.querySelectorAll('.fy')) {
    const preset = parse(data,a.hash)
    if (preset?.start===start && preset.end===end) a.setAttribute('aria-current','true')
    else a.removeAttribute('aria-current')
  }
}

const compact = {risk:'RROSH',notification:'Notification',status:'Status',breach:'Type'}
function matrix() {
  const [left,right] = get('pair').value.split('-')
  const t = data.cross[left][right]
  const percent = get('mode').value === 'percent'
  const columns = Object.keys(Object.values(t)[0])
  const values = Object.values(t)
  const body = table('matrix',data.fields[left]+' by '+data.fields[right]+' · all '+num(data.total)+' records' +
    (percent ? ' · % of row' : ' · counts'),[compact[left],...columns,'Total'])
  get('matrix-title').textContent = get('matrix').caption.textContent
  for (const [key,row] of Object.entries(t)) {
    const tr = body.insertRow()
    const total = sum(Object.values(row))
    tr.append(header(key,'row'))
    for (const c of columns) {
      const n = row[c]
      const cell = el('td',percent ? pct(n,total) : num(n))
      cell.style.backgroundColor = 'rgba(41,185,157,'+(total ? n/total * 0.48 : 0)+')'
      tr.append(cell)
    }
    tr.append(el('td',num(total)))
  }
  get('matrix').createTFoot().insertRow().append(header('Total rows','row'),
    ...columns.map(c => el('td',num(sum(values.map(r=>r[c]))))),el('td',num(data.total)))
}

function update(next, message='') {
  state = next
  get('filter-note').textContent = message
  get('filter-note').hidden = !message
  history.replaceState(null,'',fragment(data,state))
  render()
}
function linked(scroll) {
  const preset = parse(data,location.hash)
  if (!preset) {
    if (/^#(from|to|by|value)=/.test(location.hash)) {
      update(parse(data,''),'This period or series is unavailable. Showing all records.')
    }
    return
  }
  state = preset
  get('filter-note').hidden = true
  render()
  if (scroll) {
    get('interactive').focus({preventScroll:true})
    get('interactive').scrollIntoView({block:'start'})
  }
}
let state = parse(data,'')
for (const m of data.months) {
  for (const id of ['from','to']) get(id).add(new Option(date(m.month),m.month))
}
for (const id of ['from','to']) get(id).onchange = () => {
  let start = get('from').selectedIndex, end = get('to').selectedIndex
  const moved = end < start
  if (moved && id==='from') end = start
  if (moved && id==='to') start = end
  update({...state,start,end},moved ? 'The other date moved to match your selection. Choose a second date to extend the period.' : '')
}
get('by').onchange = () => {
  const by = get('by').value
  if (fields.includes(by)) update({...state,by,value:null})
}
get('reset').onclick = () => update(parse(data,''))
for (const [key,targets] of Object.entries(data.cross)) {
  for (const other of Object.keys(targets)) {
    get('pair').add(new Option(compact[key]+' × '+compact[other],key+'-'+other))
  }
}
get('pair').onchange = get('mode').onchange = matrix
get('print').onclick = () => window.print()
get('download').onclick = () => {
  const a = el('a')
  a.href = URL.createObjectURL(new Blob([selectedCSV(data,state)],{type:'text/csv;charset=utf-8'}))
  a.download = 'opc-'+state.by+'-'+get('from').value+'-'+get('to').value+'.csv'
  a.click()
  setTimeout(() => URL.revokeObjectURL(a.href), 30000)
}
get('share').onclick = async () => {
  const link = location.origin + location.pathname + fragment(data,state)
  try {
    await navigator.clipboard.writeText(link)
    get('copy-status').textContent = 'Monthly view link copied.'
  } catch {
    const manual = get('manual-link')
    manual.hidden = false
    manual.value = link
    manual.select()
    get('copy-status').textContent = 'Copy the selected link.'
  }
}
get('interactive').tabIndex = -1
render()
matrix()
get('load-note').hidden = true
get('interactive').hidden = get('matrix-panel').hidden = false
window.addEventListener('hashchange',() => linked(true))
for (const link of document.querySelectorAll('.fy,.compare-link,.paths a')) {
  link.addEventListener('click',event => {
    if (link.hash === location.hash && !event.ctrlKey && !event.metaKey && !event.shiftKey) {
      event.preventDefault()
      linked(true)
    }
  })
}
linked(location.hash.startsWith('#from='))
