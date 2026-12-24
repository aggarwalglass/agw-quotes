/* AGW shared attendance + auto-location module. Each app calls AGW_attendInit(deviceToken, appName)
   once its phone is approved. It (1) silently logs the GPS on open (ping), and (2) shows a Duty bar:
   Start duty / End duty -> marks hr.attendance, but ONLY within the showroom geofence.
   Owner sets the showroom point once: tap the "Duty" label 5x -> enter PIN -> captures current GPS. */
(function () {
  var API = 'https://aggarwal-glass.sh-spectre.com/website/action/agw-attend-api';
  function pos(timeout) {
    timeout = timeout || 12000;
    return new Promise(function (res) {
      if (!navigator.geolocation) return res(null);
      var done = false;
      function ok(p) { if (done) return; done = true; res({ lat: p.coords.latitude, lng: p.coords.longitude, acc: Math.round(p.coords.accuracy) }); }
      navigator.geolocation.getCurrentPosition(ok, function () { if (!done) { done = true; res(null); } }, { enableHighAccuracy: true, timeout: timeout, maximumAge: 0 });
      setTimeout(function () { if (!done) { done = true; res(null); } }, timeout + 500);
    });
  }
  function call(op, params) {
    var u = new URL(API); u.searchParams.set('op', op);
    for (var k in params) { if (params[k] !== undefined && params[k] !== null && params[k] !== '') u.searchParams.set(k, params[k]); }
    return fetch(u.toString(), { cache: 'no-store' }).then(function (r) { return r.json(); }).catch(function () { return { ok: false }; });
  }
  function toast(m) {
    var t = document.createElement('div');
    t.textContent = m;
    t.style.cssText = 'position:fixed;left:50%;bottom:92px;transform:translateX(-50%);background:#111;color:#fff;padding:11px 16px;border-radius:12px;font-size:14px;z-index:9999;max-width:88%;text-align:center;box-shadow:0 6px 20px rgba(0,0,0,.3)';
    document.body.appendChild(t); setTimeout(function () { t.remove(); }, 3200);
  }
  var TOK = '', APP = '', tapCount = 0;

  function bar() { return document.getElementById('agw-duty'); }
  function renderBar(st) {
    var el = bar();
    if (!el) {
      el = document.createElement('div');
      el.id = 'agw-duty';
      el.style.cssText = 'position:sticky;top:0;z-index:40;display:flex;align-items:center;gap:10px;background:#0f172a;color:#fff;padding:8px 12px;font-size:13px;font-weight:600';
      var hd = document.querySelector('.hd');
      if (hd && hd.parentNode) hd.parentNode.insertBefore(el, hd.nextSibling); else document.body.insertBefore(el, document.body.firstChild);
    }
    var inLbl = (st && st.checked_in) ? ('On duty since ' + (st.since || '')) : 'Not on duty';
    var btn = (st && st.checked_in) ? '<button id="agw-out" style="background:#dc2626;color:#fff;border:0;border-radius:9px;padding:8px 12px;font-size:13px;font-weight:700">End duty</button>'
                                    : '<button id="agw-in" style="background:#16a34a;color:#fff;border:0;border-radius:9px;padding:8px 12px;font-size:13px;font-weight:700">Start duty</button>';
    var fon = localStorage.getItem('agw_field_on') === '1';
    var fbtn = (APP === 'sales') ? (fon
      ? '<button id="agw-fend" style="background:#b45309;color:#fff;border:0;border-radius:9px;padding:8px 10px;font-size:12px;font-weight:700;margin-left:6px">End visit</button>'
      : '<button id="agw-fstart" style="background:#2563eb;color:#fff;border:0;border-radius:9px;padding:8px 10px;font-size:12px;font-weight:700;margin-left:6px">Start visit</button>') : '';
    el.innerHTML = '<span id="agw-lbl" style="flex:1">🕒 ' + inLbl + (fon ? ' · on field visit' : '') + '</span>' + btn + fbtn;
    var lbl = document.getElementById('agw-lbl');
    lbl.onclick = function () { tapCount++; if (tapCount >= 5) { tapCount = 0; setShowroom(); } setTimeout(function () { tapCount = 0; }, 3000); };
    var bi = document.getElementById('agw-in'); if (bi) bi.onclick = function () { punch('in'); };
    var bo = document.getElementById('agw-out'); if (bo) bo.onclick = function () { punch('out'); };
    var fs = document.getElementById('agw-fstart'); if (fs) fs.onclick = startField;
    var fe = document.getElementById('agw-fend'); if (fe) fe.onclick = endField;
  }
  async function refresh() { var s = await call('status', { d: TOK }); if (s && s.ok) renderBar(s); }
  async function punch(dir) {
    var b = document.getElementById(dir === 'out' ? 'agw-out' : 'agw-in');
    if (b) { b.disabled = true; b.textContent = '…'; }
    var p = await pos(12000);
    var r = await call('punch', { d: TOK, dir: dir, app: APP, lat: p ? p.lat : '', lng: p ? p.lng : '', acc: p ? p.acc : '' });
    if (r && r.ok && r.marked) toast(dir === 'out' ? 'Duty ended ✓' : 'Attendance marked ✓');
    else if (r && r.already) toast(r.error || 'Already on duty');
    else toast((r && r.error) || 'Could not mark attendance');
    refresh();
  }
  async function setShowroom() {
    var pin = window.prompt('Owner PIN to set the showroom location:');
    if (!pin) return;
    toast('Reading showroom location…');
    var p = await pos(15000);
    if (!p) { toast('Location off — enable GPS at the showroom'); return; }
    var r = await call('set_showroom', { d: TOK, pin: pin, lat: p.lat, lng: p.lng });
    if (r && r.ok) toast('Showroom location set ✓'); else toast((r && r.error) || 'Could not set');
  }
  function startFieldTimer() {
    if (window.__agw_field_iv) return;
    window.__agw_field_iv = setInterval(function () {
      pos(12000).then(function (p) { if (p) call('ping', { d: TOK, lat: p.lat, lng: p.lng, acc: p.acc, app: APP, kind: 'field-track' }); });
    }, 180000);
  }
  function startField() {
    localStorage.setItem('agw_field_on', '1');
    pos(12000).then(function (p) { if (p) call('ping', { d: TOK, lat: p.lat, lng: p.lng, acc: p.acc, app: APP, kind: 'field-start' }); });
    startFieldTimer(); toast('Field visit started — location on'); refresh();
  }
  function endField() {
    localStorage.removeItem('agw_field_on');
    if (window.__agw_field_iv) { clearInterval(window.__agw_field_iv); window.__agw_field_iv = null; }
    pos(12000).then(function (p) { if (p) call('ping', { d: TOK, lat: p.lat, lng: p.lng, acc: p.acc, app: APP, kind: 'field-end' }); });
    toast('Field visit ended'); refresh();
  }
  window.AGW_attendInit = async function (token, appName) {
    if (!token || window.__agw_attend_done) return;
    window.__agw_attend_done = true;
    TOK = token; APP = appName || '';
    pos(10000).then(function (p) { if (p) call('ping', { d: TOK, lat: p.lat, lng: p.lng, acc: p.acc, app: APP }); });
    refresh();
    if (APP === 'sales' && localStorage.getItem('agw_field_on') === '1') startFieldTimer();
  };
})();
