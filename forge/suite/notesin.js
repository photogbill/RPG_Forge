// Story → Notes (BUILD 131 Part 4): your notes and exported chats, sorted into canon, a later game, or not used.
// Drop files into the drop folder (or drag them onto notes_in.bat), press Take in; each note lists every name it uses
// (already canon · new · may contradict, with the line) and one card a passage, with three presses. Your own words go to
// canon in one press; an assistant's words are marked and need a second look. Uses the shell's helpers (api, post,
// toast, esc, gid). Names no game. The work is forge/suite/notes_in.py.
(function () {
'use strict';
const css = `
#v-notesin{max-width:1250px}
.ni-top{display:flex;flex-wrap:wrap;gap:10px;align-items:center;margin:0 0 10px;font-size:13px;color:var(--dim)}
.ni-btn{font:inherit;font-size:12.5px;border:1px solid var(--line);border-radius:7px;padding:5px 11px;background:var(--panel2);color:var(--ink);cursor:pointer}
.ni-btn:hover{border-color:var(--accent)} .ni-btn.canon{border-color:#3fbf6f;color:#7be0a0} .ni-btn.later{border-color:#7ab8ff;color:#a9d0ff} .ni-btn.no{border-color:#777;color:#bbb}
.ni-list{display:flex;flex-direction:column;gap:6px}
.ni-n{background:var(--panel);border:1px solid var(--line);border-left:5px solid #f0b040;border-radius:8px;padding:8px 10px;cursor:pointer}
.ni-n.done{border-left-color:#3fbf6f} .ni-n b{color:var(--ink)} .ni-n span{color:var(--dim);font-size:12px}
.ni-terms{display:flex;flex-wrap:wrap;gap:5px;margin:8px 0 14px}
.ni-t{border-radius:999px;padding:2px 9px;font-size:12px;border:1px solid}
.ni-t.canon{border-color:#3a6;color:#8d8} .ni-t.new{border-color:#f0b040;color:#f0b040} .ni-t.contradicts{border-color:#e5534b;color:#ff8a80}
.ni-p{background:var(--panel);border:1px solid var(--line);border-radius:9px;padding:10px 12px;margin:0 0 9px}
.ni-p.assistant{border-left:5px solid #b48aff} .ni-p.owner{border-left:5px solid #3fbf6f}
.ni-p .who{font-size:12px;font-weight:650;margin-bottom:4px} .ni-p.assistant .who{color:#c9a8ff} .ni-p.owner .who{color:#7be0a0}
.ni-p .tx{white-space:pre-wrap;font-size:13.5px;line-height:1.45;color:var(--ink)}
.ni-p .row{display:flex;gap:8px;margin-top:8px;align-items:center;font-size:12.5px;color:var(--dim)}
.ni-p.pressed{opacity:.62}
.ni-note{font-size:12.5px;color:var(--dim);margin:0 0 8px;max-width:1100px}
.ni-paste{width:100%;min-height:90px;font:inherit;font-size:13px;background:#121217;color:var(--ink);border:1px solid var(--line);border-radius:7px;padding:7px}
`;
let styled = false, open = null;
const WHO = {owner: 'your words', assistant: "the assistant's words"};
const PRESS = {canon: 'Canon', later: 'Later game', not_used: 'Not used'};

async function load() {
  const v = document.getElementById('v-notesin');
  if (!styled) { const s = document.createElement('style'); s.textContent = css; document.head.appendChild(s); styled = true; }
  if (open) return showNote(open);
  v.innerHTML = '<p style="color:var(--dim)">Reading the notes…</p>';
  let d;
  try { d = await api('/api/suite/notesin?id=' + encodeURIComponent(gid())); } catch (e) { v.innerHTML = '<p>' + esc(e) + '</p>'; return; }
  if (d.error) { v.innerHTML = '<p>' + esc(d.error) + '</p>'; return; }
  let h = `<div class="ni-top"><b style="color:var(--ink)">Notes</b>
    <button class="ni-btn canon" id="ni-drop">Take in what's in the drop folder</button>
    <span>drop folder: <code>${esc(d.drop)}</code> — or drag files onto <b>notes_in.bat</b></span></div>
    <p class="ni-note">Text, Markdown or PDF (a PDF with no text layer is read by OCR). An exported chat is split into your words and the
    assistant's. Every name is checked against canon: <span class="ni-t canon">already canon</span> <span class="ni-t new">new</span>
    <span class="ni-t contradicts">may contradict</span>. Your own words go to canon in one press; the assistant's need a second look.</p>
    <details><summary class="ni-note" style="cursor:pointer">…or paste a note</summary>
    <textarea class="ni-paste" id="ni-text" placeholder="paste a note or a chat (User prompt: / Response: markers split it)"></textarea>
    <button class="ni-btn" id="ni-take">Take this in</button></details><div class="ni-list">`;
  for (const n of d.notes || []) {
    h += `<div class="ni-n${n.waiting ? '' : ' done'}" data-n="${esc(n.id)}"><b>${esc(n.title)}</b>
      <span> · ${esc(n.at.slice(0, 16).replace('T', ' '))} · ${n.kind} · ${n.waiting} of ${n.proposals} to sort · ${n.new_terms} new
      names${n.contradicts ? ` · <b style="color:#ff8a80">${n.contradicts} may contradict</b>` : ''}${(n.missing || []).length ? ' · ⚠ ' + esc(n.missing[0]) : ''}</span></div>`;
  }
  if (!(d.notes || []).length) h += '<p style="color:var(--dim)">No notes yet.</p>';
  v.innerHTML = h + '</div>';
  v.querySelector('#ni-drop').onclick = async () => { const r = await post('/api/suite/act/notesin_drop', {game: gid()}); toast(r.message); load(); };
  v.querySelector('#ni-take').onclick = async () => {
    const t = v.querySelector('#ni-text').value; if (!t.trim()) return;
    const r = await post('/api/suite/act/notesin_text', {game: gid(), text: t}); toast(r.message); if (r.ok) { open = r.note; } load(); };
  v.querySelectorAll('.ni-n').forEach(x => x.onclick = () => { open = x.dataset.n; load(); });
}

async function showNote(nid) {
  const v = document.getElementById('v-notesin');
  let n;
  try { n = await api('/api/suite/notesin?id=' + encodeURIComponent(gid()) + '&note=' + encodeURIComponent(nid)); } catch (e) { v.innerHTML = esc(e); return; }
  if (n.error) { open = null; return load(); }
  let h = `<div class="ni-top"><button class="ni-btn" id="ni-back">← all notes</button><b style="color:var(--ink)">${esc(n.title)}</b>
    <span>${n.kind} · ${n.pages} page(s)${(n.ocr_pages || []).length ? ' · read by OCR: ' + n.ocr_pages.join(', ') : ''} · checked against
    ${n.canon_files} canon files and ${n.claims} claims</span><button class="ni-btn" id="ni-reread">Read again against canon</button></div>`;
  for (const m of n.missing || []) h += `<p class="ni-note" style="color:#ff8a80">⚠ ${esc(m)}</p>`;
  h += '<div class="ni-terms">' + (n.terms || []).map(t => `<span class="ni-t ${t.status}" title="${esc(t.status === 'contradicts'
      ? 'says: ' + t.says + '\ncanon (' + t.where + '): ' + t.line : (t.where ? 'in ' + t.where : 'not in canon'))}">${esc(t.term)}${t.in_owner ? '' : ' ·a'}</span>`).join('') + '</div>';
  for (const p of n.proposals || []) {
    const pr = p.press;
    h += `<div class="ni-p ${p.from}${pr ? ' pressed' : ''}"><div class="who">${WHO[p.from] || p.from}${p.new && p.new.length ? ' · new: ' + esc(p.new.join(', ')) : ''}</div>
      <div class="tx">${esc(p.text)}</div><div class="row">`;
    if (pr) {
      h += `<b>${PRESS[pr.choice]}</b> — ${esc(pr.by)}, ${esc(pr.at.slice(0, 16).replace('T', ' '))} <button class="ni-btn" data-u="${p.id}">Take back</button>`;
    } else {
      h += `<button class="ni-btn canon" data-p="${p.id}" data-c="canon"${p.from === 'assistant' ? ' data-second="1"' : ''}>Canon${p.from === 'assistant' ? ' (second look)' : ''}</button>
        <button class="ni-btn later" data-p="${p.id}" data-c="later">Later game</button>
        <button class="ni-btn no" data-p="${p.id}" data-c="not_used">Not used</button>`;
    }
    h += '</div></div>';
  }
  if (!(n.proposals || []).length) h += '<p style="color:var(--dim)">Nothing in this note to sort.</p>';
  v.innerHTML = h;
  v.querySelector('#ni-back').onclick = () => { open = null; load(); };
  v.querySelector('#ni-reread').onclick = async () => { const r = await post('/api/suite/act/notesin_reread', {game: gid(), note: nid}); toast(r.message); showNote(nid); };
  v.querySelectorAll('[data-p]').forEach(b => b.onclick = async () => {
    let second = false;
    if (b.dataset.second) { second = confirm("These are the assistant's words, not yours. Make them canon as they stand?"); if (!second) return; }
    const r = await post('/api/suite/act/notesin_press', {game: gid(), note: nid, p: b.dataset.p, choice: b.dataset.c, second_look: second});
    toast(r.message); showNote(nid);
  });
  v.querySelectorAll('[data-u]').forEach(b => b.onclick = async () => {
    const r = await post('/api/suite/act/notesin_undo', {game: gid(), note: nid, p: b.dataset.u}); toast(r.message); showNote(nid);
  });
}
window.loadNotesIn = function () { open = null; load(); };
})();
