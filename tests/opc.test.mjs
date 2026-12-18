import test from 'node:test'
import assert from 'node:assert/strict'
import {readFileSync} from 'node:fs'
import {fields, parse, fragment, summarize, selectedCSV, sum, pct} from '../web/opc-model.mjs'

const data = JSON.parse(readFileSync(new URL('../editorial/opc-receipts.json',import.meta.url)))
data.fields = {breach:'Breach type',category:'Complainant label'}
const range = '#from=2026-04&to=2026-10'
const calc = hash => summarize(data,parse(data,hash))

test('Every monthly window retains the correct denominator and comparison coverage', () => {
  let windows = 0
  for (let start=0; start<44; start++) {
    for (let end=start; end<44; end++) {
      windows++
      const n = sum(data.months.slice(start,end+1).map(m=>m.total))
      for (const by of fields) {
        const state = {start,end,by,value:null}
        const view = summarize(data,state)
        assert.deepEqual(parse(data,fragment(data,state)),state)
        assert.equal(view.total,n)
        assert.equal(sum(view.groups.map(g=>g.n)),n)
        assert.equal(view.compare,start>=12 && end-start<12 && end<43)
        assert.equal(view.rows.length,1+end-start)
        if (view.compare) assert.equal(view.before,sum(data.months.slice(start-12,end-11).map(m=>m.total)))
        else assert.equal(view.before,null)
      }
    }
  }
  assert.equal(windows,990)
})
test('Worked comparisons distinguish the release, breach type and record label', () => {
  const all = calc('#all')
  assert.equal(all.total,2622)
  assert.equal(all.partial,true)
  assert.equal(all.rows.filter(r=>r.partial).length,1)
  for (const [suffix,selected,before,change] of [
    ['',499,386,'+29.3%'],['&by=breach&value=0',393,303,'+29.7%'],
    ['&by=category&value=0',487,355,'+37.2%']
  ]) {
    const v = calc(range+suffix)
    assert.equal(v.selected,selected)
    assert.equal(v.before,before)
    assert.equal(v.delta,selected-before)
    assert.equal(v.change,change)
    assert.equal(v.total,499)
  }
})
test('Missing and inapplicable remain separate. Zero baselines have no growth rate', () => {
  const full = '#from=2023-04&to=2026-11&by=notification'
  assert.equal(calc(full+'&value=3').selected,436)
  assert.equal(calc(full+'&value=2').selected,595)
  const zero = calc('#from=2026-10&to=2026-10&by=category&value=2')
  assert.equal(zero.before,0)
  assert.equal(zero.change,null)
  assert.equal(pct(0,0),'—')
  assert.equal(pct(0,1),'0.0%')
})
test('Unknown labels, malformed links and reversed periods never select a series', () => {
  for (const extra of ['&by=__proto__','&by=toString','&value=-1','&by=status&value=2','&value=',
                       '&value=1.5','&by=risk&by=breach','&type=1','&from=2023-04']) {
    assert.equal(parse(data,range+extra),null)
  }
  for (const hash of ['#sources','#from=2023-03&to=2024-07','#from=2026-10&to=2026-04']) {
    assert.equal(parse(data,hash),null)
  }
})
test('Export is a single monthly series and distinguishes missing comparisons from zero',()=>{
  const csv = selectedCSV(data,parse(data,range+'&by=breach&value=0'))
  assert.equal(csv.trim().split('\r\n').length,8)
  assert.match(csv,/"Unauthorized access"/)
  assert.match(csv,/"2025-04"/)
  assert.doesNotMatch(csv,/Closed|Active|Likely|Unlikely/)
  const end = selectedCSV(data,parse(data,'#from=2026-11&to=2026-11'))
  assert.match(end,/"Through 2026-11-16"/)
  assert.ok(end.endsWith(',"",""\r\n'))
})
