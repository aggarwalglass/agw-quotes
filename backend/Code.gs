/**
 * AGW Quote Maker - server (Google Apps Script, bound to the "AGW Quote Maker Data" Google Sheet).
 * Every request is checked here: mobile number + PIN, then an approved device. Nothing is sent to an
 * unapproved device. Deploy: Deploy > New deployment > Web app > Execute as: Me > Who has access: Anyone.
 */
var SH = { DATA: 'Data', STAFF: 'Staff', DEVICES: 'Devices', REG: 'Quote register' };
var HEAD = {
  Data: ['Collection', 'ID', 'Updated (ms)', 'By', 'Deleted', 'JSON'],
  Staff: ['ID', 'Name', 'Mobile', 'PIN (hashed)', 'Role', 'Active', 'Created'],
  Devices: ['Device code', 'Staff ID', 'Name', 'Device', 'Status', 'Requested', 'Approved'],
  'Quote register': ['Quote no.', 'Date', 'Client', 'Client phone', 'Grand total', 'Status', 'Salesperson', 'Updated', 'ID']
};
var ADMIN_ONLY = ['blandox', 'glass', 'colours', 'catalog', 'settings', 'products'];
var CHUNK = 45000;           // a Sheets cell holds 50,000 characters; long JSON spreads across cells
var TOKEN_DAYS = 60;

function doGet() { return out_({ ok: true, app: 'AGW Quote Maker' }); }

function doPost(e) {
  var req;
  try { req = JSON.parse(e.postData.contents); } catch (x) { return out_({ error: 'Bad request' }); }
  try { return out_(handle_(req)); }
  catch (err) { return out_({ error: String(err && err.message || err) }); }
}

function out_(o) { return ContentService.createTextOutput(JSON.stringify(o)).setMimeType(ContentService.MimeType.JSON); }

/* ---------------- sheets ---------------- */
function book_() {
  var id = PropertiesService.getScriptProperties().getProperty('SHEET_ID') || '172uu1L1HxpB7rY1k6jvgppc47ZMoY5nmKHgwuOhVvs4';
  return id ? SpreadsheetApp.openById(id) : SpreadsheetApp.getActiveSpreadsheet();
}
function sheet_(name) {
  var b = book_(), s = b.getSheetByName(name);
  if (!s) {
    s = b.insertSheet(name); s.getRange(1, 1, 1, HEAD[name].length).setValues([HEAD[name]]).setFontWeight('bold'); s.setFrozenRows(1);
    if (name === SH.DATA) { s.getRange('A:B').setNumberFormat('@'); s.getRange('D:Z').setNumberFormat('@'); }
    if (name === SH.STAFF || name === SH.DEVICES) s.getRange('A:D').setNumberFormat('@');
  }
  return s;
}
function rows_(name) {
  var s = sheet_(name), n = s.getLastRow();
  if (n < 2) return [];
  var w = Math.max(s.getLastColumn(), HEAD[name].length);
  return s.getRange(2, 1, n - 1, w).getValues().map(function (r, i) { r._row = i + 2; return r; });
}
function secret_() {
  var p = PropertiesService.getScriptProperties(), s = p.getProperty('SECRET');
  if (!s) { s = Utilities.getUuid() + Utilities.getUuid(); p.setProperty('SECRET', s); }
  return s;
}
function hex_(bytes) { return bytes.map(function (b) { return ('0' + (b & 255).toString(16)).slice(-2); }).join(''); }
function sha_(t) { return hex_(Utilities.computeDigest(Utilities.DigestAlgorithm.SHA_256, t, Utilities.Charset.UTF_8)); }
function hmac_(t) { return hex_(Utilities.computeHmacSha256Signature(t, secret_())); }
function phone_(p) { var d = String(p || '').replace(/\D/g, ''); return d.slice(-10); }
function pinHash_(staffId, pin) { return sha_(staffId + ':' + String(pin) + ':' + secret_()); }
function now_() { return Date.now(); }
function esc_(c) { return typeof c === 'string' && /^[=+\-@']/.test(c) ? "'" + c : c; }

function staffList_() {
  return rows_(SH.STAFF).map(function (r) {
    return { id: String(r[0]), name: String(r[1]), phone: phone_(r[2]), pinHash: String(r[3] || ''), role: String(r[4] || 'sales'), active: r[5] !== false && String(r[5]).toUpperCase() !== 'FALSE' && String(r[5]).toUpperCase() !== 'NO', _row: r._row };
  }).filter(function (s) { return s.id; });
}
function deviceList_() {
  return rows_(SH.DEVICES).map(function (r) {
    return { hash: String(r[0]), staffId: String(r[1]), name: String(r[2]), label: String(r[3]), status: String(r[4] || 'pending'), requestedAt: r[5] ? new Date(r[5]).toISOString() : '', approvedAt: r[6] ? new Date(r[6]).toISOString() : '', _row: r._row };
  }).filter(function (d) { return d.hash; });
}
function stamp_() { return Utilities.formatDate(new Date(), 'Asia/Kolkata', 'yyyy-MM-dd HH:mm'); }

/* ---------------- auth ---------------- */
function makeToken_(staffId, hash) {
  var exp = now_() + TOKEN_DAYS * 864e5, body = staffId + '|' + hash + '|' + exp;
  return Utilities.base64EncodeWebSafe(body) + '.' + hmac_(body);
}
function auth_(req) {
  var t = String(req.token || '').split('.');
  if (t.length !== 2) throw new Error('LOGIN');
  var body = Utilities.newBlob(Utilities.base64DecodeWebSafe(t[0])).getDataAsString();
  if (hmac_(body) !== t[1]) throw new Error('LOGIN');
  var p = body.split('|');
  if (+p[2] < now_() || p[1] !== String(req.device || '')) throw new Error('LOGIN');
  var st = staffList_().filter(function (s) { return s.id === p[0] && s.active; })[0];
  if (!st) throw new Error('LOGIN');
  var dev = deviceList_().filter(function (d) { return d.hash === p[1] && d.staffId === st.id; })[0];
  if (!dev || dev.status !== 'approved') throw new Error('LOGIN');
  return { staff: st, isAdmin: st.role === 'admin', device: dev };
}

function login_(req) {
  var ph = phone_(req.phone), pin = String(req.pin || ''), hash = String(req.device || '');
  if (ph.length !== 10 || !/^\d{4,6}$/.test(pin) || !/^[0-9a-f]{64}$/.test(hash)) throw new Error('Enter your 10-digit mobile number and PIN.');
  var cache = CacheService.getScriptCache(), key = 'fail:' + ph, fails = +(cache.get(key) || 0);
  if (fails >= 5) throw new Error('Too many wrong PINs. Try again after 15 minutes.');
  var lock = LockService.getScriptLock(); lock.waitLock(20000);
  try {
    var st = staffList_().filter(function (s) { return s.phone === ph && s.active; })[0];
    if (st && !st.pinHash) throw new Error('Your PIN has not been set yet. Ask the owner for your PIN.');
    if (!st || st.pinHash !== pinHash_(st.id, pin)) { cache.put(key, String(fails + 1), 900); throw new Error('Wrong mobile number or PIN.'); }
    cache.remove(key);
    var devs = deviceList_(), dev = devs.filter(function (d) { return d.hash === hash && d.staffId === st.id; })[0];
    var label = String(req.label || 'Device').slice(0, 60), code = hash.slice(0, 6).toUpperCase();
    if (!dev) {
      var admins = staffList_().filter(function (s) { return s.role === 'admin'; }).map(function (s) { return s.id; });
      var firstOwnerDevice = st.role === 'admin' && !devs.some(function (d) { return d.status === 'approved' && admins.indexOf(d.staffId) >= 0; });
      sheet_(SH.DEVICES).appendRow([hash, st.id, st.name, label, firstOwnerDevice ? 'approved' : 'pending', stamp_(), firstOwnerDevice ? stamp_() : '']);
      if (!firstOwnerDevice) return { status: 'pending', code: code, name: st.name };
      return { status: 'ok', token: makeToken_(st.id, hash), me: me_(st) };
    }
    if (dev.status === 'blocked') return { status: 'blocked', code: code, name: st.name };
    if (dev.status !== 'approved') return { status: 'pending', code: code, name: st.name };
    return { status: 'ok', token: makeToken_(st.id, hash), me: me_(st) };
  } finally { lock.releaseLock(); }
}
function me_(st) { return { id: st.id, name: st.name, phone: st.phone, role: st.role }; }

/* ---------------- data ---------------- */
function readData_() {
  return rows_(SH.DATA).map(function (r) {
    var json = r.slice(5).filter(function (c) { return c !== '' && c !== null; }).join('');
    return { coll: String(r[0]), id: String(r[1]), updatedAt: +r[2] || 0, by: String(r[3] || ''), deleted: r[4] === true || String(r[4]).toUpperCase() === 'TRUE', json: json, _row: r._row };
  });
}
function visible_(d, data, a) {
  if (a.isAdmin) return true;
  if (d.coll === 'quotes') return d.by === a.staff.id || (data && data.sp && data.sp.id === a.staff.id);
  if (d.coll === 'clients') return d.by === a.staff.id;
  return true;
}
function sync_(req, a) {
  var since = +req.since || 0, out = [];
  readData_().forEach(function (d) {
    if (d.updatedAt <= since) return;
    var data = null; if (!d.deleted && d.json) { try { data = JSON.parse(d.json); } catch (x) { return; } }
    if (!visible_(d, data, a)) return;
    out.push({ coll: d.coll, id: d.id, updatedAt: d.updatedAt, deleted: d.deleted, data: data });
  });
  var staff = staffList_().filter(function (s) { return a.isAdmin || s.id === a.staff.id; })
    .map(function (s) { return { id: s.id, name: s.name, phone: s.phone, role: s.role, active: s.active, hasPin: !!s.pinHash }; });
  var res = { now: now_(), docs: out, staff: staff, me: me_(a.staff) };
  if (a.isAdmin) res.devices = deviceList_().map(function (d) { var x = {}; for (var k in d) if (k !== '_row') x[k] = d[k]; x.code = d.hash.slice(0, 6).toUpperCase(); return x; });
  return res;
}
function canWrite_(coll, existing, a) {
  if (!/^[a-zA-Z]{1,30}$/.test(coll)) throw new Error('Bad collection');
  if (ADMIN_ONLY.indexOf(coll) >= 0 && !a.isAdmin) throw new Error('Only the owner can change this.');
  if (existing && !a.isAdmin && (coll === 'quotes' || coll === 'clients') && existing.by && existing.by !== a.staff.id) throw new Error('This belongs to another salesperson.');
}
function put_(coll, id, data, deleted, a) {
  var s = sheet_(SH.DATA), all = readData_(), ex = all.filter(function (d) { return d.coll === coll && d.id === id; })[0];
  canWrite_(coll, ex, a);
  var by = ex && ex.by ? ex.by : a.staff.id, json = deleted ? '' : JSON.stringify(data || {}), parts = [];
  for (var i = 0; i < json.length; i += CHUNK) parts.push(json.slice(i, i + CHUNK));
  var t = now_(), row = [coll, id, t, by, !!deleted].concat(parts.length ? parts : ['']);
  var r = ex ? ex._row : s.getLastRow() + 1, oldW = ex ? Math.max(s.getLastColumn() - 5, 1) : 1;
  if (ex && oldW > parts.length) s.getRange(r, 6, 1, oldW).clearContent();
  s.getRange(r, 1, 1, row.length).setValues([row.map(esc_)]);
  if (coll === 'quotes') register_(id, deleted ? null : data);
  return t;
}
function register_(id, q) {
  var s = sheet_(SH.REG), rs = rows_(SH.REG), ex = rs.filter(function (r) { return String(r[8]) === id; })[0];
  if (!q) { if (ex) s.deleteRow(ex._row); return; }
  var c = q.client || {}, row = [q.number || '', q.date || '', c.name || '', c.phone || '', +q.grandTotal || 0, q.status || '', (q.sp && q.sp.name) || '', stamp_(), id];
  row = row.map(esc_);
  if (ex) s.getRange(ex._row, 1, 1, row.length).setValues([row]); else s.appendRow(row);
}

/* ---------------- admin ---------------- */
function saveStaff_(req, a) {
  if (!a.isAdmin) throw new Error('Only the owner can change this.');
  var s = sheet_(SH.STAFF), all = staffList_(), ph = phone_(req.phone);
  if (!String(req.name || '').trim() || ph.length !== 10) throw new Error('Enter a name and 10-digit mobile number.');
  var ex = req.id ? all.filter(function (x) { return x.id === req.id; })[0] : null;
  if (all.some(function (x) { return x.phone === ph && (!ex || x.id !== ex.id); })) throw new Error('This mobile number is already used by another person.');
  if (req.pin && !/^\d{4,6}$/.test(String(req.pin))) throw new Error('PIN must be 4 to 6 digits.');
  var role = req.role === 'admin' ? 'admin' : 'sales', active = req.active !== false;
  if (ex && ex.id === a.staff.id && (role !== 'admin' || !active)) throw new Error("You can't remove your own owner access.");
  var id = ex ? ex.id : 's' + Utilities.getUuid().replace(/-/g, '').slice(0, 10);
  var pin = req.pin ? pinHash_(id, req.pin) : (ex ? ex.pinHash : '');
  var row = [id, String(req.name).trim(), ph, pin, role, active, ex ? s.getRange(ex._row, 7).getValue() : stamp_()];
  if (ex) s.getRange(ex._row, 1, 1, row.length).setValues([row]); else s.appendRow(row);
  return { id: id };
}
function setDevice_(req, a, status) {
  if (!a.isAdmin) throw new Error('Only the owner can change this.');
  var d = deviceList_().filter(function (x) { return x.hash === req.hash && x.staffId === req.staffId; })[0];
  if (!d) throw new Error('Device not found.');
  if (d.hash === a.device.hash && d.staffId === a.staff.id && status !== 'approved') throw new Error("You can't block the device you are using.");
  var s = sheet_(SH.DEVICES);
  if (status === 'remove') { s.deleteRow(d._row); return {}; }
  s.getRange(d._row, 5).setValue(status); if (status === 'approved') s.getRange(d._row, 7).setValue(stamp_());
  return {};
}
function sheetValues_(req, a) {
  if (!a.isAdmin) throw new Error('Only the owner can change this.');
  var b = SpreadsheetApp.openById(String(req.spreadsheetId));
  return { values: (req.ranges || []).map(function (rg) { return b.getRange(rg).getDisplayValues(); }) };
}

function handle_(req) {
  if (req.action === 'login') return login_(req);
  var a;
  try { a = auth_(req); } catch (e) { return { error: 'LOGIN' }; }
  switch (req.action) {
    case 'sync': return sync_(req, a);
    case 'set': case 'delete': {
      var lock = LockService.getScriptLock(); lock.waitLock(20000);
      try { return { updatedAt: put_(String(req.coll), String(req.id), req.data, req.action === 'delete', a) }; }
      finally { lock.releaseLock(); }
    }
    case 'saveStaff': { var l1 = LockService.getScriptLock(); l1.waitLock(20000); try { return saveStaff_(req, a); } finally { l1.releaseLock(); } }
    case 'approveDevice': return setDevice_(req, a, 'approved');
    case 'blockDevice': return setDevice_(req, a, 'blocked');
    case 'removeDevice': return setDevice_(req, a, 'remove');
    case 'sheetValues': return sheetValues_(req, a);
    case 'advance': { var l3 = LockService.getScriptLock(); l3.waitLock(30000); try { return advance_(req, a); } finally { l3.releaseLock(); } }
    case 'mySales': return mySales_(req, a);
    case 'glassOrders': return glassOrders_(req, a);
    case 'glassVendors': return glassVendors_(req, a);
    case 'glassOp': { var l5 = LockService.getScriptLock(); l5.waitLock(30000); try { return glassOp_(req, a); } finally { l5.releaseLock(); } }
    case 'placeGlass': { var l4 = LockService.getScriptLock(); l4.waitLock(30000); try { return placeGlass_(req, a); } finally { l4.releaseLock(); } }
    case 'toOdoo': { var l2 = LockService.getScriptLock(); l2.waitLock(20000); try { return toOdoo_(req, a); } finally { l2.releaseLock(); } }
    default: return { error: 'Unknown action' };
  }
}

/* Run once from the editor (select setupOwner, click Run): creates your owner login and imports the data from the old app. */
var SEED_ID = '1XGA5Bwi5rYgqsup-aV6AmEZ2e-jXBIVab0fhhQz5DWY';
function importSeed_() {
  var data = sheet_(SH.DATA);
  if (data.getLastRow() > 1 || !SEED_ID) return 0;
  var src; try { src = SpreadsheetApp.openById(SEED_ID).getSheets()[0]; } catch (x) { return 0; }
  if (!src) return 0; var n = src.getLastRow();
  if (n < 1) return 0;
  var vals = src.getRange(1, 1, n, 25).getValues(), t = now_(), out = [];
  vals.forEach(function (r) {
    if (!r[0] || !r[1]) return;
    var parts = r.slice(5, 25).filter(function (c) { return c !== '' && c !== null; }).map(String);
    var row = [String(r[0]), String(r[1]), t, 'owner', false].concat(parts);
    data.getRange(data.getLastRow() + 1, 1, 1, row.length).setValues([row.map(esc_)]);
    if (r[0] === 'quotes') { try { register_(String(r[1]), JSON.parse(parts.join(''))); } catch (x) {} }
    out.push(r[1]);
  });
  return out.length;
}
function setupOwner() {
  var all = staffList_();
  if (all.some(function (s) { return s.role === 'admin'; })) { Logger.log('Owner already set up. Imported ' + importSeed_() + ' records.'); return; }
  var pin = String(1000 + Math.floor(Math.random() * 9000));
  sheet_(SH.STAFF).appendRow(['owner', 'Lakshay Jindal', '9814043755', pinHash_('owner', pin), 'admin', true, stamp_()]);
  [SH.DATA, SH.DEVICES, SH.REG].forEach(sheet_);
  var imported = importSeed_();
  var first = book_().getSheetByName('Sheet1'); if (first && first.getLastRow() === 0 && book_().getSheets().length > 1) book_().deleteSheet(first);
  Logger.log('Imported ' + imported + ' records from the old app.');
  Logger.log('Owner login ready. Mobile: 9814043755  PIN: ' + pin + '  (change it later in Team & devices). The first device you log in on is approved automatically.');
}

/* ---------------- Send a final quote to Odoo (1 Dec 2026) ----------------
 * Quotes stay here with the app's own numbering. Only when a quote is final, "Send to Odoo" asks for the
 * client's basic details and creates the client (if new) and the quotation in Odoo. Script property ODOO_KEY
 * must hold the key from Odoo (System Parameter agw.quote.api_key). */
var ODOO_URL = 'https://aggarwal-glass.sh-spectre.com/website/action/agw-quote-api';
function toOdoo_(req, a) {
  var key = PropertiesService.getScriptProperties().getProperty('ODOO_KEY');
  if (!key) throw new Error('Odoo link is not set up yet (ODOO_KEY missing).');
  var id = String(req.id || ''), d = readData_().filter(function (x) { return x.coll === 'quotes' && x.id === id && !x.deleted; })[0];
  if (!d) throw new Error('Save the quote first.');
  var q = JSON.parse(d.json || '{}');
  if (!visible_(d, q, a)) throw new Error('This belongs to another salesperson.');
  if (q.odoo && q.odoo.name) return { ok: true, odoo: q.odoo.name, existing: true };
  var c = req.client || {}, ph = phone_(c.phone);
  if (!String(c.name || '').trim() || ph.length !== 10 || !String(c.city || '').trim()) throw new Error('Client name, 10-digit mobile and city are needed.');
  var sp = q.sp && (q.sp.phone || q.sp.name) ? q.sp : { id: a.staff.id, name: a.staff.name, phone: a.staff.phone };
  if (!sp.phone) { var sx = staffList_().filter(function (s) { return s.id === sp.id; })[0]; sp.phone = sx ? sx.phone : a.staff.phone; }
  q.sp = sp;
  var up = odooUpload_(JSON.stringify({ quote: q, client: c }));
  var res = odooGet_({ op: 'push', token: up.token, n: up.n });
  q.client = q.client || {};
  q.client.name = q.client.name || c.name; q.client.phone = q.client.phone || ph;
  if (c.gstin && !q.client.gstin) q.client.gstin = c.gstin;
  q.odoo = { name: res.odoo, id: res.id, partner: res.partner, at: stamp_(), by: a.staff.name };
  put_('quotes', id, q, false, a);
  return { ok: true, odoo: res.odoo, partner: res.partner, newClient: !!res.newClient };
}

/* ---------------- Advance received, with the client's payment screenshot (1 Dec 2026) ----------------
 * Only on a quote already sent to Odoo. Creates a DRAFT advance (customer receipt) in Odoo against that client,
 * with the screenshot attached. The accounts team (Kalra) checks it against the bank and posts / matches it. */
function odooGet_(params) {
  var key = PropertiesService.getScriptProperties().getProperty('ODOO_KEY');
  if (!key) throw new Error('Odoo link is not set up yet (ODOO_KEY missing).');
  params.key = key;
  var url = ODOO_URL + '?' + Object.keys(params).map(function (k) { return k + '=' + encodeURIComponent(params[k]); }).join('&');
  var r = UrlFetchApp.fetch(url, { muteHttpExceptions: true }), res;
  try { res = JSON.parse(r.getContentText()); } catch (x) { throw new Error('Odoo did not answer (' + r.getResponseCode() + ').'); }
  if (!res.ok) throw new Error(res.error || 'Odoo refused.');
  return res;
}
/* Google allows a link of only ~2,000 characters and Odoo refuses outside form posts, so big data (the quote,
 * a screenshot) goes to Odoo in small pieces, many at a time; Odoo joins them in order (op 'chunk'). */
function odooUpload_(text) {
  var key = PropertiesService.getScriptProperties().getProperty('ODOO_KEY');
  if (!key) throw new Error('Odoo link is not set up yet (ODOO_KEY missing).');
  var tok = Utilities.getUuid().replace(/-/g, ''), max = 1500, parts = [], cur = '', len = 0;
  for (var i = 0; i < text.length; i++) {
    var ch = text.charAt(i), cc = text.charCodeAt(i);
    if (cc >= 0xD800 && cc <= 0xDBFF && i + 1 < text.length) ch += text.charAt(++i);
    var e = encodeURIComponent(ch);
    if (len + e.length > max) { parts.push(cur); cur = ''; len = 0; }
    cur += e; len += e.length;
  }
  if (cur) parts.push(cur);
  var base = ODOO_URL + '?key=' + encodeURIComponent(key) + '&op=chunk&token=' + tok;
  for (var b = 0; b < parts.length; b += 20) {
    var reqs = [];
    for (var j = b; j < Math.min(b + 20, parts.length); j++) reqs.push({ url: base + '&seq=' + j + '&data=' + parts[j], muteHttpExceptions: true });
    UrlFetchApp.fetchAll(reqs).forEach(function (r) {
      var res; try { res = JSON.parse(r.getContentText()); } catch (x) { throw new Error('Odoo did not answer (' + r.getResponseCode() + ').'); }
      if (!res.ok) throw new Error(res.error || 'Odoo refused.');
    });
  }
  return { token: tok, n: parts.length };
}
function advance_(req, a) {
  var id = String(req.id || ''), d = readData_().filter(function (x) { return x.coll === 'quotes' && x.id === id && !x.deleted; })[0];
  if (!d) throw new Error('Quote not found.');
  var q = JSON.parse(d.json || '{}');
  if (!visible_(d, q, a)) throw new Error('This belongs to another salesperson.');
  if (!q.odoo || !q.odoo.id) throw new Error('Send the quote to Odoo first.');
  var amt = Number(req.amount || 0), img = String(req.image || '').replace(/^data:[^,]*,/, '');
  if (!(amt > 0)) throw new Error('Enter the amount.');
  if (img.length < 200) throw new Error('Attach the payment screenshot.');
  if (img.length > 3000000) throw new Error('Screenshot is too large.');
  var up = odooUpload_(img);
  var res = odooGet_({ op: 'adv_done', token: up.token, n: up.n, so: q.odoo.id, amount: amt, date: String(req.date || '').slice(0, 10), ref: String(req.ref || '').slice(0, 60), by: a.staff.name });
  q.advances = q.advances || [];
  q.advances.push({ amount: amt, date: String(req.date || '').slice(0, 10), ref: String(req.ref || ''), by: a.staff.name, at: stamp_(), odoo: res.payment, status: 'Waiting for accounts' });
  put_('quotes', id, q, false, a);
  return { ok: true, payment: res.payment, advances: q.advances };
}

/* Pavas 5 Dec 2026: "Sales orders" tab — the salesperson's own Odoo sales orders that are not yet invoiced
 * (found by the mobile number of their Odoo user). The owner can pick any salesperson. */
function mySales_(req, a) {
  var phone = a.staff.phone;
  if (a.isAdmin && req.staffId) {
    var sx = staffList_().filter(function (s) { return s.id === String(req.staffId); })[0];
    if (sx) phone = sx.phone;
  }
  if (!phone) return { orders: [], error: 'No mobile number saved for this person.' };
  try {
    var res = odooGet_({ op: 'mysales', phone: phone, limit: 500 });
    return { orders: res.orders || [], user: res.user || '' };
  } catch (e) {
    return { orders: [], error: String(e.message || e) };
  }
}

/* Pavas 5 Dec 2026 16:17: place a glass order from a sales order in the app (vendor + glass drawings sheet). Odoo makes the
 * glass order as the salesperson (found by mobile), attaches the sheet (pieces are read from it within the hour) and, if asked,
 * places it (mails the vendor). */
function glassVendors_(req, a) {
  try { var res = odooGet_({ op: 'go_vendors', phone: a.staff.phone || '' }); return { vendors: res.vendors || [] }; }
  catch (e) { return { vendors: [], error: String(e.message || e) }; }
}
function placeGlass_(req, a) {
  var so = Number(req.so || 0), v = Number(req.vendor || 0), data = String(req.file || '').replace(/^data:[^,]*,/, '');
  if (!so) throw new Error('Sales order missing.');
  if (!v) throw new Error('Pick the glass vendor.');
  if (data.length < 100) throw new Error('Attach the glass drawings sheet.');
  if (data.length > 6000000) throw new Error('The sheet is too large (max about 4 MB).');
  var up = odooUpload_(data);
  var res = odooGet_({ op: 'go_place', token: up.token, n: up.n, so: so, vendor: v, fname: String(req.fname || '').slice(0, 120),
    mime: String(req.mime || '').slice(0, 100), note: String(req.note || '').slice(0, 500), place: req.place ? '1' : '', phone: a.staff.phone || '' });
  return { ok: true, id: res.id, no: res.no, placed: !!res.placed, placeError: res.placeError || '' };
}

/* Pavas 5 Dec 2026 17:02 / 17:38: glass quote requests and glass order hold / release / cancel / revised sheet. One pass-through to
 * Odoo for the allowed ops; files (data URLs) are uploaded in pieces first. Odoo checks who may do what (by the mobile number). */
var GLASS_OPS = ['rfq_list', 'rfq_create', 'rfq_file', 'rfq_confirm', 'rfq_cancel', 'go_action'];
function glassOp_(req, a) {
  var op = String(req.op || '');
  if (GLASS_OPS.indexOf(op) < 0) throw new Error('Not allowed.');
  var p = { op: op, phone: a.staff.phone || '' }, src = req.p || {};
  Object.keys(src).forEach(function (k) { if (/^[a-z]{1,12}$/.test(k) && k !== 'op' && k !== 'phone' && k !== 'key') p[k] = String(src[k] == null ? '' : src[k]).slice(0, 400); });
  var files = (req.files || []).slice(0, 8), meta = [], total = 0;
  files.forEach(function (f) {
    var data = String(f.data || '').replace(/^data:[^,]*,/, '');
    total += data.length;
    if (data.length < 100) throw new Error('A file is empty.');
    if (total > 9000000) throw new Error('The files are too large together (max about 6 MB).');
    var up = odooUpload_(data);
    meta.push({ token: up.token, n: up.n, fname: String(f.fname || 'file').slice(0, 120), mime: String(f.mime || '').slice(0, 100) });
  });
  if (meta.length) p.files = JSON.stringify(meta);
  return odooGet_(p);
}

/* Pavas 5 Dec 2026: one glass orders list for everyone (TOSTEM + other orders + replacements). done = include received / cancelled. */
function glassOrders_(req, a) {
  try {
    var res = odooGet_({ op: 'glassorders', done: req.done ? '1' : '', limit: 300 });
    return { orders: res.orders || [] };
  } catch (e) {
    return { orders: [], error: String(e.message || e) };
  }
}
