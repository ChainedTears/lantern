import sys
p = "board.html"
s = open(p).read()
assert "id=\"hx\"" not in s, "already patched"

CSS = r"""
  /* ---- Hermes at work: a small dark terminal card under "Right now" while the agent runs ----
     Fed by the tv-status plugin through agentstate.py; no AI touches what it shows. */
  section.focus { display:flex; flex-direction:column; }
  #hx { flex:none; margin-top:auto; background:#25231F; color:#D9D6CC; border-radius:12px; overflow:hidden;
        font:13.5px/1.5 ui-monospace,'SF Mono','JetBrains Mono',Menlo,'DejaVu Sans Mono',monospace;
        max-height:0; opacity:0; transform:translateY(14px); pointer-events:none;
        transition:max-height 560ms var(--spring), opacity 360ms var(--soft), transform 560ms var(--spring); }
  #hx.on { max-height:330px; opacity:1; transform:none; }
  #hx .hx-head { display:flex; align-items:center; gap:10px; padding:11px 18px 9px; border-bottom:1px solid #38352F;
                 font-size:11.5px; letter-spacing:.09em; text-transform:uppercase; color:#8F8C80; }
  #hx .hx-dot { width:8px; height:8px; border-radius:50%; background:#5E765E; flex:none; }
  #hx.busy .hx-dot { background:var(--clay); animation:breathe 900ms var(--soft) infinite alternate; }
  #hx .hx-title { color:#EDEAE0; font-weight:600; }
  #hx .hx-src { flex:1; }
  #hx .hx-time { font-variant-numeric:tabular-nums; }
  #hx .hx-body { display:grid; grid-template-columns:minmax(0,1fr); gap:14px; padding:10px 18px 14px; }
  #hx.shot .hx-body { grid-template-columns:minmax(0,1fr) 250px; }
  #hx .hx-lines > div { white-space:nowrap; overflow:hidden; text-overflow:ellipsis; }
  #hx .hx-lines .dim { color:#7D7A6E; }
  #hx .hx-lines .out { color:#A9A699; padding-left:2ch; }
  #hx .hx-lines .bad { color:#E0846A; }
  #hx .hx-lines .ok { color:#8DAA8D; }
  #hx .tag { display:inline-block; min-width:7ch; color:#8F8C80; }
  #hx .ps { color:var(--clay); font-weight:700; }
  #hx .cur { display:inline-block; width:.55em; height:1.05em; margin-left:2px; vertical-align:-.15em; background:var(--clay);
             animation:blinkc 1s steps(1) infinite; }
  @keyframes blinkc { 50% { opacity:0; } }
  #hx .think i { display:inline-block; font-style:normal; animation:breathe 1.2s var(--soft) infinite alternate; }
  #hx .think i:nth-child(2) { animation-delay:.2s; } #hx .think i:nth-child(3) { animation-delay:.4s; }
  #hx .hx-shot { width:250px; height:156px; object-fit:cover; object-position:top; border-radius:8px; border:1px solid #38352F; display:none; background:#1B1A17; }
  #hx.shot .hx-shot { display:block; }
  /* background jobs: one quiet line, no output, no screenshot */
  #hx.cron { background:#2D2B26; color:#B9B6AA; font-size:12.5px; }
  #hx.cron .hx-head { border-bottom:0; padding:9px 16px 3px; }
  #hx.cron .hx-body { padding:0 16px 10px; }
  #hx.cron .hx-lines .dim, #hx.cron .hx-lines .out { display:none; }
  #hx.cron.shot .hx-body { grid-template-columns:minmax(0,1fr); } #hx.cron .hx-shot { display:none !important; }
"""
s = s.replace("  /* wind-down: from 30 min before", CSS + "\n  /* wind-down: from 30 min before", 1)

s = s.replace('<section class="focus"><h2>Right now</h2><div id="focus"></div></section>',
 '<section class="focus"><h2>Right now</h2><div id="focus"></div>\n'
 '  <div id="hx"><div class="hx-head"><i class="hx-dot"></i><span class="hx-title">Hermes</span><span class="hx-src" id="hxs">working</span><span class="hx-time" id="hxt"></span></div>\n'
 '    <div class="hx-body"><div class="hx-lines" id="hxl"></div><img class="hx-shot" id="hxi" alt=""></div></div></section>', 1)

JS = r"""
// ---- Hermes at work card ----------------------------------------------------------
let hxLast = '', hxStart = 0, hxBusy = false;
const hxTag = {terminal:'shell', browser:'browser', search:'web', file:'files', code:'python', agent:'agents', skill:'skill', vault:'login', ask:'you', vision:'vision', tts:'voice', tool:'tool'};
function renderAgent() {
  const a = state.agent || {on:false}, el = $('hx'), j = JSON.stringify(a);
  if (j === hxLast) return;
  hxLast = j;
  if (!a.on) { el.classList.remove('on', 'busy'); return; }
  const cron = a.src === 'cron', run = a.run || [], last = a.last;
  el.classList.toggle('cron', cron); el.classList.toggle('busy', !!a.busy);
  $('hxs').textContent = (cron ? 'background job' : 'working for you') + (a.busy ? '' : ' · done');
  if (a.busy && !hxBusy) hxStart = Date.now();
  hxBusy = !!a.busy;
  let h = '';
  const line = (r, live) => {
    const t = '<span class="tag">' + (hxTag[r.kind] || 'tool') + '</span>';
    if (r.kind === 'terminal') return '<div>' + (live ? '<span class="ps">$</span> ' : '<span class="dim">$ </span>') + esc(r.label) + (live ? '<span class="cur"></span>' : '') + '</div>';
    return '<div>' + t + (r.url ? esc(r.url) + ' · ' : '') + esc(r.label) + (live ? '<span class="cur"></span>' : '') + '</div>';
  };
  if (!cron) for (const l of (a.log || []).slice(0, -1).slice(-2)) h += '<div class="dim">' + (l.ok ? '✓ ' : '✗ ') + esc(l.label) + '</div>';
  if (run.length) {
    for (const r of run.slice(-(cron ? 1 : 2))) h += line(r, true);
  } else if (last) {
    h += line(last, false).replace('<div>', '<div class="dim">');
    if (!cron && last.out && last.out.length) h += last.out.map(o => '<div class="out">' + esc(o) + '</div>').join('');
    if (last.code != null && last.kind === 'terminal') h += '<div class="' + (last.code ? 'bad' : 'ok') + '">' + (last.code ? '✗ exit ' + last.code : '✓ done') + '</div>';
    else h += '<div class="' + (last.ok ? 'ok' : 'bad') + '">' + (last.ok ? '✓ done' : '✗ failed') + '</div>';
  }
  if (a.busy && !run.length) h += '<div class="think"><span class="ps">›</span> thinking<i>.</i><i>.</i><i>.</i></div>';
  $('hxl').innerHTML = h;
  const shot = !cron && a.shot, img = $('hxi');
  el.classList.toggle('shot', !!shot);
  if (shot) { const u = '/agent_shot.png?v=' + a.shot; if (img.getAttribute('src') !== u) img.src = u; }
  el.classList.add('on');
}
setInterval(() => { if (!hxBusy) { $('hxt').textContent = ''; return; } const s = Math.round((Date.now() - hxStart) / 1000);
  $('hxt').textContent = s < 60 ? s + 's' : Math.floor(s / 60) + 'm ' + String(s % 60).padStart(2, '0') + 's'; }, 1000);

let mtime, page, lastRest;
"""
s = s.replace("\nlet mtime, page, lastRest;\n", JS, 1)
s = s.replace("  renderChat(state.chat);\n  checkHome();", "  renderChat(state.chat);\n  renderAgent();\n  checkHome();", 1)
s = s.replace("chat: null, music:", "chat: null, agent: null, music:", 1)
assert "renderAgent();" in s and "agent: null" in s and 'id="hx"' in s
open(p, "w").write(s)
print("patched")
