// Shared with the portable copy. It never fetches resources or reads URL parameters.
(() => {
  'use strict';
  const byId = id => document.getElementById(id);
  const find = (selector, root=document) => Array.from(root.querySelectorAll(selector));
  const sections = find('.stepgroup');
  const boxes = find('.stepgroup li input');
  const choices = find('#topics input');
  const tabs = find('.scenarios a');
  const remember = byId('remember');
  const key = 'coolcode:breachledger:checklist-v1';
  const feedback = byId('feedback');
  const warning = 'Storage unavailable. Changes may not be saved or cleared. You can still print this page.';
  const ticks = new Set();
  if (remember) {
    try {
      const list = JSON.parse(localStorage.getItem(key));
      if (Array.isArray(list)) {
        for (const value of list) ticks.add(value);
        remember.checked = boxes.some(box => ticks.has(box.value));
      }
    } catch {
      feedback.textContent = warning;
    }
    remember.onchange = save;
  }
  for (const box of boxes) {
    box.checked = ticks.has(box.value);
    box.onchange = () => {
      update();
      if (remember?.checked) save();
    };
  }
  for (const choice of choices) {
    choice.checked = false;
    choice.onchange = update;
  }
  function save() {
    try {
      if (remember.checked) {
        const checked = boxes.filter(box => box.checked).map(box => box.value);
        localStorage.setItem(key, JSON.stringify(checked));
        feedback.textContent = 'Ticks saved in this browser. Uncheck “Remember” to remove the saved copy.';
      } else {
        localStorage.removeItem(key);
        feedback.textContent = 'Ticks stay on this page. The saved copy has been removed.';
      }
    } catch {
      feedback.textContent = warning;
      byId('all').querySelector('.preferences').open = true;
    }
  }

  let view = 'all';
  function update() {
    const selected = new Set(choices.filter(input => input.checked).map(input => input.value));
    for (const row of find('li[data-topic]')) {
      row.hidden = view === 'notice' && selected.size > 0 && !selected.has(row.dataset.topic);
    }
    let count = 0, done = 0;
    for (const group of sections) {
      group.hidden = view !== 'all' && group.dataset.scenario !== view;
      if (group.hidden) continue;
      const visible = find('li:not([hidden]) input',group);
      const completed = visible.filter(input => input.checked).length;
      group.querySelector('.counter').textContent = completed+' of '+visible.length+' checked';
      count += visible.length;
      done += completed;
    }
    byId('progress').max = count;
    byId('progress').value = done;
    byId('count').textContent = done+' of '+count+' checked';
    byId('print').textContent = view === 'all' ? 'Print all steps' : 'Print these steps';
  }

  function show() {
    const id = location.hash.slice(1);
    const section = sections.find(group => group.id === id);
    view = section?.dataset.scenario || (id === 'prepare' ? 'prepare' : 'all');
    document.body.dataset.plan = view;
    for (const tab of tabs) {
      if (tab.hash === '#'+view) tab.setAttribute('aria-current','true');
      else tab.removeAttribute('aria-current');
    }
    byId('topics').hidden = view !== 'notice';
    document.querySelector('.specific').hidden = view !== 'all';
    document.querySelector('.jump-links').hidden = view !== 'prepare' && view !== 'all';
    byId('fraud-next').hidden = view === 'fraud';
    document.querySelector('[data-help="response"]').hidden = view === 'prepare';
    document.querySelector('[data-help="planning"]').hidden = ['fraud','notice'].includes(view);
    update();
    // Keep the selector within reach on deep links. Preserve specific section jumps.
    if (section && section.id !== view) section.scrollIntoView();
    else if (id === view) byId('all').scrollIntoView();
  }
  byId('print').onclick = () => window.print();
  byId('clear').onclick = () => {
    if (boxes.some(b => b.checked) && !confirm('Clear ticks across all sections, including hidden steps?')) return;
    for (const box of boxes) box.checked = false;
    if (remember) {
      remember.checked = false;
      save();
    }
    update();
  };
  for (const el of find('.preferences,.progress-row,#print')) el.hidden = false;
  document.querySelector('.no-js').hidden = true;
  window.addEventListener('hashchange', show);
  show();
})();
