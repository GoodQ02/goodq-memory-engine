/* Query passages and inspect the evidence behind each claim. */
(() => {
  const form = byId('ask-form');
  const area = byId('answer');
  const status = byId('answer-status');
  const editor = byId('text-review');
  let revision = 0;
  let lastQuestion = '';
  const descriptions = {
    supported: 'Supported by the cited observations.',
    related_passages: 'Related passages found. The full claim is unconfirmed.',
    insufficient_evidence: 'Insufficient evidence for this question.'
  };
  function explain(row) {
    if (row.reviewed) return 'Owner-reviewed ' + row.kind;
    const kinds = {caption:'Model-generated description', ocr:'Detected screen text', speech:'Transcript',
      object:'Sampled object detection', track:'Sampled object track', event:'Event'};
    return kinds[row.kind] || row.kind;
  }
  function citation(row) {
    const button = document.createElement('button');
    button.type = 'button';
    button.textContent = [names.get(row.recording) || 'Recording', time(row.start), explain(row), row.text].join(' · ');
    button.onclick = async () => {
      try {
        const latest = await get('/observation?id=' + encodeURIComponent(row.id));
        await show(latest, button);
      } catch (e) { status.textContent = e.message; }
    };
    return button;
  }
  async function ask() {
    const q = byId('question').value.trim();
    const n = ++revision;
    area.replaceChildren();
    if (!q) {status.textContent = ''; return;}
    status.textContent = 'Finding supporting moments…';
    try {
      const answer = await get('/ask?q=' + encodeURIComponent(q));
      if (revision !== n) return;
      lastQuestion = q;
      status.textContent = descriptions[answer.status] || 'Retrieved passages';
      const sources = new Map(answer.citations.map(row => [row.id,row]));
      for (const pair of answer.comparison?.results || []) {
        for (const row of [pair.a,pair.b,pair.spoken_a,pair.spoken_b]) if (row) sources.set(row.id,row);
      }
      const displayed = new Set();
      for (const claim of answer.claims || []) {
        const group = document.createElement('section');
        const basis = document.createElement('p');
        const prefix = claim.recording ? (names.get(claim.recording) || 'Recording') + ' · ' : '';
        const order = {a_first:'First label precedes the second', b_first:'Second label precedes the first',
          tied:'First observed together', missing:'A sighting is missing'};
        const month = claim.parts && claim.precision === 'month'
          ? claim.parts.year + '-' + String(claim.parts.month).padStart(2,'0') + ' · ' : '';
        basis.textContent = prefix + month + (order[claim.observed_order] ? order[claim.observed_order] + '. ' : '') + claim.basis;
        group.append(basis);
        for (const id of new Set([...(claim.citation_ids || []), ...(claim.related_citation_ids || [])])) {
          const row = sources.get(id);
          if (row) {group.append(citation(row)); displayed.add(id);}
        }
        area.append(group);
      }
      for (const row of answer.citations) if (!displayed.has(row.id)) area.append(citation(row));
      if (answer.related_mentions?.length) {
        const heading = document.createElement('p');
        heading.textContent = 'Spoken mentions';
        area.append(heading, ...answer.related_mentions.map(citation));
      }
    } catch (e) {if (revision === n) status.textContent = e.message;}
  }
  form.onsubmit = e => { e.preventDefault(); ask(); };
  byId('question').oninput = () => {revision++; lastQuestion=''; area.replaceChildren(); status.textContent='';};
  document.addEventListener('evidence-selected', e => {
    const row = e.detail;
    editor.hidden = !canReview || !row || !['speech','ocr','caption','object','event','page'].includes(row.kind);
    byId('correction-status').textContent = '';
    if (editor.hidden) return;
    byId('original-text').textContent = 'Original ' + row.kind + ' · ' + row.original;
    byId('corrected-text').value = row.text;
  });
  byId('correct-text').onclick = async () => {
    const row = selected;
    if (!row) return;
    const field = byId('corrected-text'), button = byId('correct-text'), message = byId('correction-status');
    const text = field.value;
    button.disabled = true;
    try {
      const response = await fetch('/correct-text',{method:'POST',headers:{'Content-Type':'application/json'},
        body: JSON.stringify({id:row.id,text,expected_text:row.text})});
      if (!response.ok) throw Error('Could not save. Reopen this moment to check the current text.');
      document.dispatchEvent(new Event('history-review-changed'));
      if (selected?.id !== row.id) return;
      await browse();
      const latest = await get('/observation?id='+encodeURIComponent(row.id));
      if (latest && selected?.id === row.id) {await show(latest,null); message.textContent = 'Correction saved.';}
    } catch(e) {if (selected?.id === row.id) message.textContent = e.message;}
    finally {button.disabled=false;}
  };
  document.addEventListener('history-review-changed', () => {
    if (lastQuestion && byId('ask-panel').open) ask();
  });
})();
