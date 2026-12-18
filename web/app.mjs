import {dateLabel, filter, fold, matches, prepare, readList, safeUrl} from './model.mjs';

const $ = id => document.getElementById(id);
const data = () => JSON.parse($('payload').textContent);
const tag = (type, text, className) => {
  const el=document.createElement(type);
  if(text!==undefined) el.textContent=text;
  if(className) el.className=className;
  return el;
};
function link(label, href, style) {
  const el=tag('a',label,style);
  el.href=href;
  return el;
}
function stored(key) {
  try {return readList(localStorage.getItem('coolcode:breachledger:'+key));}
  catch {return [];}
}
function store(key, items) {
  try {
    const full='coolcode:breachledger:'+key;
    if(items===null) localStorage.removeItem(full);
    else localStorage.setItem(full,JSON.stringify(items));
    return true;
  } catch {return false;}
}
function protection() {
  const boxes=[...document.querySelectorAll('.stepgroup input')];
  const remember=$('remember'), key='checklist-v1';
  const saved=stored(key);
  remember.checked=saved.length>0;
  for(const box of boxes) box.checked=saved.includes(box.value);
  function update() {
    document.querySelectorAll('.stepgroup').forEach(group => {
      group.querySelector('.counter').textContent=group.querySelectorAll('input:checked').length+
        ' of '+group.querySelectorAll('input').length+' checked';
    });
  }
  function persist() {
    update();
    const checked=boxes.filter(b=>b.checked).map(b=>b.value);
    const ok=store(key,remember.checked?checked:null);
    $('feedback').textContent=ok
      ? (remember.checked?'Ticks saved on this browser. Uncheck “Remember” to remove the saved copy.':'Ticks are only on this page. No saved copy on this browser.')
      : 'Browser storage is unavailable. Changes may not be saved or cleared. You can still print this page.';
  }
  update();
  if(remember.checked) $('feedback').textContent='Restored your saved ticks. Uncheck “Remember” to remove the saved copy.';
  for(const box of boxes) box.addEventListener('change',persist);
  remember.onchange=persist;
  $('print').onclick=()=>window.print();
  $('clear').onclick=()=>{
    if(boxes.some(b=>b.checked) && !confirm('Clear all checklist ticks on this browser?')) return;
    for(const box of boxes) box.checked=false;
    remember.checked=false;
    persist();
  };
}

function school() {
  const c=data();
  const board=$('board'), role=$('role');
  function show() {
    const group=c.groups[board.selectedIndex], entry=group.roles[role.selectedIndex];
    const evidence=c.links.find(source=>source.id===entry.source);
    $('summary').textContent=entry.summary;
    $('action').textContent=entry.action;
    $('reference').textContent=evidence.label+' ↗';
    $('reference').href=evidence.url;
    $('reference').hidden=false;
    const related={'toronto':'province=ON&board=Toronto+DSB','cape-breton':'province=NS&board=Cape+Breton+Victoria+Regional+Centre+for+Education'}[group.id];
    $('schools').hidden=!related;
    if(related) $('schools').href='/schoolcompass/?'+related;
  }
  function selectBoard(){
    const roles=c.groups[board.selectedIndex].roles;
    role.replaceChildren(...roles.map(r=>new Option(r.label,r.id)));
    $('rolelabel').hidden=roles.length<2;
    show();
  }
  board.onchange=selectBoard;
  role.onchange=show;
  const region=new URLSearchParams(location.search).get('board');
  if(region) board.value=c.groups.some(g=>g.id===region)?region:'other';
  selectBoard();
  $('groups').hidden=false;
}

function record(row) {
  const outer=tag('article',undefined,'record');
  const item=tag('details');
  const title=tag('summary');
  const titleText=tag('span',undefined,'headline');
  const meta=tag('span',row.province_or_territory+' · '+row.sector,'meta');
  if(row.guide) meta.append(tag('span','Case guide','badge'));
  if(row.status==='Under investigation') meta.append(tag('span','Under investigation','pending'));
  titleText.append(meta,tag('strong',row.organization_incident));
  title.append(tag('time',dateLabel(row.disclosed)),titleText);
  item.append(title);
  const inner=tag('div',undefined,'expanded');
  if(row.guide) {
    inner.append(link('Who was affected? Read the '+row.guide.title+' guide →','./cases/'+row.guide.id+'/','focuslink'));
  }
  inner.append(tag('p',row.summary));
  const info=tag('p','Tracker status · '+row.status+'   /   Cause · '+row.cause+'   /   Updated '+dateLabel(row.record_updated),'fine');
  inner.append(info);
  const refs=tag('div',undefined,'refs');
  const main=safeUrl(row.url);
  if(main) refs.append(link('CybersecurityNews.ca record',main.href));
  for(const href of row.sources) {
    const source=safeUrl(href);
    if(source) refs.append(link(source.hostname.replace(/^www\./,'')+' ↗',source.href));
  }
  inner.append(refs,link('What to do after a notice →','./protect/#notice'));
  item.append(inner);
  outer.append(item);
  return outer;
}

async function search() {
  const cfg=data(), query=$('search'), results=$('results'), more=$('more');
  const initial=new URLSearchParams(location.search);
  if(!query.value) query.value=(initial.get('q')||'').slice(0,120);
  const inputs=['region','year','sector','cause','status','ai'];
  const toggle=visible=>{
    $('filters').hidden=!visible;
    $('toggle').setAttribute('aria-expanded',String(visible));
  };
  $('toggle').onclick=()=>toggle($('filters').hidden);
  $('save').onsubmit=event=>event.preventDefault();
  const response=await fetch('./data/latest.json',{credentials:'omit'});
  if(!response.ok) throw new Error('Index unavailable');
  const snap=await response.json();
  if(snap.count!==snap.records.length || !snap.count) throw new Error('Incomplete index');
  if(snap.checkedAt!==cfg.checkedAt) {
    $('dates').textContent='Showing the index checked '+dateLabel(snap.checkedAt)+' UTC. A publication is in progress. Reload to get the matching charts.';
  }
  if(Date.now()-Date.parse(snap.checkedAt)>3*86400000) {
    $('dates').textContent+=' · This copy is over three days old. Check the original source for recent reports.';
  }
  const rows=prepare(snap.records,cfg.cases);
  for(const [id,column] of Object.entries({region:'province_or_territory',sector:'sector',year:'year',cause:'cause',status:'status'})){
    const values=[...new Set(rows.map(r=>r[column]))].sort((a,b)=>a.localeCompare(b,'en-CA'));
    if(id==='year') values.reverse();
    $(id).append(...values.map(v=>new Option(v,v)));
  }
  let badLink=false;
  for(const id of inputs){
    if(initial.has(id)){
      const val=initial.get(id);
      if([...$(id).options].some(o=>o.value===val)) $(id).value=val;
      else badLink=true;
      toggle(true);
    }
  }
  if(badLink) $('dates').textContent+=' · An unknown linked filter was ignored. Check the selections.';
  let watches=stored('watch-v1');
  let selection=[], shown=0;
  function next(){
    const batch=selection.slice(shown,shown+cfg.pageSize).map(record);
    results.append(...batch);
    shown+=batch.length;
    more.hidden=shown>=selection.length;
    more.textContent='Show '+Math.min(cfg.pageSize,selection.length-shown)+' more';
    return batch;
  }
  function render() {
    const q=query.value.trim();
    const constraints=Object.fromEntries(inputs.map(id=>[id,$(id).value]));
    const count=inputs.filter(id=>constraints[id]).length;
    $('toggle').textContent='Filters'+(count?' ('+count+')':'');
    selection=filter(rows,{...constraints,q,watch:$('only').checked?watches:null});
    $('total').textContent=selection.length.toLocaleString('en-CA')+(selection.length===1?' public report':' public reports');
    $('sortnote').textContent=(q?'Title matches first, then related reports.':'Sorted by disclosure date.')+
      ' A listing cannot confirm your personal exposure.';
    results.replaceChildren();
    shown=0;
    if(!selection.length){
      const empty=tag('div',undefined,'empty');
      empty.append(tag('h3','No matching public report'),tag('p','Coverage is incomplete. Try another name, clear filters or check the organization directly. A missing report cannot rule out a breach.'));
      const clear=tag('button','Clear search and filters');
      clear.onclick=reset;
      empty.append(clear,link('I received a notice →','./protect/#notice'));
      results.append(empty);
    }
    next();
  }
  function reset(){
    query.value='';
    for(const id of inputs) $(id).selectedIndex=0;
    $('only').checked=false;
    toggle(false);
    if(location.search) history.replaceState(null,'',location.pathname);
    render();
    query.focus();
  }
  function list() {
    $('watchcount').textContent=watches.length?'· '+watches.length:'';
    $('only').disabled=!watches.length;
    if(!watches.length) $('only').checked=false;
    $('saved').replaceChildren(...watches.map(term=>{
      const count=rows.filter(row=>matches(row,term)).length;
      const b=tag('button',term+' ('+count+') ×');
      b.setAttribute('aria-label','Remove '+term+' from watchlist');
      b.onclick=()=>{
        watches=watches.filter(t=>t!==term);
        save();
        $('term').focus();
      };
      return b;
    }));
  }
  function save(){
    $('watchmsg').textContent=store('watch-v1',watches.length?watches:null)
      ? (watches.length?'Updated on this browser. Select “Only show watchlist matches” to filter results.':'Watchlist cleared.')
      : 'Storage unavailable. Changes apply to this tab only.';
    list();
    render();
  }
  $('save').onsubmit=event=>{
    event.preventDefault();
    const term=$('term').value.trim();
    if(!fold(term)||term.includes('@')) {
      $('watchmsg').textContent='Enter only the organization name. Leave out personal details.'; return;
    }
    if(!watches.some(t=>fold(t)===fold(term))) watches.push(term);
    $('term').value='';
    save();
  };
  $('only').onchange=render;
  $('reset').onclick=reset;
  more.onclick=()=>next()[0]?.querySelector('summary').focus();
  query.addEventListener('input',render);
  for(const id of inputs) $(id).onchange=render;
  list();
  render();
}
if($('results')) search().catch(()=>{
  $('total').textContent='The index could not load';
  $('results').replaceChildren(tag('p','The case guides and checklist are still available. Reload to retry or use the original tracker.'),
    link('Open CybersecurityNews.ca','https://cybersecuritynews.ca/breaches'));
  document.querySelectorAll('.finder input,.finder button,.finder select').forEach(control=>control.disabled=true);
});
if($('groups')) school();
if($('remember')) protection();
