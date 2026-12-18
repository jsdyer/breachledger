import test from 'node:test';
import assert from 'node:assert/strict';
import fs from 'node:fs';
import {prepare, filter, readList, safeUrl} from '../web/model.mjs';

const read = file => JSON.parse(fs.readFileSync(new URL('../'+file, import.meta.url)));
const data=read('data/latest.json'), cases=read('editorial/cases.json');
const rows=prepare(data.records,cases);

test('organization aliases, multi-word queries and no matches',()=>{
  for (const [q,id] of [['Interac','interac'],['TDSB','powerschool'],['Cape Breton Victoria','powerschool'],
    ['TaxiSaver','translink'],['McMaster','mcmaster'],['NEXCOL','nexcol'],['Bell Canada','bell']]){
    assert.equal(filter(rows,{q})[0].guide?.id,id,q);
  }
  assert.ok(filter(rows,{q:'Québec'}).length);
  assert.equal(filter(rows,{q:'_._'}).length,0);
  assert.equal(filter(rows,{q:'unknown-example-404x'}).length,0);
});
test('all breakdowns reconcile to current records',()=>{
  for(const [key,column] of Object.entries({year:'year',region:'province_or_territory',sector:'sector',cause:'cause',status:'status'})) {
    const partitions=[...new Set(rows.map(r=>r[column]))].flatMap(v=>filter(rows,{[key]:v}));
    assert.equal(partitions.length,data.count);
    assert.equal(new Set(partitions.map(r=>r.id)).size,data.count);
  }
});
test('AI evidence never inferred from a headline',()=>{
  assert.equal(filter([{terms:'airline email claims',organization_incident:'Airline'}],{q:'AI'}).length,0);
  assert.ok(filter(rows,{ai:'confirmed'}).some(r=>r.guide.id==='interac'));
  assert.equal(filter(rows,{ai:'confirmed'}).some(r=>r.guide.id==='bell'),false);
  assert.equal(filter(rows,{ai:'any'}).length,cases.filter(c=>c.ai).flatMap(c=>c.records).length);
});
test('custom watch terms, local storage and malicious links',()=>{
  const watch=['University','Transit'];
  assert.deepEqual(readList(JSON.stringify(watch)),watch);
  assert.deepEqual(readList('corrupt'),[]);
  assert.deepEqual(readList('{"old":"format"}'),[]);
  assert.ok(filter(rows,{watch}).length>0);
  assert.equal(filter(rows,{watch:[]}).length,0);
  for(const url of ['javascript:1','https://x@example.org','http://example.org','bad']) assert.equal(safeUrl(url),null);
});
