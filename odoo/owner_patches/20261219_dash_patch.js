// applied in the browser to the live dashboard HTML (window._dash)
function patchDash(h) {
  const rep = (a, b) => { if (h.split(a).length !== 2) throw new Error('anchor not unique: ' + a.slice(0, 60)); h = h.replace(a, b); };
  rep('<header><div class="t">Field staff</div>', '<header><div class="t">Glass Wholesale</div>');
  rep('<button data-v="veh">Payments &amp; vehicle</button>', '<button data-v="veh">Glass Wholesale</button>');
  rep("lead ? 'Leads' : 'Field staff';", "lead ? 'Leads' : VIEW === 'inc' ? 'Incentive' : 'Glass Wholesale';");
  rep("'What each must collect before the next vehicle goes. Their bills stop until it is met, unless you approve.'", "'Sunil and Sandeep: what each must collect before the next vehicle goes (their bills stop until it is met, unless you approve). Vidhi: Bathinda wholesale clients she deals with directly.'");
  // incentive tabs: only people with an incentive (not Vidhi)
  rep("    $('#tabs').innerHTML = ppl.map(p => '<button data-u=\"' + p.uid", "    const ip = ppl.filter(p => p.incentive); if (!ip.find(p => String(p.uid) === WHO)) WHO = String(ip[0].uid);\n    $('#tabs').innerHTML = ip.map(p => '<button data-u=\"' + p.uid");
  // total card: everyone with a balance
  rep("  const wt = ppl.filter(p => hasT(p.target));", "  const wt = ppl.filter(p => hasT(p.target) || p.vidhi);\n  const bnow = p => p.vidhi ? (+p.balance_now || 0) : (+p.target.balance_now || 0);");
  rep("const tot = wt.reduce((s, p) => s + (+p.target.balance_now || 0), 0), need = wt.reduce((s, p) => s + (p.target.ok ? 0 : (+p.target.need || 0)), 0);",
      "const tot = wt.reduce((s, p) => s + bnow(p), 0), need = wt.filter(p => !p.vidhi).reduce((s, p) => s + (p.target.ok ? 0 : (+p.target.need || 0)), 0);");
  rep("<h2>Total balance · both areas</h2>", "<h2>Total balance · glass wholesale</h2>");
  rep("wt.map(p => row(esc(p.short), lakh(p.target.balance_now))).join('')", "wt.map(p => row(esc(p.short), lakh(bnow(p)))).join('')");
  rep("<h2>Both at a glance</h2>", "<h2>At a glance</h2>");
  rep("    const t = p.target, sel = String(p.uid) === WHO ? ' sel' : '';\n",
      "    const t = p.target, sel = String(p.uid) === WHO ? ' sel' : '';\n    if (p.vidhi) return '<div data-u=\"' + p.uid + '\" class=\"' + sel + '\" style=\"background:#eef1f6\"><div class=\"nm\">' + esc(p.short) + '</div><div class=\"st\">' + lakh(p.balance_now) + '</div><div style=\"font-size:13px\">' + p.parties + ' Bathinda clients · no vehicle rule</div></div>';\n");
  rep("  const p = ppl.find(x => String(x.uid) === WHO), t = p.target;\n",
      "  const p = ppl.find(x => String(x.uid) === WHO), t = p.target;\n  if (p.vidhi) { $('#app').innerHTML = h + '<div class=\"card\"><h2>Vidhi · Bathinda wholesale</h2>' + row('Clients', p.parties) + row('What they owe now', '<b>' + lakh(p.balance_now) + '</b>') + '<div style=\"margin-top:10px\"><button class=\"cbtn\" data-u=\"' + p.uid + '\">See clients →</button></div></div>' + foot(); wireC(); return; }\n");
  rep("  h += '<div class=\"card\"><h2>' + esc(p.short) + ' · clients</h2>' + row('Clients assigned', p.parties) + row('What his clients owe now', lakh(t.balance_now)) + '</div>';\n  $('#app').innerHTML = h + foot();\n",
      "  h += '<div class=\"card\"><h2>' + esc(p.short) + ' · clients</h2>' + row('Clients assigned', p.parties) + row('What his clients owe now', lakh(t.balance_now)) + '<div style=\"margin-top:10px\"><button class=\"cbtn\" data-u=\"' + p.uid + '\">See clients →</button></div></div>';\n  $('#app').innerHTML = h + foot(); wireC();\n");
  // client list + ledger screens
  const extra = `
// ---- Glass Wholesale: clients -> ledger -> bill (19 Dec 2026) ----
function wireC() { document.querySelectorAll('.cbtn').forEach(b => b.onclick = () => showClients(b.dataset.u)); }
async function showClients(u) {
  const p = DATA.people.find(x => String(x.uid) === String(u)) || { short: '' };
  window.scrollTo(0, 0);
  $('#app').innerHTML = '<button class="lback" id="cb">← Back</button><div class="card"><span class="spin"></span>Loading clients…</div>';
  $('#cb').onclick = draw;
  try {
    const r = await fetch('?op=clients&uid=' + encodeURIComponent(u) + '&t=' + Date.now(), { credentials: 'same-origin', cache: 'no-store' });
    const j = await r.json(); if (!j.ok) throw new Error(j.error || 'Error');
    let h = '<button class="lback" id="cb">← Back</button><div class="card"><h2>' + esc(p.short) + ' · clients</h2><div class="big">' + lakh(j.due) + '</div><div class="mut">' + j.clients.length + ' with a balance · ' + j.n + ' clients in all</div></div><div class="card">';
    h += j.clients.map((c, i) => '<div class="litem" data-i="' + i + '" style="cursor:pointer"><div class="row" style="border:0;padding:0"><div><b>' + esc(c.name) + '</b><div class="mut">' + esc(c.city) + (c.last_bill ? ' · last bill ' + esc(c.last_bill) : '') + '</div></div><div class="v"><b>' + (c.balance < 0 ? '<span style="color:var(--ok)">' + inr(-c.balance) + ' Adv</span>' : inr(c.balance)) + '</b></div></div></div>').join('') + '</div>';
    $('#app').innerHTML = h; $('#cb').onclick = draw;
    document.querySelectorAll('#app .litem').forEach(el => el.onclick = () => showLedger(j.clients[+el.dataset.i].id, u));
  } catch (e) { $('#app').innerHTML = '<button class="lback" id="cb">← Back</button><div class="err">' + esc(e.message) + '</div>'; $('#cb').onclick = draw; }
}
async function showLedger(pid, u) {
  window.scrollTo(0, 0);
  $('#app').innerHTML = '<button class="lback" id="cb">← Clients</button><div class="card"><span class="spin"></span>Loading ledger…</div>';
  $('#cb').onclick = () => showClients(u);
  try {
    const r = await fetch('?op=pledger&partner=' + encodeURIComponent(pid) + '&t=' + Date.now(), { credentials: 'same-origin', cache: 'no-store' });
    const j = await r.json(); if (!j.ok) throw new Error(j.error || 'Error');
    const lines = j.lines.slice().reverse();
    let h = '<button class="lback" id="cb">← Clients</button><div class="card"><h2>' + esc(j.party.name) + '</h2><div class="big">' + inr(j.closing) + '</div><div class="mut">' + esc(j.party.city) + (j.party.phone ? ' · <a class="lp" href="tel:' + esc(j.party.phone) + '">' + esc(j.party.phone) + '</a>' : '') + ' · opening on ' + esc(j.from) + ': ' + inr(j.opening) + '</div></div>';
    h += '<div class="card"><table><tr><th>Date</th><th>Entry</th><th>Dr</th><th>Cr</th><th>Balance</th></tr>' + lines.map(l => '<tr><td>' + esc(l.date) + '</td><td style="text-align:left;white-space:normal">' + (l.move ? '<a class="lp" target="_blank" href="/odoo/action-account.action_move_out_invoice_type/' + l.move + '">' + esc(l.kind) + ' ' + esc(l.ref) + '</a>' : esc(l.kind) + ' <span class="mut">' + esc(l.ref) + (l.note ? ' · ' + esc(l.note) : '') + '</span>') + '</td><td>' + (l.dr ? inr(l.dr) : '') + '</td><td>' + (l.cr ? inr(l.cr) : '') + '</td><td>' + inr(l.bal) + '</td></tr>').join('') + '</table><p class="mut" style="margin:8px 0 0">Newest first. Tap a bill to open it in Odoo.</p></div>';
    $('#app').innerHTML = h; $('#cb').onclick = () => showClients(u);
  } catch (e) { $('#app').innerHTML = '<button class="lback" id="cb">← Clients</button><div class="err">' + esc(e.message) + '</div>'; $('#cb').onclick = () => showClients(u); }
}
`;
  rep("function foot() {", extra + "function foot() {");
  rep(".dbtn button:disabled { opacity:.5; }", ".dbtn button:disabled { opacity:.5; }\n.cbtn { font:inherit; font-weight:700; width:100%; padding:10px; border-radius:10px; border:0; background:var(--ink); color:#fff; }");
  return h;
}
