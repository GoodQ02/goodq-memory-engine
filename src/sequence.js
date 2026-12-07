// A bookmarked comparison stores the question. Each open reads the current library.
(() => {
  const panel = document.getElementById('sequence-panel');
  if (!panel) return;

  function element(tag, content) {
    const node = document.createElement(tag);
    if (content !== undefined) node.textContent = content;
    return node;
  }
  const fields = element('form');
  fields.style.display = 'block';
  function field(title, control) {
    const label = element('label', title + ' ');
    label.append(control);
    fields.append(label);
    return control;
  }
  const first = field('Object A', element('input'));
  const second = field('Object B', element('input'));
  for (const input of [first, second]) {
    input.required = true;
    input.maxLength = 128;
  }
  const scope = field('Compare within', element('select'));
  const submit = element('button', 'Compare first sightings');
  const status = element('p');
  status.setAttribute('role', 'status');
  const results = element('ol');
  const link = element('a', 'Bookmark this comparison');
  link.hidden = true;
  fields.append(submit);
  panel.append(element('p', 'Enter two exact object labels. An earlier appearance between samples may be missed.'),
               fields, status, results, link);

  const saved = new URLSearchParams(location.search);
  first.value = saved.get('sequence-a') || '';
  second.value = saved.get('sequence-b') || '';
  const savedScope = new URLSearchParams();
  for (const key of ['recording', 'start', 'end']) {
    if (saved.has('sequence-' + key)) savedScope.set(key, saved.get('sequence-' + key));
  }
  scope.add(new Option('All published recordings', ''));
  function retainScope(value) {
    if (value && !Array.from(scope.options).some(o => o.value === value)) {
      scope.add(new Option('Unavailable saved scope', value));
    }
    scope.value = value;
  }
  retainScope(savedScope.toString());

  let scopeRequest = 0;
  async function loadScopes() {
    const request = ++scopeRequest;
    const data = await get('/sequence-scopes');
    if (request !== scopeRequest) return;
    const previous = scope.value;
    scope.replaceChildren(new Option('All published recordings', ''));
    const groups = new Map();
    for (const recording of data.recordings) {
      const group = element('optgroup');
      group.label = recording.name;
      group.append(new Option(recording.name, new URLSearchParams({recording:recording.id}).toString()));
      scope.append(group);
      groups.set(recording.id, group);
    }
    for (const range of data.intervals) {
      groups.get(range.recording)?.append(new Option('Reviewed interval · ' + time(range.start) + ' – ' + time(range.end),
                                                      new URLSearchParams(range).toString()));
    }
    retainScope(previous);
  }

  function sourceButton(row, spoken, interval) {
    const label = (spoken ? 'Spoken mention' : 'Sighting') + ' · ' + row.text + ' · ' + time(row.start)
                  + (row.reviewed ? ' · owner-corrected' : '');
    const button = element('button', label);
    button.type = 'button';
    button.dataset.evidence = row.id;
    button.onclick = () => show(row, button, false, interval).catch(error => { status.textContent = error.message; });
    return button;
  }
  function render(data) {
    results.replaceChildren();
    for (const result of data.results) {
      const item = element('li');
      const order = {a_first:data.a + ' before ' + data.b, b_first:data.b + ' before ' + data.a,
                     tied:'Both first seen at the same sampled time', missing:'Order unknown'};
      item.append(element('strong', result.name + ' · ' + order[result.status]));
      for (const key of ['a', 'b']) {
        const line = element('div');
        if (result[key]) {
          line.append(sourceButton(result[key], false, data.interval));
        } else {
          line.append(element('span', 'No sampled sighting of ' + data[key] + '. '));
          if (result['spoken_' + key]) line.append(sourceButton(result['spoken_' + key], true, data.interval));
        }
        item.append(line);
      }
      results.append(item);
    }
    status.textContent = data.results.length ? 'Compared ' + data.results.length + ' published recording'
      + (data.results.length === 1 ? '.' : 's.') : 'No published recording in this scope.';
  }

  let generation = 0;
  function clear() {
    ++generation;
    results.replaceChildren();
    link.hidden = true;
    status.textContent = '';
  }
  async function compare() {
    clear();
    const request = generation;
    const params = new URLSearchParams(scope.value);
    params.set('a', first.value.trim());
    params.set('b', second.value.trim());
    status.textContent = 'Comparing sampled sightings…';
    try {
      const response = await fetch('/sequence?' + params);
      if (!response.ok) throw Error(response.status === 400 ? 'Enter two different object labels and select an available scope.'
                                                           : 'Comparison unavailable.');
      const data = await response.json();
      if (request !== generation) return;
      render(data);
      const url = new URL(location.pathname, location.origin);
      for (const [key, value] of params) url.searchParams.set('sequence-' + key, value);
      link.href = url.href;
      link.hidden = false;
      history.replaceState(null, '', url);
    } catch (error) {
      if (request === generation) status.textContent = error.message;
    }
  }
  fields.oninput = clear;
  fields.onsubmit = event => { event.preventDefault(); compare(); };
  panel.addEventListener('toggle', () => {
    if (panel.open) loadScopes().catch(() => { status.textContent = 'Recording scopes unavailable.'; });
  });
  function refreshReviewedQuery() {
    if (!link.hidden) compare();
    if (panel.open) loadScopes().catch(() => { status.textContent = 'Recording scopes unavailable.'; });
  }
  document.addEventListener('filming-review-changed', refreshReviewedQuery);
  document.addEventListener('history-review-changed', refreshReviewedQuery);
  if (saved.has('sequence-a') && saved.has('sequence-b')) {
    panel.open = true;
    compare();
  }
})();
