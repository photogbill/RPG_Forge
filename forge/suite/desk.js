// The Desk (BUILD 112 Part 2): what another assistant at the game's desk handed in, as boards — never an inbox.
// Loaded after the shell's own script; uses its helpers (api, post, toast, esc, gid, $, modal, closeModal). No game or
// assistant is named here: the seat's name comes from the game's desk/seats.json.
(function () {
'use strict';
const css = `
#v-desk{max-width:1600px}
.dk-door{font-size:12.5px;font-weight:650;border-radius:999px;padding:3px 12px}.dk-door.open{background:#123a22;color:#7cf0a4;border:1px solid #3fbf6f}.dk-door.shut{background:#1c1c22;color:#a0a0b0;border:1px solid var(--line)}
.dk-head{font-size:13px;color:#cfccc5;background:#16161c;border-left:3px solid #7ab8ff;padding:7px 11px;border-radius:0 8px 8px 0;margin:0 0 12px}
.dk-top{display:flex;flex-wrap:wrap;gap:8px;align-items:center;margin:0 0 12px}
.dk-cols{display:grid;grid-template-columns:repeat(auto-fit,minmax(300px,1fr));gap:12px;align-items:start}
.dk-col{background:#121217;border:1px solid var(--line);border-radius:10px;padding:8px}
.dk-col h3{font-size:13px;margin:2px 4px 8px;color:var(--dim);display:flex;justify-content:space-between}
.dk-card{background:var(--panel);border:1px solid var(--line);border-left:4px solid var(--kc,#555);border-radius:9px;padding:9px 11px;margin:0 0 8px}
.dk-title{font-weight:640;font-size:14px}
.dk-meta{font-size:11.5px;color:var(--faint);margin:2px 0 4px}
.dk-text{font-size:13px;white-space:pre-wrap;max-height:9em;overflow:auto;color:var(--ink);background:#101014;border-radius:6px;padding:6px 8px;margin:5px 0}
.dk-chip{font-size:11.5px;border-radius:999px;padding:1px 8px;border:1px solid var(--kc,#555);color:var(--kc,#ccc);margin-right:4px}
.dk-btns{display:flex;flex-wrap:wrap;gap:6px;margin-top:6px}
.dk-btn{font:inherit;font-size:12px;border:1px solid var(--line);border-radius:7px;padding:3px 9px;background:var(--panel2);color:var(--ink);cursor:pointer}
.dk-btn:hover{border-color:var(--accent)}
.dk-btn.yes{border-color:#3fbf6f;color:#8fe0a5}.dk-btn.no{border-color:#bf4f4f;color:#ff9c9c}.dk-btn.meh{border-color:#8a8aa0;color:#c8c8d8}
.dk-form{display:grid;grid-template-columns:repeat(auto-fit,minmax(220px,1fr));gap:8px;margin:6px 0 16px}
.dk-form input,.dk-form textarea,.dk-form select,.dk-ta{font:inherit;font-size:13px;color:var(--ink);background:#121217;border:1px solid var(--line);border-radius:7px;padding:5px 8px}
.dk-form textarea{grid-column:1/-1;min-height:64px}
.dk-ta{width:100%;min-height:340px;font-family:ui-monospace,Consolas,monospace;font-size:12.5px}
.dk-thumbs{display:flex;flex-wrap:wrap;gap:6px;margin:6px 0}
.dk-thumbs img{height:96px;border-radius:6px;border:1px solid var(--line);cursor:zoom-in}
.dk-inbox{display:flex;flex-wrap:wrap;gap:10px;margin:0 0 14px}
.dk-ib{background:var(--panel);border:1px dashed #f0b040;border-radius:9px;padding:7px;width:190px;font-size:12px}
.dk-ib img{width:100%;border-radius:6px}
.dk-score{display:flex;flex-wrap:wrap;gap:8px;margin:0 0 12px}
.dk-sc{background:var(--panel);border:1px solid var(--line);border-radius:8px;padding:5px 10px;font-size:12.5px}
.dk-sc.retire{border-color:#bf4f4f}
.dk-log{font-size:12px;border-collapse:collapse;width:100%}.dk-log td{border-bottom:1px solid var(--line);padding:3px 6px;vertical-align:top}
.dk-log tr.refused td{color:#ff9c9c}
.dk-side{display:grid;grid-template-columns:1fr 1fr;gap:8px}.dk-side pre{font-size:11.5px;max-height:60vh;overflow:auto;background:#101014;padding:8px;border-radius:6px;white-space:pre-wrap}
`;
const st = document.createElement('style'); st.textContent = css; document.head.appendChild(st);
const KC = {gap: '#f0b040', contradiction: '#ff7a7a', fault: '#ff5ab0', idea: '#7ab8ff',
            new: '#7ab8ff', being_read: '#f0b040', adopted: '#3fbf6f', adopted_in_part: '#9fd86b', declined: '#bf4f4f', already_known: '#8a8aa0',
            confirmed: '#3fbf6f', not_a_problem: '#bf4f4f', open: '#7ab8ff', handed_in: '#f0b040', accepted: '#3fbf6f', withdrawn: '#8a8aa0', closed: '#8a8aa0'};
const W = s => String(s || '').replace(/_/g, ' ');
const D = {seat: '', data: null, tab: 'proposals'};

async function load(tab, rest) {
  const v = $('#v-desk'); D.tab = tab || D.tab || 'proposals';
  let d; try { d = await api('/api/suite/desk?id=' + encodeURIComponent(gid()) + (D.seat ? '&seat=' + encodeURIComponent(D.seat) : '')); }
  catch (e) { v.innerHTML = `<div class="err">${esc(e)}</div>`; return; }
  if (!d.seats || !d.seats.length) { v.innerHTML = `<div class="dk-head">${esc(d.message || 'No desk for this game yet.')}</div>`; return; }
  D.data = d; D.seat = d.seat;
  const name = (d.seats.find(s => s.id === d.seat) || {}).name || d.seat;
  let h = `<div class="dk-head"><b>${esc(name)}</b> sits at this desk: it reads only what you allow and hands work in. It changes nothing; each hand-in waits here for a decision, with a reason it can read.
    ${d.status.findings_waiting} finding(s) and ${d.status.proposals_waiting} proposal(s) wait · ${d.status.open_picture_requests.length} picture request(s) open · ${d.pictures.inbox.length} picture(s) in the inbox.</div>`;
  const dr = d.door || {};
  h += `<div class="dk-top"><span class="dk-door ${dr.open ? 'open' : 'shut'}">${dr.open ? '● The door to the app is OPEN' + (dr.since ? ' since ' + esc(dr.since.slice(11, 16)) : '') + (dr.self_test && dr.self_test.passed ? ' · passed its outside test' : (dr.self_test === 'running' ? ' · testing itself…' : ' · its outside test failed')) : '○ The door to the app is shut'}</span>
    <span class="dk-meta">${dr.open ? 'desk_close.bat (or closing its window) shuts it.' : 'desk_open.bat opens it with a new address; by hand works whatever the door.'}</span></div>`;
  if (d.seats.length > 1) h += `<div class="dk-top">` + d.seats.map(s => `<span class="mc-chip ${s.id === d.seat ? 'on' : ''}" data-seat="${esc(s.id)}">${esc(s.name)}</span>`).join('') + `</div>`;
  const paint = {proposals: paintProposals, findings: paintFindings, pictures: paintPictures, asks: paintAsks, mayread: paintMayRead, reads: paintReads}[D.tab] || paintProposals;
  v.innerHTML = h + `<div id="dk-body"></div>`;
  v.querySelectorAll('[data-seat]').forEach(e => e.onclick = () => { D.seat = e.dataset.seat; load(D.tab); });
  paint($('#dk-body'), d);
}

function reasonThen(title, def, fn) {
  modal(`<h3>${esc(title)}</h3><p>The seat reads this reason to learn what we take.</p><textarea id="dk-why" style="width:100%;min-height:90px">${esc(def)}</textarea>
    <div class="row"><button class="ghost" onclick="closeModal()">Cancel</button><button class="go" id="dk-ok">Decide</button></div>`);
  $('#dk-ok').onclick = async () => { const why = $('#dk-why').value.trim(); if (!why) return toast('a reason, please', false); closeModal(); await fn(why); };
}
async function decide(kind, id, verdict, why) {
  const r = await post('desk_decide', {game: gid(), seat: D.seat, kind, id, verdict, reason: why}); toast(r.message, r.ok); load(D.tab);
}
function copyText(t) { (navigator.clipboard ? navigator.clipboard.writeText(t) : Promise.reject()).then(() => toast('Copied — paste it into the app.', true), () => {
  modal(`<h3>Copy this</h3><textarea class="dk-ta">${esc(t)}</textarea><div class="row"><button class="go" onclick="closeModal()">Done</button></div>`); }); }

function card(m, inner, btns) {
  return `<div class="dk-card" style="--kc:${KC[m.kind] || KC[m.state] || '#555'}" data-id="${esc(m.id)}"><div class="dk-title">${esc(m.id)} · ${esc(m.title)}</div>${inner}<div class="dk-btns">${btns}</div></div>`;
}

// ---------------------------------------------------------------- code proposals
function paintProposals(b, d) {
  const cols = [['New', ['new']], ['Being read', ['being_read']], ['Decided', ['adopted', 'adopted_in_part', 'declined', 'already_known']]];
  b.innerHTML = `<div class="dk-cols">` + cols.map(([t, ss]) => {
    const rows = d.proposals.filter(p => ss.includes(p.state));
    return `<div class="dk-col"><h3><span>${t}</span><span>${rows.length}</span></h3>` + (rows.map(p => card(p,
      `<div class="dk-meta"><span class="dk-chip">${esc(W(p.state))}</span>${esc(p.at)} · ${p.files.length} file(s)${p.ask ? ' · for ' + esc(p.ask) : ''}</div><div class="dk-text">${esc(p.why)}</div>
       <div class="dk-meta">${p.files.map(esc).join('<br>')}</div>`,
      `<button class="dk-btn" data-open="${esc(p.id)}">Open beside the files</button>` + (ss[0] === 'adopted' ? '' :
      (p.state === 'new' ? `<button class="dk-btn meh" data-read="${esc(p.id)}">I'm reading it</button>` : '') +
      `<button class="dk-btn yes" data-v="adopted">Adopt</button><button class="dk-btn yes" data-v="adopted_in_part">Adopt in part</button><button class="dk-btn no" data-v="declined">Decline</button><button class="dk-btn meh" data-v="already_known">Already known</button>`))).join('') || '<div class="dk-meta">Nothing here.</div>') + `</div>`;
  }).join('') + `</div><p class="dk-meta">Adopting changes no file: the lane that owns the file writes the change itself, with its tests.</p>`;
  b.querySelectorAll('[data-open]').forEach(e => e.onclick = () => openProposal(e.dataset.open));
  b.querySelectorAll('[data-read]').forEach(e => e.onclick = async () => { const r = await post('desk_reading', {game: gid(), seat: D.seat, id: e.dataset.read}); toast(r.message, r.ok); load('proposals'); });
  b.querySelectorAll('[data-v]').forEach(e => e.onclick = () => { const id = e.closest('.dk-card').dataset.id;
    reasonThen(`${id}: ${W(e.dataset.v)}`, '', why => decide('proposal', id, e.dataset.v, why)); });
}
async function openProposal(id) {
  const p = await api(`/api/suite/desk/proposal?id=${encodeURIComponent(gid())}&seat=${encodeURIComponent(D.seat)}&p=${encodeURIComponent(id)}`);
  if (p.error) return toast(p.error, false);
  modal(`<h3>${esc(p.id)} · ${esc(p.title)}</h3><div class="dk-text">${esc(p.why)}</div>` + (p.files || []).map(f =>
    `<h4 style="margin:10px 0 4px">${esc(f)}</h4><div class="dk-side"><div><div class="dk-meta">Proposed</div><pre>${esc(p.contents[f])}</pre></div>
     <div><div class="dk-meta">As it is now${p.current[f] ? '' : ' (no such file yet)'}</div><pre>${esc(p.current[f] || '')}</pre></div></div>`).join('') +
    `<div class="row"><button class="go" onclick="closeModal()">Close</button></div>`);
}

// ---------------------------------------------------------------- findings
function paintFindings(b, d) {
  let h = `<div class="dk-score">` + (d.scoreboard.map(s => `<span class="dk-sc ${s.retire ? 'retire' : ''}" title="${s.retire ? 'under one in five confirmed: retire this kind of ask' : ''}">${esc(W(s.kind))}: ${s.confirmed} of ${s.decided} confirmed${s.rate != null ? ' (' + Math.round(s.rate * 100) + '%)' : ''} · ${s.findings - s.decided} waiting${s.retire ? ' · retire it' : ''}</span>`).join('') || '<span class="dk-meta">No findings yet.</span>') + `</div>`;
  const groups = {};
  for (const f of d.findings) (groups[f.ask || ''] = groups[f.ask || ''] || []).push(f);
  for (const [ask, rows] of Object.entries(groups)) {
    h += `<h3 style="font-size:14px;margin:12px 0 6px">${ask ? esc(ask) + ' · ' + esc(rows[0].ask_title) : 'Not asked for'}</h3><div class="dk-cols">`;
    for (const f of rows.sort((a, z) => (a.state === 'new' ? 0 : 1) - (z.state === 'new' ? 0 : 1)))
      h += card(f, `<div class="dk-meta"><span class="dk-chip">${esc(f.kind)}</span><span class="dk-chip" style="--kc:${KC[f.state]}">${esc(W(f.state))}</span>sure: ${esc(f.sure)}${f.file ? ' · ' + esc(f.file) + (f.line ? ':' + f.line : '') : ''}</div><div class="dk-text">${esc(f.text)}</div>`,
        f.state === 'new' ? `<button class="dk-btn yes" data-v="confirmed">Confirmed</button><button class="dk-btn no" data-v="not_a_problem">Not a problem</button><button class="dk-btn meh" data-v="already_known">Already known</button>` : `<span class="dk-meta">${esc(((f.history || []).slice(-1)[0] || {}).reason || '')}</span>`);
    h += `</div>`;
  }
  b.innerHTML = h;
  const def = {confirmed: 'Confirmed on reading it.', not_a_problem: 'Not a problem on reading it.', already_known: 'We already knew this.'};
  b.querySelectorAll('[data-v]').forEach(e => e.onclick = () => decide('finding', e.closest('.dk-card').dataset.id, e.dataset.v, def[e.dataset.v]));
}

// ---------------------------------------------------------------- picture requests
function picUrl(p, f, inbox) { return `/suite/deskpic?id=${encodeURIComponent(gid())}&seat=${encodeURIComponent(D.seat)}&p=${encodeURIComponent(p || '')}&f=${encodeURIComponent(f)}${inbox ? '&inbox=1' : ''}`; }
function paintPictures(b, d) {
  const P = d.pictures, open = P.requests.filter(r => ['open', 'handed_in'].includes(r.state));
  let h = `<h3 style="font-size:14px;margin:0 0 6px">Inbox — downloads waiting to be paired (${P.inbox.length})</h3>
    <div class="dk-meta">Save the pictures you download from the app into: <b>${esc(P.inbox_dir)}</b></div>
    <div class="dk-btns" style="margin-bottom:8px"><button class="dk-btn" id="dk-open-inbox">Open the inbox folder</button>${P.inbox.some(x => x.guess) ? '<button class="dk-btn yes" id="dk-pair-all">Pair all by their guesses</button>' : ''}</div><div class="dk-inbox">`;
  for (const x of P.inbox) h += `<div class="dk-ib"><img src="${picUrl('', x.file, true)}"><div>${esc(x.file)}</div>
      <select data-f="${esc(x.file)}"><option value="">— which request? —</option>${open.map(r => `<option value="${esc(r.id)}" ${r.id === x.guess ? 'selected' : ''}>${esc(r.id)} · ${esc(r.title.slice(0, 40))}</option>`).join('')}</select>
      <div class="dk-meta">${esc(x.why)}</div><button class="dk-btn yes" data-pair="${esc(x.file)}">Yes, that one</button></div>`;
  h += `</div><h3 style="font-size:14px;margin:8px 0 6px">Requests</h3><div class="dk-cols">`;
  for (const r of P.requests) h += card(r, `<div class="dk-meta"><span class="dk-chip">${esc(W(r.state))}</span>${r.request.count} picture(s)${r.request.size ? ' · ' + esc(r.request.size) : ''}${r.for ? ' · for ' + esc(r.for) : ''} · asked by ${esc(r.asked_by)}</div>
      <div class="dk-text">${esc(r.request.words)}</div><div class="dk-thumbs">${r.pictures.map(f => `<img src="${picUrl(r.id, f)}" title="${esc(f)}">`).join('')}</div>
      ${r.made.length ? `<div class="dk-meta">The seat says it made ${r.made.length}: ${r.made.map(m => esc(m.ref || '?')).join(', ')}</div>` : ''}`,
    `<button class="dk-btn" data-copy="${esc(r.id)}">Copy the words</button>` + (['open', 'handed_in'].includes(r.state) ?
      `<button class="dk-btn yes" data-v="accepted">Accept</button><button class="dk-btn no" data-v="declined">Decline</button><button class="dk-btn meh" data-v="withdrawn">Withdraw</button>` : '') +
    `<button class="dk-btn" disabled title="BUILD 112 Part 4: through the picture gate into the world queue">Make it in 3D (Part 4)</button>`);
  h += `</div><h3 style="font-size:14px;margin:16px 0 4px">Ask for a picture</h3><div class="dk-form" id="dk-pform">
      <input name="title" placeholder="Title (short)"><input name="for" placeholder="For (a world-list id, if one)"><input name="count" placeholder="How many (1)"><input name="size" placeholder="Size (e.g. 1024x1024)">
      <textarea name="words" placeholder="The picture in plain words"></textarea><button class="dk-btn" id="dk-pgo">Ask</button></div>`;
  b.innerHTML = h;
  b.querySelectorAll('.dk-thumbs img,.dk-ib img').forEach(i => i.onclick = () => window.open(i.src, '_blank'));
  const oi = $('#dk-open-inbox'); if (oi) oi.onclick = async () => { const r = await post('desk_open_inbox', {game: gid(), seat: D.seat}); toast(r.message, r.ok); };
  const pa = $('#dk-pair-all'); if (pa) pa.onclick = async () => { const r = await post('desk_pair_all', {game: gid(), seat: D.seat}); toast(r.message, r.ok); load('pictures'); };
  b.querySelectorAll('[data-pair]').forEach(e => e.onclick = async () => { const sel = e.parentElement.querySelector('select'); if (!sel.value) return toast('pick the request first', false);
    const r = await post('desk_pair', {game: gid(), seat: D.seat, file: e.dataset.pair, request: sel.value}); toast(r.message, r.ok); load('pictures'); });
  b.querySelectorAll('[data-copy]').forEach(e => e.onclick = async () => { const r = await post('desk_copy', {game: gid(), seat: D.seat, kind: 'picture', id: e.dataset.copy}); if (r.ok) copyText(r.text); else toast(r.message, false); });
  b.querySelectorAll('[data-v]').forEach(e => e.onclick = () => { const id = e.closest('.dk-card').dataset.id; reasonThen(`${id}: ${W(e.dataset.v)}`, '', why => decide('picture', id, e.dataset.v, why)); });
  $('#dk-pgo').onclick = async () => { const f = {}; b.querySelectorAll('#dk-pform [name]').forEach(e => f[e.name] = e.value);
    const r = await post('desk_picture_ask', {game: gid(), seat: D.seat, ...f}); toast(r.message, r.ok); if (r.ok) load('pictures'); };
}

// ---------------------------------------------------------------- asks (read-throughs)
function paintAsks(b, d) {
  let h = `<div class="dk-cols">` + (d.asks.map(a => card(a, `<div class="dk-meta"><span class="dk-chip">${esc(W(a.state))}</span>${esc(W(a.ask_kind))} · asked by ${esc(a.asked_by)} · ${esc(a.at)}</div>
      <div class="dk-text">${esc(a.look_for)}</div><div class="dk-meta">${(a.files || []).map(esc).join('<br>')}</div>
      ${a.state === 'open' ? `<textarea class="dk-ta" style="min-height:70px" placeholder="By hand: paste the app's answer here" data-paste="${esc(a.id)}"></textarea>` : ''}`,
    `<button class="dk-btn" data-copy="${esc(a.id)}">Copy the ask with its files</button>` + (a.state === 'open' ? `<button class="dk-btn yes" data-file="${esc(a.id)}">File the pasted answer</button><button class="dk-btn meh" data-close="${esc(a.id)}">Close the ask</button>` : ''))).join('') || '<div class="dk-meta">No asks yet.</div>') + `</div>`;
  h += `<h3 style="font-size:14px;margin:16px 0 4px">Ask for a read-through</h3><div class="dk-form" id="dk-aform">
      <input name="title" placeholder="Title"><input name="kind" placeholder="Kind (e.g. same_sounding_lines)">
      <textarea name="files" placeholder="Files: one per line, game/... or forge/... (globs like game/project/data/**/*.json are fine)"></textarea>
      <textarea name="look_for" placeholder="What to look for, in plain words"></textarea><button class="dk-btn" id="dk-ago">Ask</button></div>`;
  b.innerHTML = h;
  b.querySelectorAll('[data-copy]').forEach(e => e.onclick = async () => { const r = await post('desk_copy', {game: gid(), seat: D.seat, kind: 'ask', id: e.dataset.copy}); if (r.ok) copyText(r.text); else toast(r.message, false); });
  b.querySelectorAll('[data-file]').forEach(e => e.onclick = async () => { const t = b.querySelector(`[data-paste="${e.dataset.file}"]`).value;
    if (!t.trim()) return toast('paste the answer first', false);
    const r = await post('desk_paste', {game: gid(), seat: D.seat, ask: e.dataset.file, text: t}); toast(r.message, r.ok); load('asks'); });
  b.querySelectorAll('[data-close]').forEach(e => e.onclick = () => reasonThen(`Close ${e.dataset.close}`, 'Read through; findings are on the Findings board.', why => decide('ask', e.dataset.close, 'closed', why)));
  $('#dk-ago').onclick = async () => { const f = {}; b.querySelectorAll('#dk-aform [name]').forEach(e => f[e.name] = e.value);
    const r = await post('desk_ask', {game: gid(), seat: D.seat, ...f}); toast(r.message, r.ok); if (r.ok) load('asks'); };
}

// ---------------------------------------------------------------- what it may read · what it read
function paintMayRead(b, d) {
  const m = d.may_read;
  b.innerHTML = `<div class="dk-head" style="border-color:#f0b040">Whatever the seat reads leaves this computer. Keep the list short. Only you change it; the seat sees the new list on its next call.</div>
    <textarea class="dk-ta" id="dk-list">${esc(JSON.stringify(m.list, null, 1))}</textarea>
    <div class="dk-btns"><button class="dk-btn yes" id="dk-save">Save the list</button></div>
    <p class="dk-meta">Never, whatever the list says: ${m.built_in_never.map(esc).join(' · ')} — and anything git-ignored, any link, anything that is not text.</p>`;
  $('#dk-save').onclick = async () => { let j; try { j = JSON.parse($('#dk-list').value); } catch (e) { return toast('that is not valid JSON: ' + e, false); }
    const r = await post('desk_may_read_save', {game: gid(), seat: D.seat, list: j}); toast(r.message, r.ok); if (r.ok) load('mayread'); };
}
function paintReads(b, d) {
  const rows = d.reads.slice().reverse();
  b.innerHTML = `<div class="dk-head">Every read the seat made — what left this computer — newest first (the last seven days). Refusals in red.</div>
    <table class="dk-log">${rows.map(r => `<tr class="${r.refused ? 'refused' : ''}"><td>${esc(r.at)}</td><td>${esc(r.op)}</td><td>${esc(r.path)}</td><td>${r.refused ? esc(r.refused) : (r.bytes != null ? Math.round(r.bytes / 1024 * 10) / 10 + ' KB' : '') + (r.lines ? ' · lines ' + r.lines.join('–') : '') + (r.hits != null ? ' · ' + r.hits + ' hits' : '') + (r.count != null ? ' · ' + r.count + ' files' : '')}</td></tr>`).join('') || '<tr><td>Nothing read yet.</td></tr>'}</table>`;
}

window.loadDesk = load;
})();
