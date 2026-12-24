/* AGW Receipts app — Day tab (built 5 Dec 2026 for Lakshay).
   Start day (vehicle, beat(s), opening meter number + photo, allowed place) -> visits (check in at a shop,
   check out with an outcome picked from buttons) -> diesel fills (company car) -> end day (closing meter number + photo,
   actual expenses). Server: Odoo website action /website/action/agw-fd-api (repo odoo/agw_fd_api.py).
   Uses helpers from index.html: $, app, esc, inr, rnd, api (for photo chunks via upload), upload, shrink, setBack,
   showTab, hideTabs, errBox, S, getGeo, amountStep. */
"use strict";
const FD_API = 'https://aggarwal-glass.sh-spectre.com/website/action/agw-fd-api';
const FD = { st: null, veh: '', beats: [], other: false, otherTxt: '', reading: '', pic: '', visit: null };

async function fdApi(op, params, tries) {
  const q = new URLSearchParams(Object.assign({ op, d: TOKEN }, params || {}));
  let lastErr;
  for (let i = 0; i < (tries || 2); i++) {
    try {
      const r = await fetch(FD_API + '?' + q.toString(), { cache: 'no-store' });
      const j = await r.json();
      if (!j.ok && j.code === 'not_approved') { waiting(); throw new Error(j.error); }
      if (!j.ok) throw Object.assign(new Error(j.error || 'Something went wrong'), { server: true });
      return j;
    } catch (e) { lastErr = e; if (e.server) break; await new Promise(r => setTimeout(r, 1200)); }
  }
  if (lastErr && !lastErr.server && /fetch|network|load/i.test(lastErr.message)) throw new Error('No internet. Check mobile data and try again.');
  throw lastErr;
}

/* exact GPS for a step that needs it (start, visits, end) */
function fdPos() {
  return new Promise((res, rej) => {
    if (!navigator.geolocation) return rej(new Error('This phone cannot give location.'));
    navigator.geolocation.getCurrentPosition(p => res({ lat: p.coords.latitude, lng: p.coords.longitude, acc: Math.round(p.coords.accuracy) }),
      () => rej(new Error('Turn on location (GPS) and allow it for this app, then try again. लोकेशन चालू करें।')),
      { enableHighAccuracy: true, timeout: 25000, maximumAge: 30000 });
  });
}
async function fdPhoto(b64) { if (!b64) return {}; const u = await upload(b64); return { ph_t: u.t, ph_n: u.n }; }
const fdYmd = d => { const z = new Date(d.getTime() - d.getTimezoneOffset() * 60000); return z.toISOString().slice(0, 10); };
const fdBusy = (btn, txt) => { btn.disabled = true; btn.innerHTML = '<span class="spin"></span>' + (txt || 'Please wait'); };
function fdChips(el, opts, cur, cb) {
  el.innerHTML = opts.map(o => '<button type="button" data-v="' + esc(o[0]) + '" class="' + (o[0] === cur ? 'on' : '') + '">' + esc(o[1]) + '</button>').join('');
  el.querySelectorAll('button').forEach(b => b.onclick = () => { el.querySelectorAll('button').forEach(x => x.classList.toggle('on', x === b)); cb(b.dataset.v); });
}
function fdCam(id, label, required) {
  return '<label>' + label + (required ? ' *' : ' (optional)') + '</label><label class="fdcam" for="' + id + '"><span id="' + id + 'L">📷 Take photo</span></label>' +
    '<input id="' + id + '" type="file" accept="image/*" capture="environment" class="hidden"><div id="' + id + 'P"></div>';
}
function fdCamWire(id, store) {
  const inp = $('#' + id); if (!inp) return;
  const show = b64 => { $('#' + id + 'P').innerHTML = b64 ? '<img src="data:image/jpeg;base64,' + b64 + '" style="max-width:100%;max-height:200px;margin-top:6px;border-radius:8px">' : ''; $('#' + id + 'L').textContent = b64 ? '📷 Retake photo' : '📷 Take photo'; };
  inp.onchange = async () => { const f = inp.files[0]; if (!f) return; const b = await shrink(f, 1100, 0.6); store(b); show(b); };
  return show;
}


/* ---------- background GPS: needs the APK with the BackgroundGeolocation plugin (receipts-v2 and later) ----------
   Runs as an Android foreground service (notification "your working day is on") from Start day to End day.
   Points are kept on the phone (localStorage) and sent in batches, so no network for a while loses nothing. */
const GPS = { id: null, buf: [], lastSend: 0, sending: false, denied: false };
const gpsCap = () => !!(window.Capacitor && window.Capacitor.isNativePlatform && window.Capacitor.isNativePlatform() &&
  window.Capacitor.isPluginAvailable && window.Capacitor.isPluginAvailable('BackgroundGeolocation'));
try { GPS.buf = JSON.parse(localStorage.getItem('fd_pts') || '[]'); } catch (e) { GPS.buf = []; }
const fdHomeAt = () => +(store.get('fd_home_at') || 0);
const fdHomeClear = () => { store.set('fd_home_at', ''); store.set('fd_home_lat', ''); store.set('fd_home_lng', ''); };
const gpsSave = () => store.set('fd_pts', JSON.stringify(GPS.buf.slice(-4000)));
async function gpsFlush(force) {
  if (GPS.sending || !GPS.buf.length) return;
  if (!force && GPS.buf.length < 15 && Date.now() - GPS.lastSend < 180000) return;
  GPS.sending = true;
  try {
    while (GPS.buf.length) { const part = GPS.buf.slice(0, 40); const j = await fdApi('track', { pts: part.join(';') }, 1); if (j && j.noday) break; GPS.buf.splice(0, part.length); gpsSave(); }
    GPS.lastSend = Date.now();
  } catch (e) {}
  GPS.sending = false;
}
function gpsStart() {
  if (!gpsCap()) return false;
  if (GPS.id) return true;
  const old = store.get('fd_watch');
  if (old) { try { window.Capacitor.nativePromise('BackgroundGeolocation', 'removeWatcher', { id: old }).catch(() => {}); } catch (e) {} }
  GPS.id = window.Capacitor.nativeCallback('BackgroundGeolocation', 'addWatcher',
    { backgroundTitle: 'AGW: your working day is on', backgroundMessage: 'Location is recorded until you end the day.', requestPermissions: true, stale: false, distanceFilter: 40 },
    (loc, err) => {
      if (err) { if (err.code === 'NOT_AUTHORIZED') GPS.denied = true; return; }
      if (!loc || !loc.latitude) return;
      GPS.denied = false;
      GPS.buf.push([Math.round((loc.time || Date.now()) / 1000), (+loc.latitude).toFixed(5), (+loc.longitude).toFixed(5), Math.round(loc.accuracy || 0),
        loc.speed ? Math.round(loc.speed * 3.6) : 0, loc.simulated ? 1 : 0].join(','));
      gpsSave(); gpsFlush();
    });
  store.set('fd_watch', GPS.id);
  return true;
}
function gpsStop() {
  const id = GPS.id || store.get('fd_watch');
  if (id && gpsCap()) { try { window.Capacitor.nativePromise('BackgroundGeolocation', 'removeWatcher', { id }).catch(() => {}); } catch (e) {} }
  GPS.id = null; store.set('fd_watch', '');
}
function gpsBox() {
  if (!gpsCap()) return '<div class="err" style="margin:8px 0 0">GPS tracking needs the new app. Ask the office for the latest AGW Receipts app and install it. · GPS के लिए नया ऐप इंस्टॉल करें।</div>';
  if (GPS.denied) return '<div class="err" style="margin:8px 0 0">Location permission is off for this app. <button class="ghost" id="gpsset" style="margin-top:8px">Open settings – allow location</button></div>';
  const st = FD.st || {};
  const gap = +(st.gps_gap || 0);
  const steps = '<ol style="margin:6px 0 0;padding-left:20px;line-height:1.6">' +
    '<li>Tap <b>Open app settings</b> below.</li>' +
    '<li><b>Battery</b> (or Battery usage) → choose <b>Unrestricted / Don\'t optimise</b>, and turn ON <b>Allow background activity</b>.</li>' +
    '<li>Turn ON <b>Auto launch / Auto start</b> (Oppo, Realme, Vivo, Xiaomi) – sometimes under Settings → Apps → Auto launch.</li>' +
    '<li>Open recent apps and <b>lock</b> AGW Receipts (long-press → Lock) so it is not cleared.</li></ol>' +
    '<div style="margin-top:4px">ऐप सेटिंग → बैटरी → Unrestricted / बैकग्राउंड एक्टिविटी चालू करें, Auto launch चालू करें, और Recent apps में AGW Receipts को Lock करें।</div>' +
    '<button class="pri" id="appset" style="margin-top:8px">Open app settings</button>';
  let h = '<div class="muted" style="margin-top:6px">📍 GPS tracking on' + (st.gps_n ? ' · ' + st.gps_n + ' points' + (st.gps_last ? ', last ' + esc(st.gps_last) : '') : '') + (GPS.buf.length ? ' · ' + GPS.buf.length + ' waiting to send' : '') + '</div>';
  if (gap >= 20) h += '<div class="err" style="margin-top:8px"><b>⚠ Tracking stopped for ' + gap + ' minutes.</b> Your phone is closing the app in the background. Do these settings now – the office sees these gaps. · ' + gap + ' मिनट से ट्रैकिंग बंद है, अभी ये सेटिंग करें।' + steps + '</div>';
  else if (!store.get('fd_batt2')) h += '<div style="margin-top:8px;background:#fff6e6;border:1px solid #eadfc8;border-radius:10px;padding:10px 12px;font-size:14px;color:#5c4210"><b>One-time setting so tracking is not stopped:</b>' + steps + '<button class="ghost" id="battok" style="margin-top:8px">I have done these settings</button></div>';
  return h;
}
function gpsWire() {
  if ($('#gpsset')) $('#gpsset').onclick = () => { try { window.Capacitor.nativePromise('BackgroundGeolocation', 'openSettings', {}).catch(() => {}); } catch (e) {} };
  if ($('#battok')) $('#battok').onclick = () => { store.set('fd_batt2', '1'); dayHome(); };
  if ($('#appset')) $('#appset').onclick = () => { try { window.Capacitor.nativePromise('AgwDevice', 'openAppSettings', {}).catch(() => {}); } catch (e) {} };
}

/* ---------- Day home ---------- */
async function dayHome() {
  showTab('day'); setBack(null);
  app.innerHTML = '<div class="card"><span class="spin"></span>Loading your day…</div>';
  try {
    const j = await fdApi('state'); FD.st = j; S.me = j.me; setWho();
    const d = j.day;
    FD.gate = !!j.gate;
    if (j.gate && !fdHomeAt() && !FD.field && store.get('fd_view') === fdYmd(new Date())) return viewOnly();
    if (j.gate && !fdHomeAt() && !FD.field) return gateScreen();
    if (d && d.kind === 'office') { gpsStop(); return officeDay(d); }
    if (d && d.kind === 'absent') { gpsStop(); return absentDay(d); }
    if (d && d.state === 'open') { gpsStart(); gpsFlush(true); return dayRunning(d); }
    if (!d && fdHomeAt()) { gpsStart(); gpsFlush(true); return startDay(); }
    gpsStop(); gpsFlush(true);
    if (!d) return morningPunch();
    dayDone(d);
  } catch (e) { app.innerHTML = '<div class="card">' + errBox(e.message) + '<button class="pri" id="re">Try again</button></div>'; $('#re').onclick = dayHome; }
}

function histHtml() {
  const h = (FD.st && FD.st.history) || [];
  if (!h.length) return '';
  return '<div class="card"><h2>Last days</h2><div class="list">' + h.map(x => '<div class="it"><div><div class="n">' + esc(x.date) + '</div><div class="muted">' + esc(x.beat) + '</div>' +
    '<span class="pill ' + (x.state === 'approved' ? 'ok' : (x.state === 'rejected' || x.state === 'auto' ? 'warn' : '')) + '">' + esc(x.state_txt) + '</span></div>' +
    '<div class="bal"><b>' + inr(x.total) + '</b><div class="muted">' + x.km + ' km · ' + x.visits + ' visits</div></div></div>').join('') + '</div></div>';
}

function dayDone(d) {
  fdHomeClear();
  app.innerHTML = '<div class="card"><h2>Today is done ✓</h2><div class="sum2">' +
    '<div>Beat</div><div class="v">' + esc(d.beat) + '</div><div>Started</div><div class="v">' + esc(d.start) + '</div><div>Ended</div><div class="v">' + esc(d.end || '-') + '</div>' +
    '<div>Km</div><div class="v">' + d.km + '</div><div>Visits</div><div class="v">' + d.visits.length + '</div><div>Collected</div><div class="v">' + inr(d.collected) + '</div>' +
    '<div><b>Expenses to get</b></div><div class="v"><b>' + inr(d.total) + '</b></div></div>' +
    (d.flags ? '<div class="err" style="margin-top:10px">' + esc(d.flags).replace(/\n/g, '<br>') + '</div>' : '') +
    '<p class="muted" style="margin:8px 0 0">The office checks and approves your expenses.</p></div>' + visitsHtml(d) + histHtml();
}


/* ---------- 19 Dec 2026: forced choice when the app opens (Field / Office / Absent) ----------
   Nothing else opens until today is chosen. Office / Absent = no receipts today. Attendance goes into Odoo. */
function gateScreen(msg) {
  showTab('day'); setBack(null); $('#ttl').textContent = 'Today';
  const first = (S.me || '').split(' ')[0];
  app.innerHTML = '<div class="card"><div class="muted">' + esc((FD.st && FD.st.today) || '') + '</div><h2>' + (first ? esc(first) + ', what' : 'What') + ' is today? · आज क्या है?</h2>' + errBox(msg) +
    '<p class="muted" style="margin-top:0">Choose before 10:45 AM. Your attendance is marked from here. · 10:45 से पहले चुनें। Ledger, Ageing and Groups (tabs below) are always open.</p>' +
    '<button class="gold" id="gF" style="text-align:left;padding:14px 16px"><div style="font-size:18px">🚗 Field day · फील्ड</div><div style="font-weight:400;font-size:13px">Pick vehicle and route, collect from route shops</div></button><div style="height:10px"></div>' +
    '<button class="pri" id="gO" style="text-align:left;padding:14px 16px"><div style="font-size:18px">🏢 Office day · ऑफिस</div><div style="font-weight:400;font-size:13px">Present in office – no receipts today</div></button><div style="height:10px"></div>' +
    '<button class="ghost" id="gA" style="text-align:left;padding:14px 16px"><div style="font-size:18px">🏠 Absent · छुट्टी</div><div style="font-weight:400;font-size:13px">Not working today – Lakshay and Vidhi are told</div></button></div>';
  if (new Date().getDay() === 0) {
    $('#gF').insertAdjacentHTML('beforebegin', '<button class="ghost" id="gV" style="text-align:left;padding:14px 16px;border:2px solid var(--gold)"><div style="font-size:18px">📖 Sunday off – only see ledger · सिर्फ़ लेजर देखना है</div><div style="font-weight:400;font-size:13px">Ledger, Ageing and Groups open. No attendance, no receipts.</div></button><div style="height:10px"></div>');
    $('#gV').onclick = () => { store.set('fd_view', fdYmd(new Date())); viewOnly(); };
  }
  $('#gF').onclick = () => { FD.field = true; morningPunch(); };
  $('#gO').onclick = async () => {
    if (!confirm('Mark today as an OFFICE day?\nYou cannot cut receipts today.\nआज ऑफिस डे? आज रसीद नहीं कटेगी।')) return;
    fdBusy($('#gO'), 'Getting location…');
    try { const pos = await fdPos(); await fdApi('office', pos, 1); FD.gate = false; dayHome(); } catch (e) { gateScreen(e.message); }
  };
  $('#gA').onclick = async () => {
    const reason = prompt('Mark today as ABSENT?\nReason (optional) · छुट्टी का कारण:', '');
    if (reason === null) return;
    fdBusy($('#gA'), 'Saving…');
    let pos = {}; try { pos = await fdPos(); } catch (e) {}
    try { await fdApi('absent', Object.assign({ reason }, pos), 1); FD.gate = false; dayHome(); } catch (e) { gateScreen(e.message); }
  };
}
/* Sunday (Lakshay 21 Dec 2026): staff can open the app only to see a ledger / ageing – nothing is marked, no receipts. */
function viewOnly() {
  FD.gate = false; showTab('day'); setBack(null);
  app.innerHTML = '<div class="card"><h2>📖 Sunday – view only</h2><p>Ledger, Ageing and Data Groups are open in the tabs below. No attendance is marked and no receipts can be cut today. · आज सिर्फ़ लेजर देख सकते हैं, रसीद नहीं कटेगी।</p>' +
    '<button class="pri" id="vL">Open Ledger</button><div style="height:8px"></div><button class="ghost" id="vA">Open Ageing</button><div style="height:8px"></div>' +
    '<button class="ghost" id="vW">I am working today – choose Field / Office</button></div>';
  $('#vL').onclick = parties; $('#vA').onclick = ageingScreen;
  $('#vW').onclick = () => { store.set('fd_view', ''); FD.gate = true; gateScreen(); };
}
function officeDay(d, msg) {
  showTab('day'); setBack(null); fdHomeClear();
  app.innerHTML = '<div class="card"><h2>🏢 Office day ✓</h2>' + errBox(msg) + '<div class="sum2"><div>Present from</div><div class="v">' + esc(d.att_in || d.start || '-') + '</div>' +
    '<div>Left office</div><div class="v">' + esc(d.att_out || '–') + '</div></div>' +
    '<div class="err" style="margin-top:10px">No receipts today – it is an office day. · आज ऑफिस डे है, रसीद नहीं कटेगी।</div>' +
    (d.att_out ? '' : '<button class="pri" id="oe">End office day · ऑफिस से निकल रहे हैं</button>') + '</div>' + histHtml();
  if ($('#oe')) $('#oe').onclick = async () => {
    if (!confirm('End the office day now?')) return;
    fdBusy($('#oe'), 'Saving…'); let pos = {}; try { pos = await fdPos(); } catch (e) {}
    try { const j = await fdApi('office_end', pos, 1); officeDay(j.day); } catch (e) { officeDay(d, e.message); }
  };
}
function absentDay(d) {
  showTab('day'); setBack(null); fdHomeClear();
  app.innerHTML = '<div class="card"><h2>🏠 Absent today</h2><p>Marked at ' + esc(d.start || '') + '. Lakshay and Vidhi have been told.' + (d.flags ? '<br>' + esc(d.flags) : '') + '</p>' +
    '<p class="muted">No receipts today. If this is a mistake, call the office.</p></div>' + histHtml();
}

/* ---------- Morning punch-in from home ---------- */
function morningPunch(msg) {
  showTab('day'); setBack(null);
  const first = (S.me || '').split(' ')[0];
  app.innerHTML = '<div class="card"><h2>Good morning' + (first ? ', ' + esc(first) : '') + '</h2>' + errBox(msg) +
    '<p class="muted">When you leave home for work, punch in here. Your location starts recording from now. · घर से निकलते ही पंच इन करें।</p>' +
    '<button class="gold" id="punch">\uD83C\uDFCD\uFE0F Punch in \u2013 leaving for work</button>' +
    '<div style="height:10px"></div><button class="ghost" id="skip">Start the day directly</button></div>' + histHtml();
  $('#skip').onclick = () => startDay();
  if (FD.gate) { app.insertAdjacentHTML('beforeend', '<button class="ghost" id="tog">← Not a field day</button>'); $('#tog').onclick = () => { FD.field = false; gateScreen(); }; }
  $('#punch').onclick = async () => {
    fdBusy($('#punch'), 'Getting location\u2026');
    let pos; try { pos = await fdPos(); } catch (e) { return morningPunch(e.message); }
    store.set('fd_home_at', Math.round(Date.now() / 1000)); store.set('fd_home_lat', pos.lat); store.set('fd_home_lng', pos.lng);
    gpsStart(); gpsFlush(true);
    startDay();
  };
}

/* ---------- Start day ---------- */
function startDay(msg) {
  const j = FD.st; showTab('day'); setBack(null);
  if (!FD.veh) FD.veh = j.vehicle || 'bike';
  const lc = (j.last_close || {})[FD.veh] || 0;
  const homeBanner = fdHomeAt() ? '<div style="background:#eaf7ee;border:1px solid #bfe3c9;border-radius:10px;padding:8px 12px;margin-bottom:8px;font-size:14px;color:#1d5c33">\uD83D\uDCCD Tracking on since you left home. Pick your beat and enter the opening meter when you reach ' + esc((j.start_places || []).join(' or ') || 'your start place') + '.</div>' : '';
  app.innerHTML = '<div class="card"><h2>Start your day · दिन शुरू करें</h2>' + errBox(msg) + homeBanner +
    '<label>Vehicle</label><div class="seg" id="veh"></div>' +
    '<label>Today\'s beat (pick one or two)</label><div class="chips" id="beats"></div>' +
    '<div id="othbox" class="' + (FD.other ? '' : 'hidden') + '"><input id="oth" placeholder="Where are you going today?" value="' + esc(FD.otherTxt) + '" maxlength="80"></div>' +
    '<div id="meterbox"><label>Opening meter reading *</label><input id="rd" type="number" inputmode="numeric" placeholder="e.g. 45210" value="' + esc(FD.reading) + '">' +
    (lc ? '<div class="muted">Last closing reading: ' + lc + '</div>' : '') + fdCam('mph', 'Photo of the meter', true) + '</div>' +
    '<p class="muted">Start only from ' + esc((j.start_places || []).join(' or ') || 'your start place') + '. Your location is checked.</p>' +
    '<button class="gold" id="go">Start day</button></div>' + (FD.gate && !fdHomeAt() ? '<button class="ghost" id="tog">← Not a field day</button>' : '') + histHtml();
  if ($('#tog')) $('#tog').onclick = () => { FD.field = false; gateScreen(); };
  fdChips($('#veh'), [['bike', 'Bike'], ['car', 'Company car'], ['bus', 'Bus'], ['other', 'Other']], FD.veh, v => { FD.veh = v; FD.reading = $('#rd').value; startDay(); });
  $('#meterbox').classList.toggle('hidden', !(FD.veh === 'bike' || FD.veh === 'car'));
  const bx = $('#beats');
  const drawBeats = () => {
    bx.innerHTML = j.beats.map(b => '<button type="button" data-id="' + b.id + '" class="' + (FD.beats.includes(b.id) ? 'on' : '') + '"><b>' + esc(b.code) + '</b> ' + esc(b.name.replace(/^\S+\s/, '')) + '</button>').join('') +
      '<button type="button" data-id="other" class="' + (FD.other ? 'on' : '') + '">Other / local</button>';
    bx.querySelectorAll('button').forEach(b => b.onclick = () => {
      if (b.dataset.id === 'other') { FD.other = !FD.other; if (FD.other) FD.beats = []; }
      else { const id = +b.dataset.id; FD.other = false; if (FD.beats.includes(id)) FD.beats = FD.beats.filter(x => x !== id); else { FD.beats.push(id); if (FD.beats.length > 2) FD.beats.shift(); } }
      $('#othbox').classList.toggle('hidden', !FD.other); drawBeats();
    });
  };
  drawBeats();
  const show = fdCamWire('mph', b => FD.pic = b); if (show && FD.pic) show(FD.pic);
  $('#go').onclick = async () => {
    FD.reading = ($('#rd') || {}).value || ''; FD.otherTxt = ($('#oth') || {}).value || '';
    const meter = FD.veh === 'bike' || FD.veh === 'car';
    if (!FD.beats.length && !FD.other) return startDay('Pick today\'s beat.');
    if (FD.other && !FD.otherTxt.trim()) return startDay('Write where you are going today.');
    if (meter && !(+FD.reading > 0)) return startDay('Type the opening meter reading.');
    if (meter && !FD.pic) return startDay('Take the photo of the meter.');
    fdBusy($('#go'), 'Checking location…');
    try {
      const pos = await fdPos();
      $('#go').innerHTML = '<span class="spin"></span>Saving…';
      const ph = meter ? await fdPhoto(FD.pic) : {};
      gpsStart();
      await fdApi('start', Object.assign({ key: rnd(32), vehicle: FD.veh, beats: FD.beats.join(','), other: FD.other ? 1 : 0, other_txt: FD.otherTxt, reading: FD.reading || 0, home_at: fdHomeAt() || '', home_lat: store.get('fd_home_lat') || '', home_lng: store.get('fd_home_lng') || '' }, pos, ph), 1);
      FD.pic = ''; FD.reading = ''; FD.gate = false; FD.field = false; dayHome();
    } catch (e) { startDay(e.message); }
  };
}

/* ---------- Day running ---------- */
function visitsHtml(d) {
  if (!d.visits.length) return '';
  return '<div class="card"><h2>Today\'s visits (' + d.visits.length + ')</h2><div class="list">' + d.visits.map(v => '<div class="it"><div><div class="n">' + esc(v.client) + '</div>' +
    '<div class="muted">' + esc(v.in) + (v.out ? ' – ' + esc(v.out) : ' · at the shop now') + '</div>' +
    (v.outcome ? '<span class="pill ' + (v.outcome === 'paid' ? 'ok' : (v.outcome === 'not_met' || v.outcome === 'no_order' ? 'warn' : '')) + '">' + esc(v.outcome_txt) + (v.detail ? ' · ' + esc(v.detail) : '') + '</span>' : '') +
    '</div><div class="bal">' + (v.amount ? '<b>' + inr(v.amount) + '</b>' : '') + (v.pdate ? '<div class="muted">' + esc(v.pdate) + '</div>' : '') + '</div></div>').join('') + '</div></div>';
}

function dayRunning(d) {
  const open = d.visits.find(v => !v.out);
  app.innerHTML = '<div class="card"><div class="top-sum"><div><div class="muted">Day running since ' + esc(d.start) + (d.start_place ? ' · ' + esc(d.start_place) : '') + '</div>' +
    '<div style="font-weight:700">' + esc(d.beat) + '</div><div class="muted">' + esc(d.vehicle_txt) + (d.start_reading ? ' · opening meter ' + d.start_reading : '') + '</div></div></div>' +
    '<div class="sum2" style="margin-top:8px"><div>Visits</div><div class="v">' + d.visits.length + '</div><div>Collected</div><div class="v">' + inr(d.collected) + '</div>' +
    (d.diesel ? '<div>Diesel today</div><div class="v">' + inr(d.diesel) + '</div>' : '') + '</div>' + gpsBox() + '</div>' +
    (open ? '<div class="card" style="border:2px solid var(--gold)"><div class="muted">At the shop since ' + esc(open.in) + '</div><div style="font-weight:700;font-size:18px">' + esc(open.client) + '</div>' +
      '<div style="height:10px"></div><button class="gold" id="out">Check out · what happened?</button><div style="height:8px"></div><button class="ghost" id="cx">Wrong shop – cancel this visit</button></div>'
      : '<div class="card"><button class="gold" id="vis">+ Check in at a shop · दुकान पर पहुँचे</button></div>') +
    visitsHtml(d) +
    '<div class="card"><button class="ghost" id="addr">+ Add route · client from another area called</button><div style="height:8px"></div><div class="row">' + (d.vehicle === 'car' ? '<button class="ghost" id="fuel">⛽ Diesel</button>' : '') + '<button class="pri" id="end">End day</button></div></div>';
  if (open) {
    $('#out').onclick = () => visitOut(open, d);
    $('#cx').onclick = async () => { if (!confirm('Cancel the visit at ' + open.client + '?')) return; try { await fdApi('visit_cancel', { visit: open.id }); } catch (e) {} dayHome(); };
  } else $('#vis').onclick = () => pickShop(d);
  if ($('#fuel')) $('#fuel').onclick = () => fuelStep(d);
  gpsWire();
  $('#addr').onclick = () => addRoute(d);
  $('#end').onclick = () => endDay(d);
}

/* 21 Dec 2026 (Lakshay): add one more route during the day (max 3). Lakshay and Vidhi get a WhatsApp. */
function addRoute(d, msg) {
  hideTabs(); setBack(dayHome); $('#ttl').textContent = 'Add route';
  const left = ((FD.st && FD.st.beats) || []).filter(b => !d.beat_ids.includes(b.id));
  let pick = 0;
  app.innerHTML = '<div class="card"><h2>Add a route for today</h2>' + errBox(msg) +
    '<p class="muted" style="margin-top:0">Use this only when a client from another area calls you. Cash / cheque from those shops will then be allowed (at the shop). Lakshay and Vidhi are informed. · दूसरे एरिया से क्लाइंट का फ़ोन आए तभी रूट जोड़ें।</p>' +
    '<div class="chips" id="rb">' + left.map(b => '<button type="button" data-id="' + b.id + '"><b>' + esc(b.code) + '</b> ' + esc(b.name.replace(/^\S+\s/, '')) + '</button>').join('') + '</div>' +
    '<label>Why? (which client called) *</label><input id="why" maxlength="150" placeholder="e.g. Shop name called for payment">' +
    '<div style="height:12px"></div><button class="gold" id="ok">Add route</button><div style="height:8px"></div><button class="ghost" id="bk">Back</button></div>';
  $('#rb').querySelectorAll('button').forEach(b => b.onclick = () => { pick = +b.dataset.id; $('#rb').querySelectorAll('button').forEach(x => x.classList.toggle('on', x === b)); });
  $('#bk').onclick = dayHome;
  $('#ok').onclick = async () => {
    const why = $('#why').value.trim();
    if (!pick) return addRoute(d, 'Pick the route.');
    if (why.length < 3) return addRoute(d, 'Write which client called.');
    fdBusy($('#ok'), 'Saving…');
    try { await fdApi('add_beat', { beat: pick, reason: why }, 1); dayHome(); } catch (e) { addRoute(d, e.message); }
  };
}

/* ---------- Check in: pick a shop (beat shops first) ---------- */
function pickShop(d) {
  hideTabs(); setBack(dayHome); $('#ttl').textContent = 'Check in';
  app.innerHTML = '<div class="card"><h2>Which shop?</h2><input id="q" placeholder="Search any of your clients" autocomplete="off"><div id="res" style="margin-top:6px"></div></div><button class="ghost" id="back">Back</button>';
  $('#back').onclick = dayHome;
  let timer = 0, seq = 0;
  const run = async () => {
    const my = ++seq, q = $('#q').value.trim();
    $('#res').innerHTML = '<p class="muted"><span class="spin"></span>Loading…</p>';
    try {
      const j = await fdApi('clients', { q, beats: d.beat_ids.join(',') });
      if (my !== seq) return;
      if (!j.clients.length) { $('#res').innerHTML = '<p class="muted">No client found. New clients are added by the office.</p>'; return; }
      let lastCity = null;
      $('#res').innerHTML = (!q ? '<p class="muted">Shops on today\'s beat. Search to find any other client.</p>' : '') + j.clients.map((c, i) => {
        let h = '';
        if (!q && c.city !== lastCity && !c.done) { h += '<div class="muted" style="margin-top:8px;font-weight:600">' + esc(c.city || 'No city') + '</div>'; lastCity = c.city; }
        return h + '<div class="cl" data-i="' + i + '" style="' + (c.done ? 'opacity:.5' : '') + '"><div><b>' + esc(c.name) + '</b><div class="muted">' + esc(c.city) + (c.done ? ' · visited today' : '') + '</div></div>' +
          '<div class="bal">' + (c.balance > 0 ? '<span class="muted">Due</span><br><b>' + inr(c.balance) + '</b>' : '') + '</div></div>';
      }).join('');
      app.querySelectorAll('.cl').forEach(el => el.onclick = () => checkIn(d, j.clients[+el.dataset.i], el));
    } catch (e) { if (my === seq) $('#res').innerHTML = errBox(e.message); }
  };
  $('#q').oninput = () => { clearTimeout(timer); timer = setTimeout(run, 350); };
  run();
}

async function checkIn(d, c, el) {
  el.innerHTML = '<div><span class="spin"></span>Checking in at ' + esc(c.name) + '…</div>';
  try {
    const pos = await fdPos();
    const j = await fdApi('visit_in', Object.assign({ partner: c.id, key: rnd(32) }, pos), 1);
    visitOut(j.visit, d);
  } catch (e) { alert(e.message); pickShop(d); }
}

/* ---------- Check out: outcome from buttons ---------- */
const OUTS = [['paid', '💰 Payment received', 'पेमेंट मिली'], ['promise', '🤝 Promise to pay', 'पेमेंट का वादा'], ['cheque', '🧾 Cheque ready – collect', 'चेक लेना है'],
  ['order', '📦 Order', 'ऑर्डर'], ['no_order', '✖ No order', 'ऑर्डर नहीं'], ['not_met', '🚪 Not met', 'मुलाकात नहीं']];
const DETAILS = {
  order: ['Order taken', 'Order next week', 'Order after checking stock', 'Call when vehicle comes'],
  no_order: ['No need now', 'Rate difference', 'Buying from someone else', 'Stock is full'],
  not_met: ['Shop closed', 'Owner on site', 'Out of station', 'Gone to village', 'Phone off / not picking']
};
function visitOut(v, d, msg) {
  hideTabs(); setBack(dayHome); $('#ttl').textContent = 'Check out';
  const V = FD.visit = FD.visit && FD.visit.id === v.id ? FD.visit : { id: v.id, client: v.client, pid: v.pid, oc: '', detail: '', mode: 'Cash', amount: '', pdate: '', pmode: 'UPI', note: '', pic: '' };
  app.innerHTML = '<div class="card"><div class="muted">At</div><div style="font-weight:700;font-size:18px">' + esc(V.client) + '</div></div>' +
    '<div class="card"><h2>What happened? · क्या हुआ?</h2>' + errBox(msg) + '<div class="outs">' +
    OUTS.map(o => '<button type="button" data-o="' + o[0] + '" class="' + (V.oc === o[0] ? 'on' : '') + '">' + o[1] + '<small>' + o[2] + '</small></button>').join('') + '</div><div id="sub"></div></div>' +
    '<div class="card">' + fdCam('cph', 'Counter photo', false) + '<label>Comment (optional)</label><input id="note" maxlength="200" value="' + esc(V.note) + '">' +
    '<div style="height:12px"></div><button class="gold" id="save">Save</button></div>';
  app.querySelectorAll('.outs button').forEach(b => b.onclick = () => { V.oc = b.dataset.o; V.detail = ''; visitOut(v, d); });
  const sub = $('#sub'); const today = new Date();
  const addDays = n => { const x = new Date(today); x.setDate(x.getDate() + n); return fdYmd(x); };
  if (V.oc === 'paid') {
    sub.innerHTML = '<label>Mode</label><div class="seg" id="pm"></div><label>Amount received (₹)</label><input id="amt" type="number" inputmode="decimal" value="' + esc(V.amount) + '">' +
      '<p class="muted">After saving, the receipt screen opens for this client (signature / UPI screenshot).</p>';
    fdChips($('#pm'), [['Cash', 'Cash'], ['UPI', 'UPI'], ['Cheque', 'Cheque'], ['Mixed', 'Cash + UPI']], V.mode, x => V.mode = x);
    $('#save').textContent = 'Save and cut receipt';
  } else if (V.oc === 'promise' || V.oc === 'cheque') {
    sub.innerHTML = '<label>' + (V.oc === 'cheque' ? 'When to collect the cheque' : 'When will they pay') + '</label><div class="seg" id="pw"></div><input id="pd" type="date" class="' + (V.pdate && !['', addDays(0), addDays(1), addDays(2), addDays(7)].includes(V.pdate) ? '' : 'hidden') + '" value="' + esc(V.pdate) + '">' +
      (V.oc === 'promise' ? '<label>How</label><div class="seg" id="ph"></div>' : '') + '<label>Amount (optional)</label><input id="amt" type="number" inputmode="decimal" value="' + esc(V.amount) + '">';
    const opts = V.oc === 'cheque' ? [[addDays(0), 'Today'], [addDays(1), 'Tomorrow'], ['pick', 'Pick date']] : [[addDays(0), 'This evening'], [addDays(1), 'Tomorrow'], [addDays(2), 'Day after'], [addDays(7), 'Next week'], ['pick', 'Pick date']];
    const labels = { [addDays(0)]: V.oc === 'cheque' ? 'Today' : 'This evening', [addDays(1)]: 'Tomorrow', [addDays(2)]: 'Day after', [addDays(7)]: 'Next week' };
    fdChips($('#pw'), opts, V.pdate && labels[V.pdate] ? V.pdate : (V.pdate ? 'pick' : ''), x => { if (x === 'pick') { $('#pd').classList.remove('hidden'); V.pdate = $('#pd').value; V.detail = ''; } else { $('#pd').classList.add('hidden'); V.pdate = x; V.detail = labels[x] || ''; } });
    $('#pd').onchange = () => { V.pdate = $('#pd').value; V.detail = 'On ' + V.pdate.split('-').reverse().join('-'); };
    if (V.oc === 'promise') fdChips($('#ph'), [['UPI', 'UPI'], ['NEFT', 'NEFT'], ['Cheque', 'Cheque'], ['Cash', 'Cash']], V.pmode, x => V.pmode = x);
  } else if (DETAILS[V.oc]) {
    sub.innerHTML = '<label>Detail</label><div class="seg wrap" id="dt"></div>';
    fdChips($('#dt'), DETAILS[V.oc].map(x => [x, x]), V.detail, x => V.detail = x);
  }
  const show = fdCamWire('cph', b => V.pic = b); if (show && V.pic) show(V.pic);
  $('#save').onclick = async () => {
    V.note = $('#note').value; if ($('#amt')) V.amount = $('#amt').value;
    if (!V.oc) return visitOut(v, d, 'Pick what happened at the shop.');
    if (V.oc === 'paid' && !(+V.amount > 0)) return visitOut(v, d, 'Enter the amount received.');
    if ((V.oc === 'promise' || V.oc === 'cheque') && !V.pdate) return visitOut(v, d, 'Pick the date.');
    if (DETAILS[V.oc] && !V.detail) return visitOut(v, d, 'Pick the detail.');
    fdBusy($('#save'), 'Saving…');
    let pos = {}; try { pos = await fdPos(); } catch (e) {}
    try {
      const ph = await fdPhoto(V.pic);
      const p = Object.assign({ visit: V.id, outcome: V.oc, detail: V.oc === 'paid' ? V.mode : V.detail, note: V.note, amount: V.amount || 0, mode: V.mode, pdate: V.pdate, pmode: V.oc === 'promise' ? V.pmode : (V.oc === 'cheque' ? 'Cheque' : '') }, pos, ph);
      await fdApi('visit_out', p, 1);
      FD.visit = null;
      if (V.oc === 'paid') { // straight into the receipt for this client
        // Lakshay 17 Dec 2026: a receipt already cut for this client since check-in is not made again
        let made = [];
        try { const m = await api('mine', {}, 2); made = (m.receipts || []).filter(r => r.client === V.client && r.state !== 'cancelled' && fdSince(r.when, v.in)); } catch (e) {}
        if (made.length) return fdAlreadyMade(made, V);
        S.client = { id: V.pid, name: V.client, city: '', balance: 0 }; S.mode = V.mode === 'UPI' ? 'upi' : (V.mode === 'Cheque' ? 'cheque' : 'cash');
        S.amount = V.amount; S.photo = ''; S.shot = ''; S.extra = null; S.key = rnd(32); S.fromVisit = true; getGeo(); $('#ttl').textContent = 'Receipt'; return amountStep();
      }
      dayHome();
    } catch (e) { visitOut(v, d, e.message); }
  };
}

// receipt time "dd-mm-yyyy hh:mm AM" is today and not earlier than 2 hours before check-in ("hh:mm AM")
function fdMin(t) { const m = /(\d{1,2}):(\d{2})\s*([AP]M)/i.exec(t || ''); if (!m) return -1; let h = (+m[1]) % 12; if (/p/i.test(m[3])) h += 12; return h * 60 + (+m[2]); }
function fdSince(when, inTime) {
  const d = new Date(), today = String(d.getDate()).padStart(2, '0') + '-' + String(d.getMonth() + 1).padStart(2, '0') + '-' + d.getFullYear();
  if (String(when || '').slice(0, 10) !== today) return false;
  const a = fdMin(when), b = fdMin(inTime);
  return b < 0 || a >= b - 120;
}
function fdAlreadyMade(made, V) {
  hideTabs(); setBack(dayHome); $('#ttl').textContent = 'Receipt';
  const tot = made.reduce((t, r) => t + (+r.amount || 0), 0);
  app.innerHTML = '<div class="card"><h2>Receipt already made · रसीद पहले ही बन चुकी है</h2>' +
    '<p class="muted">For <b>' + esc(V.client) + '</b> you have already made:</p>' +
    made.map(r => '<div style="display:flex;justify-content:space-between;gap:8px;padding:6px 0;border-bottom:1px solid #eee"><span>' + esc(r.no) + ' · ' + esc(r.mode) + '</span><b>' + esc(r.amount_txt) + '</b></div>').join('') +
    '<p style="margin-top:10px">Do <b>not</b> make it again. Only make another receipt if the client gave you <b>another, separate payment</b>.<br>दोबारा रसीद मत बनाओ। सिर्फ अलग से दूसरी पेमेंट मिली हो तो ही नई रसीद बनाओ।</p>' +
    '<button class="gold" id="ok">OK, already made · ठीक है</button><div style="height:10px"></div>' +
    '<button class="ghost" id="more">Another payment – new receipt · दूसरी पेमेंट</button></div>';
  $('#ok').onclick = dayHome;
  $('#more').onclick = () => {
    if (!confirm('Make ANOTHER receipt for ' + V.client + '? Already made: ' + made.length + ' receipt(s), total Rs ' + tot + '.')) return;
    S.client = { id: V.pid, name: V.client, city: '', balance: 0 }; S.mode = V.mode === 'UPI' ? 'upi' : (V.mode === 'Cheque' ? 'cheque' : 'cash');
    S.amount = ''; S.photo = ''; S.shot = ''; S.extra = null; S.key = rnd(32); S.fromVisit = true; getGeo(); $('#ttl').textContent = 'Receipt'; amountStep();
  };
}

/* ---------- Diesel fill (company car) ---------- */
function fuelStep(d, msg) {
  hideTabs(); setBack(dayHome); $('#ttl').textContent = 'Diesel';
  const F = FD.fuel = FD.fuel || { amount: '', litres: '', reading: '', pump: '', pic: '' };
  app.innerHTML = '<div class="card"><h2>⛽ Diesel filled</h2>' + errBox(msg) +
    '<label>Amount (₹) *</label><input id="fa" type="number" inputmode="decimal" value="' + esc(F.amount) + '">' +
    '<label>Litres *</label><input id="fl" type="number" inputmode="decimal" step="0.01" value="' + esc(F.litres) + '">' +
    '<label>Meter reading now *</label><input id="fr" type="number" inputmode="numeric" value="' + esc(F.reading) + '">' +
    '<label>Pump (optional)</label><input id="fp" maxlength="60" value="' + esc(F.pump) + '">' + fdCam('fph', 'Photo of the pump slip', true) +
    '<div style="height:12px"></div><button class="gold" id="save">Save diesel</button></div><button class="ghost" id="back">Back</button>';
  $('#back').onclick = dayHome;
  const show = fdCamWire('fph', b => F.pic = b); if (show && F.pic) show(F.pic);
  $('#save').onclick = async () => {
    F.amount = $('#fa').value; F.litres = $('#fl').value; F.reading = $('#fr').value; F.pump = $('#fp').value;
    if (!(+F.amount > 0) || !(+F.litres > 0) || !(+F.reading > 0)) return fuelStep(d, 'Enter amount, litres and the meter reading.');
    if (!F.pic) return fuelStep(d, 'Take the photo of the pump slip.');
    fdBusy($('#save'), 'Saving…');
    let pos = {}; try { pos = await fdPos(); } catch (e) {}
    try {
      const ph = await fdPhoto(F.pic);
      const j = await fdApi('fuel', Object.assign({ key: rnd(32), amount: F.amount, litres: F.litres, reading: F.reading, pump: F.pump }, pos, ph), 1);
      FD.fuel = null;
      if (j.kmpl) alert('Saved. Since the last fill: ' + j.kmpl + ' km per litre.');
      dayHome();
    } catch (e) { fuelStep(d, e.message); }
  };
}

/* ---------- End day ---------- */
function endDay(d, msg) {
  hideTabs(); setBack(dayHome); $('#ttl').textContent = 'End day';
  const E = FD.end = FD.end || { reading: '', pic: '', food: '', auto: '', bus: '', tk: '', hotel: '', hb: '', other: '', othNote: '' };
  const meter = d.vehicle === 'bike' || d.vehicle === 'car', bus = d.vehicle === 'bus' || d.vehicle === 'other';
  const rate = (FD.st && FD.st.rate) || 3;
  app.innerHTML = '<div class="card"><h2>End your day · दिन समाप्त करें</h2>' + errBox(msg) +
    (meter ? '<label>Closing meter reading *</label><input id="rd" type="number" inputmode="numeric" value="' + esc(E.reading) + '"><div class="muted" id="kmv">Opening was ' + d.start_reading + '</div>' + fdCam('eph', 'Photo of the meter', true) : '') +
    '</div><div class="card"><h2>Today\'s expenses</h2>' +
    '<label>Food (₹) – what you actually spent</label><input id="food" type="number" inputmode="decimal" value="' + esc(E.food) + '" placeholder="0">' +
    (bus ? '<label>Bus / train / cab fare (₹)</label><input id="bus" type="number" inputmode="decimal" value="' + esc(E.bus) + '" placeholder="0">' + fdCam('tph', 'Ticket photo', false) : '') +
    '<label>Auto (₹)</label><input id="auto" type="number" inputmode="decimal" value="' + esc(E.auto) + '" placeholder="0">' +
    '<label>Hotel (₹)</label><input id="hotel" type="number" inputmode="decimal" value="' + esc(E.hotel) + '" placeholder="0"><div id="hbx" class="' + (+E.hotel > 0 ? '' : 'hidden') + '">' + fdCam('hph', 'Hotel bill photo', false) + '</div>' +
    '<label>Other (₹)</label><input id="oth" type="number" inputmode="decimal" value="' + esc(E.other) + '" placeholder="0"><input id="othn" placeholder="What was it for?" maxlength="100" value="' + esc(E.othNote) + '" style="margin-top:6px">' +
    '<div class="sum2" style="margin-top:12px" id="tot"></div>' +
    (d.vehicle === 'car' ? '<p class="muted">Company car: diesel is paid at actual from your diesel entries.</p>' : '') +
    '<div style="height:12px"></div><button class="pri" id="go">End day</button></div>';
  const calc = () => {
    E.reading = ($('#rd') || {}).value || ''; E.food = $('#food').value; E.auto = $('#auto').value; E.hotel = $('#hotel').value; E.other = $('#oth').value; E.othNote = $('#othn').value;
    if ($('#bus')) E.bus = $('#bus').value;
    const km = meter && +E.reading > 0 ? Math.max(0, +E.reading - d.start_reading) : 0;
    const kmAmt = d.vehicle === 'bike' ? km * rate : 0;
    const tot = kmAmt + (+E.food || 0) + (+E.auto || 0) + (+E.hotel || 0) + (+E.other || 0) + (bus ? (+E.bus || 0) : 0);
    if ($('#kmv')) $('#kmv').textContent = 'Opening was ' + d.start_reading + (km ? ' · today ' + km + ' km' : '');
    $('#hbx').classList.toggle('hidden', !(+E.hotel > 0));
    $('#tot').innerHTML = (d.vehicle === 'bike' ? '<div>Bike ' + km + ' km × ₹' + rate + '</div><div class="v">' + inr(kmAmt) + '</div>' : '') + '<div><b>Total</b></div><div class="v"><b>' + inr(tot) + '</b></div>';
  };
  app.querySelectorAll('input[type=number],#othn').forEach(i => i.oninput = calc); calc();
  const s1 = fdCamWire('eph', b => E.pic = b); if (s1 && E.pic) s1(E.pic);
  const s2 = fdCamWire('tph', b => E.tk = b); if (s2 && E.tk) s2(E.tk);
  const s3 = fdCamWire('hph', b => E.hb = b); if (s3 && E.hb) s3(E.hb);
  $('#go').onclick = async () => {
    calc();
    if (meter && !(+E.reading > 0)) return endDay(d, 'Type the closing meter reading.');
    if (meter && +E.reading < d.start_reading) return endDay(d, 'Closing reading is less than the opening reading (' + d.start_reading + ').');
    if (meter && !E.pic) return endDay(d, 'Take the photo of the meter.');
    if (+E.other > 0 && !E.othNote.trim()) return endDay(d, 'Write what the other expense was for.');
    fdBusy($('#go'), 'Checking location…');
    try {
      const pos = await fdPos();
      $('#go').innerHTML = '<span class="spin"></span>Saving…';
      const p = Object.assign({ reading: E.reading || 0, food: E.food || 0, auto: E.auto || 0, bus: E.bus || 0, hotel: E.hotel || 0, other: E.other || 0, other_note: E.othNote }, pos);
      if (E.pic) Object.assign(p, await fdPhoto(E.pic));
      if (E.hb) { const u = await upload(E.hb); p.hb_t = u.t; p.hb_n = u.n; }
      if (E.tk) { const u = await upload(E.tk); p.tk_t = u.t; p.tk_n = u.n; }
      await gpsFlush(true);
      await fdApi('end', p, 1);
      gpsStop(); fdHomeClear(); FD.end = null; dayHome();
    } catch (e) { endDay(d, e.message); }
  };
}
