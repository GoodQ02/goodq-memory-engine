// Filming-date review is scoped to one recording. Each selection keeps its own source moment.
(() => {
  const panel = byId('date-panel'), saved = byId('saved-dates'), sources = byId('date-sources');
  const status = byId('date-status');
  let generation = 0;
  function element(tag, text) {
    const node = document.createElement(tag);
    node.textContent = text;
    return node;
  }
  function button(text, action) {
    const node = element('button', text);
    node.onclick = async () => {
      try { await action(); } catch (e) { status.textContent = e.message; }
    };
    return node;
  }
  function monthName(year, month) {
    const name = new Intl.DateTimeFormat('en', {month:'long', timeZone:'UTC'})
      .format(new Date(Date.UTC(2000, month - 1, 1)));
    return name + ' ' + year;
  }
  function inspect(row) {
    return show(row, null);
  }
  function chooser(label, rows) {
    const group = document.createElement('div'), select = document.createElement('select');
    const caption = element('label', label);
    select.id = label === 'Spoken date' ? 'spoken-date' : 'overlay-date';
    caption.htmlFor = select.id;
    const options = rows.flatMap(row => row.dates.map(date => ({row, date})));
    options.forEach(({row,date}, i) => select.add(new Option(date+' · '+time(row.start)+' · '+row.text, i)));
    const current = () => options[select.selectedIndex];
    group.append(caption, select, button('Open '+label.toLowerCase(), () => inspect(current().row)));
    sources.append(group);
    return {select,current};
  }
  async function write(path, recording, spoken, overlay, bounds={}) {
    const r = await fetch(path, {method:'POST', headers:{'Content-Type':'application/json'},
      body:JSON.stringify({recording, spoken_id:spoken.row.id, spoken_date:spoken.date,
        overlay_id:overlay.row.id, overlay_date:overlay.date,expected_texts:[spoken.row.text,overlay.row.text],...bounds})});
    if (!r.ok) throw Error('The filming date decision could not be saved.');
    document.dispatchEvent(new Event('filming-review-changed'));
    if (record.value === recording) await refresh();
  }
  async function refresh() {
    const n = ++generation, recording = record.value;
    saved.replaceChildren(); sources.replaceChildren(); status.textContent = '';
    if (!panel.open || !recording) return;
    status.textContent = 'Loading date evidence…';
    const data = await get('/filming-dates?id='+encodeURIComponent(recording));
    if (n !== generation) return;
    for (const d of data.decisions) {
      const item = document.createElement('section');
      item.append(element('h3', monthName(d.parts.year,d.parts.month)), element('p','Reviewed filming month · Day unresolved'));
      if(d.source_changed)item.append(element('p','Date evidence changed after this review. Select the current sources to review again.'));
      if(d.interval)item.append(element('p',time(d.interval.start)+' – '+time(d.interval.end)));
      for (const [label,row] of [['Spoken',d.spoken],['On screen',d.on_screen]]) {
        item.append(button(label+' · '+row.date+' · '+time(row.start), () => inspect(row)));
      }
      if (data.can_review) item.append(button('Clear decision', () => write('/clear-month',recording,
        {row:d.spoken,date:d.spoken.date}, {row:d.on_screen,date:d.on_screen.date})));
      saved.append(item);
    }
    const speech = data.candidates.filter(r => r.kind === 'speech');
    const ocr = data.candidates.filter(r => r.kind === 'ocr');
    const a = speech.length ? chooser('Spoken date',speech) : null;
    const b = ocr.length ? chooser('On-screen date',ocr) : null;
    if (!a || !b) {
      status.textContent = 'A spoken date and an on-screen date are needed to file a shared month.';
      return;
    }
    const limit=document.createElement('input');limit.type='checkbox';
    const toggle=element('label','Limit to a recording interval');toggle.prepend(limit);
    const fields=document.createElement('div');fields.hidden=true;
    function seconds(label){
      const input=document.createElement('input');input.type='number';input.min='0';input.step='any';
      const caption=element('label',label);caption.append(input);fields.append(caption);return input;
    }
    const start=seconds('Start (seconds)'),end=seconds('End (seconds)');
    limit.onchange=()=>{fields.hidden=!limit.checked;update()};
    start.oninput=end.oninput=()=>update();
    if(data.can_review)sources.append(toggle,fields);
    const save = button('Save month and year', async () => {
      save.disabled = true;
      try { await write('/review-month',recording,a.current(),b.current(),
        limit.checked?{start:start.valueAsNumber,end:end.valueAsNumber}:{}); }
      finally { update(); }
    });
    if (data.can_review) sources.append(save);
    function update() {
      if(n !== generation) return;
      const left=a.current().date, right=b.current().date;
      const shared=left.slice(0,7)===right.slice(0,7);
      const exists=data.decisions.some(d=>!d.source_changed && d.spoken.id===a.current().row.id && d.spoken.date===left &&
        d.on_screen.id===b.current().row.id && d.on_screen.date===right);
      const validBounds = [a.current(),b.current()].every(s=>s.row.start>=start.valueAsNumber &&
        s.row.start<end.valueAsNumber && s.row.end<=end.valueAsNumber);
      save.disabled=!shared || (limit.checked ? !validBounds || start.valueAsNumber<0 : exists);
      status.textContent=!shared ? 'The selected dates have different months or years.' :
        (left!==right ? 'The days disagree. ' : '')+'Shared month: '+monthName(Number(left.slice(0,4)),Number(left.slice(5,7)))+'.';
    }
    a.select.onchange=b.select.onchange=update;
    update();
  }
  const reload = () => refresh().catch(e => { status.textContent=e.message; });
  panel.addEventListener('toggle',reload);
  record.addEventListener('change',reload);
  record.addEventListener('recording-selected',reload);
})();
