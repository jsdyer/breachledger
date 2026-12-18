export const fold = text => String(text).normalize('NFD').replace(/\p{M}/gu,'')
  .toLowerCase().replace(/[^\p{L}\p{N}]+/gu,' ').trim();

export function prepare(records, cases) {
  const byId = new Map(cases.flatMap(c => c.records.map(id => [id, c])));
  return records.map(r => {
    const guide = byId.get(r.id);
    const searchable = [r.organization_incident, r.sector, r.province_or_territory, r.cause,
      r.summary, guide?.title, ...(guide?.terms ?? [])].join(' ');
    return {...r, guide, terms:fold(searchable), year:r.disclosed.slice(0,4)};
  });
}
export function matches(row, term) {
  const normalized = fold(term);
  if(normalized==='ai') return !!row.guide?.ai || /(?:^| )ai(?: |$)|artificial intelligence/.test(row.terms);
  return !term.trim() || (!!normalized && normalized.split(' ').every(part => row.terms.includes(part)));
}
export function filter(rows, {q='', region='', year='', sector='', cause='', status='', ai='',watch=null}={}) {
  const selected = rows.filter(r => (!region || r.province_or_territory===region)
    && (!year || r.year===year) && (!sector || r.sector===sector)
    && (!cause || r.cause===cause) && (!status || r.status===status)
    && (!ai || (ai==='any' ? r.guide?.ai : r.guide?.ai===ai))
    && matches(r,q) && (!watch || watch.some(term => matches(r,term))));
  if(q.trim()) {
    const rank = r => fold(r.organization_incident).includes(fold(q)) ? 0 : r.guide ? 1 : 2;
    selected.sort((a,b) => rank(a)-rank(b));
  }
  return selected;
}
export function safeUrl(text) {
  try {
    const url = new URL(text);
    return url.protocol==='https:' && !url.username && !url.password ? url : null;
  } catch { return null; }
}
export function dateLabel(date) {
  return new Date(date.slice(0,10)+'T00:00:00Z').toLocaleDateString('en-CA',
    {month:'short',day:'numeric',year:'numeric',timeZone:'UTC'});
}
export function readList(raw) {
  try {
    const items=JSON.parse(raw);
    return Array.isArray(items) ? [...new Set(items.filter(v=>typeof v==='string' && v.trim()))] : [];
  } catch { return []; }
}
