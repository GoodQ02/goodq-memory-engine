// Compare published source moments. All owner text is rendered as text nodes.
(() => {
  const panel = byId('history-panel');
  if (!panel) return;
  const node = (tag, text = '') => {
    const el = document.createElement(tag);
    el.textContent = text;
    return el;
  };
  const controls = node('div'), eventView = node('section'), results = node('section');
  const status = node('p'), draft = node('details');
  status.setAttribute('role','status');
  panel.append(controls, status, results, eventView, draft);
  let generation = 0, eventKey = '', referenceKey = '', canEdit = false;
  let draftRows = [], draftTitle = '', openRow = null;
  const reasons = {
    reviewed:'Reviewed interval', missing_interval:'The event has no sourced calendar interval.',
    source_changed:'A reviewed event or date source has changed. Review the interval again.',
    conflicting_event_dates:'The event citations contain dates outside the reviewed interval.',
    missing_filming_date:'No reviewed filming month covers this moment.',
    conflicting_filming_dates:'Different reviewed filming months cover this moment.',
    filming_source_changed:'A source for the reviewed filming month has been corrected.',
    overlapping_dates:'The filming month overlaps the event interval.',
    object_label_changed:'An object label used for this link has been corrected.',
    conflicting_link:'The reverse object review rejects this link.',
    before:'Before the event', after:'After the event'
  };
  function button(text, action) {
    const b = node('button', text);
    b.type = 'button';
    b.onclick = async () => {
      b.disabled = true;
      try { await action(); } catch (e) { status.textContent = e.message; }
      finally { b.disabled = false; }
    };
    return b;
  }
  function labeled(parent, title, control) {
    const label = node('label', title);
    label.append(control);
    parent.append(label);
  }
  function select(parent, title, options, value) {
    const el = node('select');
    el.add(new Option('Choose…', ''));
    for (const [id, text] of options) el.add(new Option(text, id));
    el.value = value || '';
    labeled(parent, title, el);
    return el;
  }
  const describe = r => (names.get(r.recording) || r.recording) + ' · ' + time(r.start) + ' · ' +
                        (r.text || r.kind);
  function moment(parent, row, prefix) {
    parent.append(button(prefix + ' · ' + describe(row), () => show(row, null)));
    if (row.original !== row.text) parent.append(node('p', 'Original ' + row.kind + ' · ' + row.original));
  }
  async function post(path, body) {
    const r = await fetch(path, {method:'POST', headers:{'Content-Type':'application/json'},
      body:JSON.stringify(body)});
    if (!r.ok) throw Error('Review could not be saved. Refresh and check the selected sources.');
    return r.json();
  }
  function drawDraft() {
    draft.replaceChildren(node('summary', 'Create a sourced event'));
    draft.hidden = !canEdit;
    if (!canEdit) return;
    const input = node('input');
    input.value = draftTitle;
    input.maxLength = 240;
    input.oninput = () => { draftTitle = input.value; };
    labeled(draft, 'Event name', input);
    draft.append(node('p','Open an observation in the reader, then add it as an event source.'));
    const add = button('Add open observation', () => {
      if (!openRow || openRow.kind === 'event') throw Error('Open a source observation first.');
      if (draftRows.length && draftRows[0].recording !== openRow.recording)
        throw Error('Choose sources from one recording for this event.');
      if (!draftRows.some(r => r.id === openRow.id)) draftRows.push(openRow);
      drawDraft();
    });
    add.disabled = !openRow || openRow.kind === 'event';
    draft.append(add);
    for (const r of draftRows) {
      const line = node('div');
      moment(line, r, 'Source');
      line.append(button('Remove source', () => { draftRows = draftRows.filter(s => s.id !== r.id); drawDraft(); }));
      draft.append(line);
    }
    draft.append(button('Create event', async () => {
      if (!draftTitle.trim() || !draftRows.length) throw Error('Enter a name and add at least one source.');
      const event = await post('/history-event', {label:draftTitle.trim(), citations:draftRows.map(r => r.id)});
      eventKey = event.id;
      draftRows = []; draftTitle = ''; draft.open = false;
      await refresh();
    }));
  }
  function drawEvent(state) {
    const d = state.decision;
    eventView.append(node('h3', state.event.text));
    const intervalLabel = state.interval_status === 'reviewed' ? 'Reviewed event interval' : 'Disputed event interval';
    eventView.append(node('p', d.start_date ? intervalLabel + ' · ' + d.start_date + ' through ' +
      d.end_date + ' (inclusive)' : reasons.missing_interval));
    if (d.start_date && state.interval_status !== 'reviewed') eventView.append(node('p', reasons[state.interval_status]));
    if (d.recollection) eventView.append(node('p', 'Owner recollection · ' + d.recollection));
    if (d.place) eventView.append(node('p', state.place_source_changed ?
      'Previously reviewed place · ' + d.place + ' · Source changed since review' : 'Owner-reviewed place · ' + d.place));
    for (const r of state.sources) {
      const tags = [];
      if (r.id === d.start_source) tags.push('interval start');
      if (r.id === d.end_source) tags.push('interval end');
      if (r.id === d.place_source) tags.push('place source');
      if (r.person) tags.push('reviewed ' + r.kind + ' · ' + r.person.name + ' (#' + r.person.id + ')');
      moment(eventView, r, r.kind + (tags.length ? ' · ' + tags.join(' · ') : ''));
    }
    if (!canEdit) return;
    const editor = node('details');
    editor.append(node('summary', 'Review event dates, place and recollection'));
    const choices = state.sources.flatMap(row => row.dates.map(date => ({row,date})));
    const values = choices.map(({row,date}, i) => [String(i), date + ' · ' + row.kind + ' · ' + describe(row)]);
    function dateSelect(title, source, date) {
      const i = choices.findIndex(c => c.row.id === source && c.date === date);
      return select(editor, title, values, i >= 0 ? String(i) : '');
    }
    const revised = state.interval_status === 'source_changed';
    const start = dateSelect('Event begins', revised ? null : d.start_source, d.start_date);
    const end = dateSelect('Event ends', revised ? null : d.end_source, d.end_date);
    if (!choices.length) editor.append(node('p','Dating this event requires a cited spoken, on-screen or document date with a day, month and year.'));
    const place = node('input'), recollection = node('textarea');
    place.value = d.place || ''; place.maxLength = 240;
    labeled(editor, 'Place as identified by the owner', place);
    const source = select(editor, 'Place source', state.sources.map(r => [r.id, describe(r)]),
      state.place_source_changed ? '' : d.place_source);
    recollection.value = d.recollection || ''; recollection.maxLength = 4000;
    labeled(editor, 'Owner recollection', recollection);
    editor.append(button('Save event review', async () => {
      const a = choices[start.value], b = choices[end.value];
      if (revised && !a && !b) throw Error('Review the changed interval sources, or clear the event review.');
      if (Boolean(a) !== Boolean(b) || (a && a.date > b.date)) throw Error('Choose an ordered start and end date.');
      if (Boolean(place.value.trim()) !== Boolean(source.value)) throw Error('A reviewed place needs a name and a source.');
      await post('/history-review', {event:state.event.id, revision:state.revision, basis:state.basis, start_source:a?.row.id,
        start_date:a?.date, end_source:b?.row.id, end_date:b?.date, place:place.value,
        place_source:source.value || null, recollection:recollection.value});
      await refresh();
    }));
    if (Object.keys(d).length) editor.append(button('Clear event review', async () => {
      await post('/history-review', {event:state.event.id, revision:state.revision, basis:state.basis, clear:true});
      await refresh();
    }));
    eventView.append(editor);
  }
  function drawResults(data) {
    results.append(node('h3',data.status === 'before_and_after' ? 'Reviewed sightings before and after the event' :
      'Insufficient evidence for sightings on both sides'));
    for (const r of data.moments) {
      const section = node('section');
      section.append(node('h4', reasons[r.position]));
      moment(section, r.moment, r.link === 'reference' ? 'Reference object' :
        r.link === 'confirmed' ? 'Owner-confirmed object' : 'Disputed object');
      for (const d of r.filming_dates) {
        const info = node('details');
        info.append(node('summary', 'Reviewed filming month · ' + d.month + ' · ' + (d.interval ?
          time(d.interval.start) + ' – ' + time(d.interval.end) : 'whole recording')));
        for (const source of d.sources) moment(info, source, source.kind + ' · ' + source.date);
        section.append(info);
      }
      results.append(section);
    }
  }
  async function refresh() {
    const n = ++generation;
    if (!panel.open) return;
    results.replaceChildren(); eventView.replaceChildren();
    status.textContent = 'Loading reviewed history…';
    try {
      const items = await get('/history-options');
      if (n !== generation) return;
      canEdit = items.can_review;
      controls.replaceChildren();
      const ref = select(controls, 'Reviewed object reference', items.references.map(r => [r.id, describe(r)]), referenceKey);
      const ev = select(controls, 'Owner-reviewed event', items.events.map(r => [r.id, describe(r)]), eventKey);
      referenceKey = ref.value; eventKey = ev.value;
      ref.onchange = () => { referenceKey = ref.value; refresh(); };
      ev.onchange = () => { eventKey = ev.value; refresh(); };
      controls.append(button('Refresh history', refresh));
      drawDraft();
      if (eventKey) {
        const q = new URLSearchParams({reference:referenceKey,event:eventKey});
        const data = referenceKey ? await get('/history-compare?' + q) :
          await get('/history-event?id=' + encodeURIComponent(eventKey));
        if (n !== generation) return;
        drawEvent(referenceKey ? data.event : data);
        if (referenceKey) drawResults(data);
      }
      status.textContent = !items.references.length ? 'Review an object sighting from another recording to choose a reference.' :
        !items.events.length ? 'A sourced event is needed to compare recordings.' : '';
    } catch (e) { if (n === generation) status.textContent = e.message; }
  }
  document.addEventListener('evidence-selected', e => {
    openRow = e.detail;
    if (panel.open && canEdit) drawDraft();
  });
  panel.addEventListener('toggle', refresh);
  for (const name of ['history-review-changed', 'filming-review-changed'])
    document.addEventListener(name, refresh);
})();
