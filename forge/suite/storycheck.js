// Story → Checks (BUILD 131 Part 5): the story board checks itself — pacing along each path, side quests that open
// nothing, the lock, people across the eras. The work is forge/suite/storycheck.py. Names no game.
(function () {
'use strict';
const css = `#v-storycheck{max-width:1150px} .sc-h{font-size:14px;font-weight:650;color:#7aa7ff;margin:16px 0 4px}
.sc-l{font-size:13.5px;color:var(--ink);margin:0 0 6px} .sc-i{font-size:12.5px;color:var(--dim);margin:2px 0 2px 14px}
.sc-t{border-collapse:collapse;font-size:12.5px;margin-top:6px} .sc-t td,.sc-t th{border:1px solid var(--line);padding:3px 8px;text-align:left}`;
let styled = false;
async function load() {
  const v = document.getElementById('v-storycheck');
  if (!styled) { const s = document.createElement('style'); s.textContent = css; document.head.appendChild(s); styled = true; }
  v.innerHTML = '<p style="color:var(--dim)">Checking the story…</p>';
  let d;
  try { d = await api('/api/suite/storycheck?id=' + encodeURIComponent(gid())); } catch (e) { v.innerHTML = esc(e); return; }
  if (d.error) { v.innerHTML = '<p>' + esc(d.error) + '</p>'; return; }
  const sec = (t, line, items) => `<div class="sc-h">${t}</div><p class="sc-l">${esc(line)}</p>` +
    items.slice(0, 120).map(x => `<div class="sc-i">• ${esc(x.line)}</div>`).join('');
  let h = `<p style="color:var(--dim);font-size:12.5px">${d.beats} beats · ${esc(d.at.replace('T', ' '))}</p>`;
  h += sec('Pacing', d.lines.pacing, d.pacing) + sec('Every side quest opens something', d.lines.rewards, d.rewards) +
       sec('The lock', d.lines.lock, d.lock.flags) + sec('People across the eras', d.lines.eras, d.eras.gone);
  h += '<div class="sc-h">Places by era</div><table class="sc-t"><tr><th>place</th><th>eras: quests · people</th></tr>';
  for (const [p, row] of Object.entries(d.eras.table)) h += `<tr><td>${esc(p)}</td><td>${Object.entries(row).map(([e, v]) =>
    `${esc(e)}: ${v.quests.length} · ${v.people.length}`).join(' &nbsp; ')}</td></tr>`;
  v.innerHTML = h + '</table>';
}
window.loadStoryCheck = load;
})();
