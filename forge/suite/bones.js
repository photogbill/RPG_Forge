// 3D → Bones (BUILD 136 Part 3): every place the overnight Blender run built, on one page for one bulk look. Greybox:
// structure only, not the game. One button approves everything not flagged; a click on a sheet flags it with one line.
// ✦ William 2026-11-18: "I would rather notice something wrong to fix later, than to go item by item which takes longer."
// Uses the shell's helpers (api, post, toast, esc, gid). Names no game.
(function () {
'use strict';
const css = `
#v-bones{max-width:1800px}
.bn-grey{background:#962a1e;color:#fff;font-weight:650;padding:7px 12px;border-radius:8px;margin:0 0 10px;letter-spacing:.2px}
.bn-top{display:flex;flex-wrap:wrap;gap:10px;align-items:center;margin:0 0 10px;font-size:13px;color:var(--dim)}
.bn-chip{border-radius:999px;padding:2px 10px;border:1px solid var(--kc,#666);color:var(--kc,#ccc);font-size:12px}
.bn-btn{font:inherit;font-size:13px;border:1px solid var(--line);border-radius:7px;padding:5px 12px;background:var(--panel2);color:var(--ink);cursor:pointer}
.bn-btn.go{background:#2f6f3f;border-color:#3fbf6f}
.bn-box{background:var(--panel);border:1px solid var(--line);border-radius:10px;padding:10px 14px;margin:0 0 12px;font-size:13px}
.bn-box h3{margin:0 0 6px;font-size:14px}
.bn-box li{margin:2px 0}
.bn-kind{margin:18px 0 8px;font-size:15px;font-weight:650;color:#5fc4e8}
.bn-grid{display:grid;grid-template-columns:repeat(auto-fill,minmax(330px,1fr));gap:10px}
.bn-card{background:var(--panel);border:1px solid var(--line);border-left:5px solid var(--kc,#555);border-radius:9px;overflow:hidden;cursor:pointer;font-size:12.5px}
.bn-card:hover{border-color:var(--accent)}
.bn-card img{width:100%;display:block;background:#222;min-height:60px}
.bn-card .b{padding:6px 9px}
.bn-card .n{font-weight:650;color:var(--ink)}
.bn-card .id{font-family:ui-monospace,Consolas,monospace;font-size:11px;color:var(--faint)}
.bn-card .m{color:var(--dim);margin-top:3px}
.bn-flag{color:#ffb4a0;margin-top:3px}
`;
let styled = false, D = null;
const KC = {approved: '#3fbf6f', flagged: '#f06040', failed: '#f0b040', plain: '#555', notbuilt: '#333'};
function colour(x) { return x.flag ? KC.flagged : (x.failed_checks && x.failed_checks.length ? KC.failed : (x.approved ? KC.approved : (x.state === 'built' ? KC.plain : KC.notbuilt))); }
function card(x) {
  const mark = x.mark ? `<span class="bn-chip" style="--kc:#c9a0ff">${esc(x.mark)}</span> ` : '';
  const la = x.lookalike ? `look-alike: ${esc(x.lookalike[0])} (${x.lookalike[1]})` : 'no look-alike';
  const fc = (x.failed_checks || []).length ? `<span class="bn-chip" style="--kc:${KC.failed}">check failed: ${esc(x.failed_checks.join(', '))}</span> ` : '';
  const ap = x.approved ? `<span class="bn-chip" style="--kc:${KC.approved}">approved · ${esc(x.approved.who)}</span> ` : '';
  const wk = x.walked_in_game ? `<span class="bn-chip" style="--kc:#5fc4e8">walkable in the game</span>` + (x.left_out_m2 > 4 ? ` <span title="upper storeys are not walkable in the game's one-storey walker yet">+${Math.round(x.left_out_m2)} m² upstairs</span>` : '')
    : `<span class="bn-chip" style="--kc:#888" title="${esc(x.not_walkable_why || '')}">not in the game yet</span>`;
  const img = x.contact ? `<img loading="lazy" src="/suite/bonesfile?id=${encodeURIComponent(gid())}&p=${encodeURIComponent(x.id)}&w=520" alt="">` : `<div style="padding:24px;color:var(--faint)">${esc(x.state)}</div>`;
  return `<div class="bn-card" style="--kc:${colour(x)}" data-id="${esc(x.id)}">${img}<div class="b">
    <div class="n">${esc(x.name)}</div><div class="id">${esc(x.id)} · ${esc(x.script || '')}</div>
    <div class="m">${x.across_s ? '≈ ' + x.across_s + ' s to walk across at a walk (' + x.across_m + ' m)' : 'size not known'} · ${x.doors} doors · ${x.walkable_m2 ? Math.round(x.walkable_m2) + ' m² walkable' : ''}</div>
    <div class="m">${la}</div><div class="m">${mark}${fc}${ap}${wk}</div>
    ${x.flag ? `<div class="bn-flag">⚑ ${esc(x.flag.reason)} — ${esc(x.flag.who)}</div>` : ''}</div></div>`;
}
async function load() {
  const v = document.getElementById('v-bones');
  if (!styled) { const s = document.createElement('style'); s.textContent = css; document.head.appendChild(s); styled = true; }
  v.innerHTML = '<p style="color:var(--dim)">Reading the bones…</p>';
  try { D = await api('/api/suite/bones?id=' + encodeURIComponent(gid())); } catch (e) { v.innerHTML = '<p>' + esc(e) + '</p>'; return; }
  if (D.error) { v.innerHTML = '<p>' + esc(D.error) + '</p>'; return; }
  const c = D.counts || {}, lo = D.left_out || {fixed: [], groups: []};
  let h = `<div class="bn-grey">${esc(D.greybox)} — every picture here is stand-in structure: nothing is dressed, nobody is placed</div>
  <div class="bn-top"><b style="color:var(--ink)">Bones: ${c.built}/${c.places} built</b>
    <span class="bn-chip" style="--kc:${KC.approved}">${c.approved} approved</span><span class="bn-chip" style="--kc:${KC.flagged}">${c.flagged} flagged</span>
    <span class="bn-chip" style="--kc:${KC.failed}">${c.checks_failed} with a check failed</span><span class="bn-chip" style="--kc:#5fc4e8">${c.walked_in_game} walkable in the game</span>
    <button class="bn-btn go" id="bn-all" title="Approves the SHAPE of every built place not flagged and with every check passed (not its look, not its dressing). Signed with your name.">Approve everything not flagged</button>
    <button class="bn-btn" id="bn-take" title="forge/placestakein.py: every built place into the game's developer menu again (a few minutes)">Take the bones into the game again</button></div>
  <div class="bn-box"><h3>Left out of the build, and why (BUILD 136 Part 4)</h3><ul>
    ${lo.fixed.map(f => `<li><b>${esc(f.what)}</b> — ${esc(f.why)}</li>`).join('')}</ul>
    <details><summary>The register's own reasons (${lo.groups.reduce((a, g) => a + g.places.length, 0)} rows not to build; ${lo.already} more are real stages already)</summary><ul>
    ${lo.groups.map(g => `<li><b>${esc(g.why)}</b>: ${g.places.map(p => esc(p.id)).join(', ')}</li>`).join('')}</ul></details></div>
  <div class="bn-box"><h3>Sameness: ${c.same_pairs} pairs closer than ${D.same_threshold} — ${c.same_rule_broken} of them in two different places</h3>
    <div style="color:var(--dim)">BUILD 134 rule 7: no two towns get the same building. A pair here differs by little more than its seed. Some are meant (one building's floors, one town in two eras); the rest want a different footprint.</div>
    <details><summary>the pairs</summary><ul>${(D.same || []).map(p => `<li>${p.rule_broken ? '⚠ ' : ''}<b>${esc(p.a)}</b> ~ <b>${esc(p.b)}</b> (${esc(p.kind)}, ${p.distance})${p.rule_broken ? ' — ' + esc(p.towns.join(' / ')) : ''}</li>`).join('')}</ul></details></div>`;
  (D.kinds || []).forEach(k => {
    h += `<div class="bn-kind">${esc(k.kind)} · ${k.places.length}</div><div class="bn-grid">${k.places.map(card).join('')}</div>`;
  });
  v.innerHTML = h;
  v.querySelectorAll('.bn-card').forEach(el => el.onclick = () => flagOne(el.dataset.id));
  document.getElementById('bn-all').onclick = async () => {
    if (!confirm('Approve the bones (the shape only) of every built place that is not flagged and passed every check?')) return;
    const r = await post('bones_approve_all', {game: gid()}); toast(r.message, r.ok); load();
  };
  document.getElementById('bn-take').onclick = async () => {
    toast('Taking the bones in — this takes a few minutes…');
    const r = await post('bones_take_in', {game: gid()}); toast(r.message, r.ok); load();
  };
}
async function flagOne(id) {
  const x = (D.kinds || []).flatMap(k => k.places).find(p => p.id === id);
  if (!x) return;
  if (x.flag) {
    if (!confirm(`Take the flag off ${id}? (${x.flag.reason})`)) return;
    const r = await post('bones_unflag', {game: gid(), place: id}); toast(r.message, r.ok); load(); return;
  }
  const reason = prompt(`Flag ${id} — one line, what is wrong:`);
  if (!reason) return;
  const r = await post('bones_flag', {game: gid(), place: id, reason}); toast(r.message, r.ok); load();
}
window.loadBones = load;
})();
