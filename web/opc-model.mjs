// A monthly distribution supports one breakdown at a time. Only the full-release
// tables include intersections. Never estimate them by joining distributions.
export const fields = ['breach', 'status', 'category', 'risk', 'notification', 'effort', 'influence']
export const sum = values => values.reduce((a,b) => a+b, 0)
export const pct = (n,d) => d ? (100*n/d).toFixed(1) + '%' : '—'
export const labels = (data, by) => Object.keys(data.months[0][by])

export function parse(data, hash) {
  const all = {start:0, end:data.months.length-1, by:'breach', value:null}
  if (!hash || hash === '#all') return all
  const q = new URLSearchParams(hash.replace(/^#/, ''))
  const start = data.months.findIndex(m => m.month === q.get('from'))
  const end = data.months.findIndex(m => m.month === q.get('to'))
  const by = q.get('by') ?? all.by
  const v = q.get('value')
  const keys = [...q.keys()]
  if (start < 0 || end < start || !fields.includes(by) ||
      keys.some(k => !['from','to','by','value'].includes(k)) ||
      new Set(keys).size !== keys.length ||
      (v !== null && (!/^\d$/.test(v) || +v >= labels(data,by).length))) return null
  return {start, end, by, value:v === null ? null : +v}
}

export function fragment(data, {start, end, by, value}) {
  const q = new URLSearchParams({from:data.months[start].month, to:data.months[end].month})
  if (by !== 'breach' || value !== null) q.set('by',by)
  if (value !== null) q.set('value',value)
  return '#' + q
}

export function summarize(data, {start, end, by, value}) {
  const names = labels(data, by)
  const name = value === null ? 'All records' : names[value]
  const count = m => value === null ? m.total : m[by][name]
  const partial = end === data.months.length-1 && data.lastMonthPartial
  const compare = start >= 12 && end-start < 12 && !partial
  const months = data.months.slice(start, end+1)
  const rows = months.map((m,i) => {
    const prior = compare ? data.months[start+i-12] : null
    return {month:m.month, total:m.total, n:count(m), partial:partial && i===end-start,
            previous:prior?.month, prior:prior ? count(prior) : null}
  })
  const total = sum(rows.map(r => r.total))
  const selected = sum(rows.map(r => r.n))
  const before = compare ? sum(rows.map(r => r.prior)) : null
  const delta = compare ? selected-before : null
  const change = before ? (delta > 0 ? '+' : '') + pct(delta,before) : null
  const groups = names.map(label => ({label,n:sum(months.map(m => m[by][label]))}))
  return {rows,total,selected,before,delta,change,compare,partial,name,groups}
}

export function selectedCSV(data, state) {
  const view = summarize(data,state)
  const lines = [['release','receipt_month','coverage','field','series','rows','monthly_total',
                  'prior_receipt_month','prior_series_rows']]
  for (const r of view.rows) lines.push([data.reference,r.month,
    r.partial ? 'Through ' + data.lastReceipt : 'Full month', data.fields[state.by], view.name,
    r.n, r.total, r.previous ?? '', r.prior ?? ''])
  return lines.map(row => row.map(v => '"' + String(v).replaceAll('"','""') + '"').join(',')).join('\r\n') + '\r\n'
}
