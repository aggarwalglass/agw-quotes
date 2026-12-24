# AGW Field Receipts API (website action /website/action/agw-fr-api). Built 1 Dec 2026 for Lakshay.
# Field collectors (ICP agw.fr.user_ids = Sunil 31, Sandeep 32) cut client receipts from the "AGW Receipts" Android app.
# Login = the phone's random token (param d), approved once by the admin (To-Do "Approve app device" -> WhatsApp Approve/Block).
# Cash/cheque: client signs on the phone + front-camera photo + GPS. UPI: client's payment screenshot.
# Each receipt: x_agw_fr_receipt (FR/<year>/0001) + DRAFT customer payment; WhatsApp receipt to the client; alert to
# Lakshay, Kalra, Vidhi (ICP agw.fr.alert_partner_ids). Cash/cheque stay "With collector" until accounts click "Received in office".
# 3 Dec 2026: also the Ledger (own parties only: balances, ageing, statement by date, PDF, WhatsApp share, mobile edit),
# so Sunil and Sandeep no longer need Odoo users (their users are archived; the user records stay for links).
# 8 Dec 2026: op cancel (own receipt, within 2 minutes; after that only Lakshay in Odoo). Cash: the collection-day entry is made by
# automation 268 on every new receipt (client credited that day, money in "Cash with <collector>").
# 19 Dec 2026 (one-app system): receipts follow today's choice in the Day tab (x_agw_fd_day.x_kind):
#   nothing chosen / Office / Absent = no receipts; Field day = UPI/NEFT for any own shop from anywhere, Cash and
#   Cheque only for shops on today's route (x_agw_fd_beat) and only near the shop (shop location = partner
#   latitude/longitude; the first cash/cheque receipt with good GPS saves it; ICP agw.fr.near_m, default 300 m).
# GET only (Odoo refuses outside POST); signature / photo / screenshot come in pieces (op chunk).
P = request.params
op = (P.get('op') or '').strip()
ICP = env['ir.config_parameter'].sudo()
SU = env['x_agw_fr_receipt'].sudo().env
DEV = SU['x_agw_fr_device']
REC = SU['x_agw_fr_receipt']
ATT = SU['ir.attachment']
now = datetime.datetime.now()
out = {'ok': False}
MODES = {'cash': 'Cash', 'cheque': 'Cheque', 'upi': 'UPI'}


def ids_param(key, default):
    return [int(x) for x in (ICP.get_param(key) or default).split(',') if x.strip().isdigit()]


USERS = ids_param('agw.fr.user_ids', '31,32')
ALERT = ids_param('agw.fr.alert_partner_ids', '2688,11867,27447')
APPROVERS = ids_param('agw.fr.approver_user_ids', '8')


def digits(s):
    return ''.join([c for c in (s or '') if c.isdigit()])


def inr(x):
    v = round(float(x or 0), 2)
    n = int(v)
    paise = int(round((v - n) * 100))
    s = '%d' % n
    if len(s) > 3:
        head, tail = s[:-3], s[-3:]
        parts = []
        while len(head) > 2:
            parts.insert(0, head[-2:])
            head = head[:-2]
        if head:
            parts.insert(0, head)
        s = ','.join(parts) + ',' + tail
    return 'Rs ' + s + (('.%02d' % paise) if paise else '')


def ist(d):
    if not d:
        return ''
    return (d + datetime.timedelta(hours=5, minutes=30)).strftime('%d-%m-%Y %I:%M %p')


def wa_number(p):
    d = digits(p.x_wa_mobile or p.phone or '')
    if len(d) == 12 and d.startswith('91'):
        d = d[2:]
    if len(d) == 11 and d.startswith('0'):
        d = d[1:]
    if len(d) > 10 and len(d) >= 20:
        d = d[:10]
    if len(d) != 10:
        return ''
    return '+91' + d


def device():
    tok = (P.get('d') or '').strip()
    if len(tok) < 30:
        return DEV
    return DEV.search([('x_token', '=', tok)], limit=1)


def chunks_take(tok):
    t = ''.join([ch for ch in (tok or '') if ch.isalnum()])[:40]
    if len(t) < 16:
        return '', 0
    parts = ATT.search([('name', '=like', 'fr-c-' + t + '-%'), ('res_model', '=', 'x_agw_fr_receipt'), ('res_id', '=', 0)], order='name asc')
    data = ''.join([p.description or '' for p in parts])
    n = len(parts)
    parts.unlink()
    return data, n


def client_dom(u):
    return [('agw_salesperson_ids', 'in', [u.id]), ('active', '=', True)]


# ---------- 19 Dec 2026: today's day and route (one-app system) ----------
def kmd(lat1, lng1, lat2, lng2):
    dy = (lat1 - lat2) * 111.32
    dx = (lng1 - lng2) * 111.32 * 0.864
    return (dx * dx + dy * dy) ** 0.5


def today_day(u):
    td = (now + datetime.timedelta(hours=5, minutes=30)).date()
    return SU['x_agw_fd_day'].search([('x_user_id', '=', u.id), ('x_date', '=', td)], order='id desc', limit=1)


def route_ids(d):
    if not d or (d.x_kind or 'field') != 'field':
        return set()
    return set(d.x_beat_ids.mapped('x_partner_ids').ids)


def on_route(p, rids):
    return p.id in rids or p.commercial_partner_id.id in rids


def ser_client(p):
    bal = 0.0
    try:
        bal = p.x_ledger_balance or 0.0
    except Exception:
        bal = 0.0
    return {'id': p.id, 'name': p.name or '', 'city': p.city or '', 'phone': p.phone or '', 'wa': bool(wa_number(p)), 'balance': round(bal, 2)}


def ser_rec(r):
    return {'id': r.id, 'no': r.x_name or '', 'client': r.x_partner_id.name or '', 'city': r.x_partner_id.city or '',
            'amount': round(r.x_amount or 0, 2), 'amount_txt': inr(r.x_amount), 'mode': MODES.get(r.x_mode, ''),
            'state': r.x_state or '', 'state_txt': dict(STATES).get(r.x_state, ''), 'when': ist(r.x_signed_at or r.create_date),
            'wa': r.x_wa_client or '', 'cheque': r.x_cheque_no or '', 'utr': r.x_utr or '', 'cancel_left': cancel_left(r)}


def cancel_left(r):
    # 8 Dec 2026: the collector can cancel his own receipt only within 2 minutes (made twice by mistake); after that only Lakshay.
    if r.x_state not in ('with_collector', 'bank') or r.x_stline_id or not r.x_device_id or not r.create_date:
        return 0
    return max(0, int(120 - (now - r.create_date).total_seconds()))


STATES = [('with_collector', 'With you - give to office today'), ('received', 'Received in office'), ('bank', 'Waiting for bank match'),
          ('done', 'Done'), ('cancelled', 'Cancelled')]


def send_tpl(tname, partner, phone, vals):
    tpl = SU['whatsapp.template'].search([('template_name', '=', tname), ('status', '=', 'approved')], limit=1)
    if not tpl or not phone:
        return False
    data = {'wa_template_id': tpl.id, 'res_model': 'res.partner', 'res_ids': str([partner.id]), 'phone': phone}
    i = 1
    for v in vals:
        data['free_text_%d' % i] = v
        i += 1
    comp = SU['whatsapp.composer'].with_context(active_model='res.partner', active_ids=[partner.id]).create(data)
    comp.action_send_whatsapp_template()
    return True


def need_device():
    dv = device()
    if not dv or dv.x_status != 'approved' or dv.x_user_id.id not in USERS:
        raise UserError('NOT_APPROVED')
    if not dv.x_last_seen or (now - dv.x_last_seen).total_seconds() > 300:
        dv.write({'x_last_seen': now})
    return dv



# ---------- Ledger (added 3 Dec 2026): Sunil / Sandeep see ONLY their own parties' ledgers here, so they need no Odoo login ----------
LTYPES = ['asset_receivable', 'liability_payable']
LABELS = {'out_invoice': 'Invoice', 'out_refund': 'Credit Note', 'in_invoice': 'Bill', 'in_refund': 'Debit Note',
          'out_receipt': 'Sales Receipt', 'in_receipt': 'Purchase Receipt'}
EDGES = [15, 30, 45, 60, 90, 120]
SLABS = ['0-15', '16-30', '31-45', '46-60', '61-90', '91-120', '120+']


def own_parties(u, q=''):
    dom = [('active', '=', True), '|', ('agw_salesperson_ids', 'in', [u.id]), ('commercial_partner_id.agw_salesperson_ids', 'in', [u.id])]
    ps = SU['res.partner'].search(dom).mapped('commercial_partner_id')
    ql = (q or '').lower()
    qd = digits(q)[-10:]
    keep = []
    for x in ps:
        if not x.active:
            continue
        if ql and not (ql in (x.name or '').lower() or ql in (x.city or '').lower() or
                       (len(qd) >= 4 and (qd in digits(x.phone or '') or qd in digits(x.x_wa_mobile or '')))):
            continue
        keep.append(x.id)
    return SU['res.partner'].browse(keep)


def own_party(u, pid):
    p = SU['res.partner'].browse(int(pid or 0)).exists()
    p = p.commercial_partner_id if p else p
    if not p or not (u.id in p.agw_salesperson_ids.ids or p in own_parties(u)):
        raise UserError('This party is not in your list.')
    return p


def aml_dom(pids):
    return [('partner_id', 'child_of', pids), ('parent_state', '=', 'posted'), ('account_id.account_type', 'in', LTYPES)]


def balances(ps):
    out_b = dict([(p.id, 0.0) for p in ps])
    if not ps:
        return out_b
    for partner, bal in SU['account.move.line']._read_group(aml_dom(ps.ids), ['partner_id'], ['balance:sum']):
        cid = partner.commercial_partner_id.id
        if cid in out_b:
            out_b[cid] += bal or 0.0
    return out_b


def ageing(ps):
    # Tally-style FIFO from bill date, same as Odoo "Refresh Ageing": net balance spread over the newest bills
    today = datetime.date.today()
    by = {}
    for l in SU['account.move.line'].search(aml_dom(ps.ids)):
        by.setdefault(l.partner_id.commercial_partner_id.id, []).append(l)
    res = {}
    for p in ps:
        ls = by.get(p.id, [])
        net = round(sum([x.balance for x in ls]), 2)
        cred = p.x_party_group == 'creditor'
        total = -net if cred else net
        bills = []
        for x in ls:
            if (x.credit if cred else x.debit) > 0:
                bills.append(x)
        b = [0.0] * 7
        rem = total
        oldest = 0
        for l in sorted(bills, key=lambda x: (x.date, x.id), reverse=True):
            if rem <= 0.005:
                break
            take = min(rem, l.credit if cred else l.debit)
            age = (today - l.date).days
            i = 6
            for k in range(6):
                if age <= EDGES[k]:
                    i = k
                    break
            b[i] += take
            rem -= take
            oldest = max(oldest, age)
        if rem > 0.005:
            b[6] += rem
        res[p.id] = {'total': round(net, 2), 'slabs': [round(x, 2) for x in b], 'oldest': oldest}
    return res



def wa_fixed(p, who):
    # number now usable on WhatsApp -> clear the problem flag and close the "Fix WhatsApp number" To-Dos on that party's bills
    if not p.x_wa_mobile:
        return
    if p.x_wa_problem:
        p.write({'x_wa_problem': False})
    acts = SU['mail.activity'].search([('res_model', '=', 'account.move'), ('summary', '=', 'Fix WhatsApp number: %s' % p.name)])
    if acts:
        acts.action_feedback(feedback='Number %s added by %s from the receipt app.' % (p.x_wa_mobile, who))


def ser_party(p, bal):
    return {'id': p.id, 'name': p.name or '', 'city': p.city or '', 'phone': p.phone or '', 'wa_mobile': p.x_wa_mobile or '',
            'balance': round(bal, 2)}


def pdate(s, default):
    s = (s or '')[:10]
    try:
        return datetime.datetime.strptime(s, '%Y-%m-%d').date()
    except Exception:
        return default


def fy_start():
    t = datetime.date.today()
    return datetime.date(t.year if t.month >= 4 else t.year - 1, 4, 1)


def clean_mobile(s):
    d = digits(s)
    if not d:
        return ''
    if len(d) == 12 and d.startswith('91'):
        d = d[2:]
    if len(d) == 11 and d.startswith('0'):
        d = d[1:]
    if len(d) != 10:
        raise UserError('Enter a 10-digit mobile number (or leave it empty to delete).')
    return '+91 ' + d[:5] + ' ' + d[5:]


try:
    if op == 'hello':
        out = {'ok': True, 'app': 'AGW Receipts'}

    elif op == 'register':
        tok = (P.get('d') or '').strip()
        if len(tok) < 30:
            raise UserError('Restart the app and try again.')
        mob = digits(P.get('mobile'))[-10:]
        if len(mob) != 10:
            raise UserError('Enter your 10-digit mobile number.')
        dv = device()
        if dv:
            out = {'ok': True, 'status': dv.x_status, 'name': dv.x_user_id.name or ''}
        else:
            user = SU['res.users']
            for u in SU['res.users'].browse(USERS).exists():
                if digits(u.partner_id.phone or '')[-10:] == mob or digits(u.partner_id.x_wa_mobile or '')[-10:] == mob:
                    user = u
                    break
            if not user:
                raise UserError('This mobile number is not allowed in the receipt app. Ask the office.')
            ua = (request.httprequest.headers.get('User-Agent') or '')[:200]
            label = (P.get('label') or '').strip()[:60] or ('Android phone' if 'Android' in ua else 'Phone')
            dv = DEV.create({'x_name': label, 'x_user_id': user.id, 'x_status': 'requested', 'x_token': tok, 'x_ua': ua,
                             'x_requested_at': now})
            mid = SU['ir.model'].search([('model', '=', 'x_agw_fr_device')], limit=1).id
            for uid in APPROVERS:
                SU['mail.activity'].create({'res_model_id': mid, 'res_id': dv.id, 'user_id': uid,
                                            'activity_type_id': SU.ref('mail.mail_activity_data_todo').id,
                                            'summary': 'Approve app device',
                                            'note': 'Receipt app: %s wants to use the receipt app on %s.' % (user.name, label),
                                            'date_deadline': now.date()})
            out = {'ok': True, 'status': 'requested', 'name': user.name}

    elif op == 'status':
        dv = device()
        if not dv:
            out = {'ok': True, 'status': 'none'}
        else:
            out = {'ok': True, 'status': dv.x_status, 'name': dv.x_user_id.name or ''}

    elif op == 'clients':
        dv = need_device()
        q = (P.get('q') or '').strip()
        dom = client_dom(dv.x_user_id)
        if q:
            qd = digits(q)
            if len(qd) >= 4:
                dom += ['|', ('phone', 'ilike', qd[-10:]), ('phone_sanitized', 'ilike', qd[-10:])]
            else:
                dom += ['|', ('name', 'ilike', q), ('city', 'ilike', q)]
        d = today_day(dv.x_user_id)
        rids = route_ids(d)
        if not q and rids:
            ps = SU['res.partner'].search(dom + ['|', ('id', 'in', list(rids)), ('commercial_partner_id', 'in', list(rids))], order='city asc, name asc')
        else:
            ps = SU['res.partner'].search(dom, order='name asc', limit=40)
        rows = []
        for p in ps:
            c = ser_client(p)
            c['route'] = on_route(p, rids)
            rows.append(c)
        rows.sort(key=lambda r: (not r['route'], (r['city'] or '').lower(), r['name'].lower()))
        out = {'ok': True, 'clients': rows, 'me': dv.x_user_id.name, 'kind': (d.x_kind or 'field') if d else '',
               'route': d.x_beat_txt if d and (d.x_kind or 'field') == 'field' else '', 'other': bool(d) and (d.x_kind or 'field') == 'field' and not d.x_beat_ids}

    elif op == 'mine':
        dv = need_device()
        rs = REC.search([('x_collector_id', '=', dv.x_user_id.id)], order='id desc', limit=40)
        held = REC.search([('x_collector_id', '=', dv.x_user_id.id), ('x_state', '=', 'with_collector')])
        out = {'ok': True, 'receipts': [ser_rec(r) for r in rs], 'holding': inr(sum(held.mapped('x_amount'))),
               'holding_n': len(held), 'me': dv.x_user_id.name}

    elif op == 'cancel':
        # 8 Dec 2026: collector cancels a receipt made twice by mistake, within 2 minutes of saving it.
        dv = need_device()
        r = REC.search([('id', '=', int(P.get('id') or 0)), ('x_collector_id', '=', dv.x_user_id.id)], limit=1)
        if not r:
            raise UserError('Receipt not found.')
        if r.x_state != 'cancelled':
            if cancel_left(r) <= 0:
                raise UserError('More than 2 minutes have passed. Only Lakshay can cancel this receipt now - call the office.')
            ca = SU['ir.actions.server'].browse(int(ICP.get_param('agw.fr.cancel_action_id') or 0)).exists()
            if not ca:
                raise UserError('Cancel is not set up. Call the office.')
            ca.with_context(active_model='x_agw_fr_receipt', active_ids=[r.id], active_id=r.id,
                            agw_cancel_reason='it was made twice by mistake',
                            agw_cancel_by='%s (on the app, within 2 minutes)' % dv.x_user_id.name).run()
        out = {'ok': True, 'receipt': ser_rec(r)}

    elif op == 'chunk':
        need_device()
        tok = ''.join([ch for ch in (P.get('token') or '') if ch.isalnum()])[:40]
        if len(tok) < 16:
            raise UserError('Bad token')
        seq = int(P.get('seq') or 0)
        ATT.create({'name': 'fr-c-%s-%05d' % (tok, seq), 'res_model': 'x_agw_fr_receipt', 'res_id': 0, 'type': 'binary',
                    'description': P.get('data') or ''})
        out = {'ok': True, 'seq': seq}

    elif op == 'chqcheck':
        # 24 Dec 2026 (Lakshay): asked before the client signs - is this cheque already entered and not returned?
        dv = need_device()
        dup = SU['ir.actions.server'].browse(int(ICP.get_param('agw.chq.core_action_id') or 0)).with_context(
            agw_partner=int(P.get('partner') or 0), agw_chq=P.get('chq_no') or '', agw_kind='receipt').run().get('agw_msg')
        if dup:
            raise UserError(dup)
        out = {'ok': True}

    elif op == 'save':
        dv = need_device()
        u = dv.x_user_id
        key = ''.join([ch for ch in (P.get('key') or '') if ch.isalnum()])[:40]
        if len(key) < 16:
            raise UserError('Bad request')
        old = REC.search([('x_token', '=', key)], limit=1)
        if old:
            out = {'ok': True, 'receipt': ser_rec(old), 'again': True}
        else:
            partner = SU['res.partner'].search(client_dom(u) + [('id', '=', int(P.get('partner') or 0))], limit=1)
            if not partner:
                raise UserError('Pick a client from your list.')
            mode = P.get('mode') or ''
            if mode not in MODES:
                raise UserError('Pick Cash, Cheque or UPI.')
            d = today_day(u)
            kind = (d.x_kind or 'field') if d else ''
            if not d:
                raise UserError('First choose today in the Day tab: Field, Office or Absent. पहले Day टैब में आज का दिन चुनें।')
            if kind != 'field':
                raise UserError('Today is marked as %s - no receipts can be cut today. आज %s है, रसीद नहीं कटेगी।' % (
                    'an Office day' if kind == 'office' else 'Absent', 'ऑफिस डे' if kind == 'office' else 'छुट्टी'))
            near_note = ''
            if mode in ('cash', 'cheque'):
                rids = route_ids(d)
                if d.x_beat_ids and not on_route(partner, rids):
                    raise UserError('%s is not on today\'s route (%s). Cash and cheque only from today\'s route shops; UPI / NEFT can be taken from anyone. '
                                    'यह दुकान आज के रूट में नहीं है - कैश/चेक सिर्फ़ रूट की दुकानों से।' % (partner.name, d.x_beat_txt or ''))
                glat = float(P.get('lat') or 0)
                glng = float(P.get('lng') or 0)
                gacc = int(float(P.get('acc') or 0))
                if not (glat or glng):
                    raise UserError('Location is off. Turn on location (GPS) - cash and cheque need the shop location. लोकेशन चालू करें।')
                shop = partner.commercial_partner_id
                near = float(ICP.get_param('agw.fr.near_m') or 300)
                if shop.partner_latitude or shop.partner_longitude:
                    dist = kmd(glat, glng, shop.partner_latitude, shop.partner_longitude) * 1000
                    if dist > near + min(gacc, 200):
                        raise UserError('You are about %s from %s. Cash and cheque receipts only at the shop. Go to the shop, or take UPI / NEFT. '
                                        'आप दुकान से लगभग %s दूर हैं - कैश/चेक की रसीद दुकान पर ही कटेगी।' % (
                                            ('%s km' % round(dist / 1000.0, 1)) if dist >= 1000 else ('%s m' % int(dist)), shop.name,
                                            ('%s km' % round(dist / 1000.0, 1)) if dist >= 1000 else ('%s m' % int(dist))))
                    near_note = 'At the shop (about %s m from the saved shop location).' % int(dist)
                elif gacc and gacc <= 100:
                    shop.write({'partner_latitude': glat, 'partner_longitude': glng})
                    near_note = 'Shop location saved from this receipt (first cash/cheque receipt with GPS).'
                else:
                    near_note = 'Shop location not known yet and GPS was weak (%s m) - not saved.' % gacc
                if not d.x_beat_ids:
                    near_note += ' Day without a route (Other / local).'
            amt = round(float(P.get('amount') or 0), 2)
            if amt <= 0 or amt > 50000000:
                raise UserError('Enter the amount.')
            sig = pho = shot = ''
            if mode in ('cash', 'cheque'):
                sig, n1 = chunks_take(P.get('sig_t'))
                pho, n2 = chunks_take(P.get('ph_t'))
                if not sig or n1 != int(P.get('sig_n') or -1):
                    raise UserError('Signature did not reach the office. Please save again.')
                if not pho or n2 != int(P.get('ph_n') or -1):
                    raise UserError('Photo did not reach the office. Please save again.')
                if mode == 'cheque' and not (P.get('chq_no') or '').strip():
                    raise UserError('Enter the cheque number.')
                if mode == 'cheque' and len((P.get('chq_date') or '').strip()) < 10:
                    raise UserError('Enter the cheque date (the date written on the cheque).')
                if mode == 'cheque':
                    # 24 Dec 2026 (Lakshay): the same cheque again only after its bank return is entered
                    dup = SU['ir.actions.server'].browse(int(ICP.get_param('agw.chq.core_action_id') or 0)).with_context(
                        agw_partner=partner.id, agw_chq=P.get('chq_no') or '', agw_kind='receipt').run().get('agw_msg')
                    if dup:
                        raise UserError(dup)
            else:
                shot, n3 = chunks_take(P.get('sh_t'))
                if not shot or n3 != int(P.get('sh_n') or -1):
                    raise UserError('Payment screenshot did not reach the office. Please save again.')
            lat = float(P.get('lat') or 0)
            lng = float(P.get('lng') or 0)
            acc = int(float(P.get('acc') or 0))
            cd = (P.get('chq_date') or '')[:10]
            # 24 Dec 2026 (Lakshay): online payments are often entered days later - the date the client paid
            paid = False
            if mode == 'upi':
                tday = (now + datetime.timedelta(hours=5, minutes=30)).date()
                paid = pdate((P.get('paid_date') or '')[:10], tday)
                if paid > tday:
                    raise UserError('The payment date cannot be after today.')
                if (tday - paid).days > 60:
                    raise UserError('The payment date is more than 60 days old. Call the office.')
            vals = {'x_name': SU['ir.sequence'].next_by_code('x_agw_fr') or '/', 'x_partner_id': partner.id, 'x_collector_id': u.id,
                    'x_amount': amt, 'x_mode': mode, 'x_state': 'bank' if mode == 'upi' else 'with_collector',
                    'x_signed_at': now, 'x_lat': lat, 'x_lng': lng, 'x_geo_acc': acc,
                    'x_map': ('https://maps.google.com/?q=%s,%s' % (lat, lng)) if (lat or lng) else '',
                    'x_cheque_no': (P.get('chq_no') or '').strip()[:30], 'x_cheque_bank': (P.get('chq_bank') or '').strip()[:60],
                    'x_cheque_date': cd if len(cd) == 10 else False, 'x_paid_date': paid, 'x_utr': (P.get('utr') or '').strip()[:40],
                    'x_note': (P.get('note') or '').strip()[:300], 'x_device_id': dv.id, 'x_token': key}
            r = REC.create(vals)
            atts = []
            if sig:
                atts.append(ATT.create({'name': 'Signature %s.png' % r.x_name, 'datas': sig, 'mimetype': 'image/png',
                                        'res_model': 'x_agw_fr_receipt', 'res_id': r.id}).id)
            if pho:
                atts.append(ATT.create({'name': 'Photo %s.jpg' % r.x_name, 'datas': pho, 'mimetype': 'image/jpeg',
                                        'res_model': 'x_agw_fr_receipt', 'res_id': r.id}).id)
            if shot:
                atts.append(ATT.create({'name': 'UPI screenshot %s.jpg' % r.x_name, 'datas': shot, 'mimetype': 'image/jpeg',
                                        'res_model': 'x_agw_fr_receipt', 'res_id': r.id}).id)
            # no Odoo payment here: cash goes into the Cash book when accounts click "Received in office";
            # cheque / UPI are matched by Kalra against the bank statement, using this receipt and its proof.
            pay_txt = ''
            lines = ['Receipt %s cut by %s on the receipt app.' % (r.x_name, u.name),
                     'Client: %s. Amount: %s by %s.' % (partner.display_name, inr(amt), MODES[mode])]
            if r.x_cheque_no:
                lines.append('Cheque no. %s %s %s' % (r.x_cheque_no, r.x_cheque_bank or '', r.x_cheque_date or ''))
            if r.x_paid_date:
                lines.append('Client paid on: %s' % r.x_paid_date.strftime('%d-%m-%Y'))
            if r.x_utr:
                lines.append('UPI ref: %s' % r.x_utr)
            if r.x_map:
                lines.append('Location: %s (accuracy about %s m)' % (r.x_map, acc))
            if near_note:
                lines.append(near_note)
            r.message_post(body='\n'.join(lines) + pay_txt, attachment_ids=atts, subtype_xmlid='mail.mt_note')
            # WhatsApp receipt to the client
            when = ist(now)
            if paid and paid < (now + datetime.timedelta(hours=5, minutes=30)).date():
                when = 'paid on %s, receipt made on %s' % (paid.strftime('%d-%m-%Y'), when[:10])
            ph = wa_number(partner)
            try:
                if not ph:
                    r.write({'x_wa_client': 'No valid mobile on the client'})
                elif send_tpl('agw_field_receipt', partner, ph, [partner.name or 'Sir/Madam', inr(amt), MODES[mode], when, r.x_name, u.name]):
                    r.write({'x_wa_client': 'Sent to %s' % ph})
                else:
                    r.write({'x_wa_client': 'Pending (WhatsApp template waiting for Meta approval)'})
            except Exception as we:
                r.write({'x_wa_client': 'Failed: %s' % we})
            # alerts to Lakshay, Kalra, Vidhi
            for ap in SU['res.partner'].browse(ALERT).exists():
                try:
                    aph = wa_number(ap)
                    send_tpl('agw_field_receipt_alert', ap, aph, [r.x_name, '%s%s' % (partner.name, (', ' + partner.city) if partner.city else ''),
                                                                  inr(amt), MODES[mode], u.name, when])
                except Exception:
                    pass
            out = {'ok': True, 'receipt': ser_rec(r)}

    elif op == 'groups':
        # Lakshay 19 Dec 2026: "Data Groups" - his parties by area group (Tally group = partner tag), ledger and bills from there
        dv = need_device()
        ps = own_parties(dv.x_user_id, '')
        bal = balances(ps)
        gr = {}
        for p in ps:
            b = bal.get(p.id, 0.0)
            for c in p.category_id:
                if (c.name or '').strip().lower() in ('imprest', 'salary'):
                    continue
                g = gr.setdefault(c.id, {'id': c.id, 'name': c.name or '', 'n': 0, 'due': 0.0, 'adv': 0.0})
                if abs(b) >= 1:
                    g['n'] += 1
                if b > 0:
                    g['due'] += b
                elif b < 0:
                    g['adv'] += -b
        rows = list(gr.values())
        for g in rows:
            w = g['name'].split()
            # "100402 S DEBTOR Gurharsahi,ferozpur,faridkot" -> "Gurharsahi, ferozpur, faridkot"
            if w and w[0].isdigit():
                w = w[1:]
            while w and w[0].upper().rstrip(',') in ('S', 'SUNDRY', 'DEBTOR', 'DEBTORS'):
                w = w[1:]
            g['label'] = ', '.join([x.strip() for x in ' '.join(w).split(',') if x.strip()]) or g['name']
            g['due'] = round(g['due'], 2)
            g['adv'] = round(g['adv'], 2)
        rows.sort(key=lambda g: -g['due'])
        out = {'ok': True, 'groups': rows, 'me': dv.x_user_id.name}

    elif op == 'parties':
        dv = need_device()
        ps = own_parties(dv.x_user_id, (P.get('q') or '').strip())
        tg = int(P.get('tag') or 0)
        if tg:
            ps = ps.filtered(lambda x: tg in x.category_id.ids)
        bal = balances(ps)
        rows = [ser_party(p, bal.get(p.id, 0.0)) for p in ps]
        if (P.get('zero') or '') != '1':
            rows = [r for r in rows if abs(r['balance']) >= 1]
        srt = P.get('sort') or 'high'
        if srt == 'az':
            rows.sort(key=lambda r: r['name'].lower())
        elif srt == 'low':
            rows.sort(key=lambda r: r['balance'])
        else:
            rows.sort(key=lambda r: -r['balance'])
        due = sum([r['balance'] for r in rows if r['balance'] > 0])
        adv = sum([-r['balance'] for r in rows if r['balance'] < 0])
        wafix = len([1 for p in ps if p.x_wa_problem])
        out = {'ok': True, 'parties': rows[:400], 'n': len(rows), 'wafix': wafix, 'due': round(due, 2), 'adv': round(adv, 2), 'me': dv.x_user_id.name}

    elif op == 'ageing':
        dv = need_device()
        ps = own_parties(dv.x_user_id, (P.get('q') or '').strip())
        ag = ageing(ps)
        rows = []
        tot = [0.0] * 7
        for p in ps:
            a = ag.get(p.id)
            if not a or abs(a['total']) < 1:
                continue
            r = ser_party(p, a['total'])
            r['slabs'] = a['slabs']
            r['oldest'] = a['oldest']
            rows.append(r)
            for k in range(7):
                tot[k] += a['slabs'][k]
        srt = P.get('sort') or 'old'
        if srt == 'high':
            rows.sort(key=lambda r: -r['balance'])
        elif srt == 'az':
            rows.sort(key=lambda r: r['name'].lower())
        else:
            rows.sort(key=lambda r: (-r['oldest'], -r['balance']))
        out = {'ok': True, 'parties': rows, 'slabs': SLABS, 'totals': [round(x, 2) for x in tot], 'me': dv.x_user_id.name}

    elif op == 'ledger':
        dv = need_device()
        p = own_party(dv.x_user_id, P.get('partner'))
        d1 = pdate(P.get('from'), fy_start())
        d2 = pdate(P.get('to'), datetime.date.today())
        AML = SU['account.move.line']
        base = aml_dom([p.id])
        opening = sum(AML.search(base + [('date', '<', d1)]).mapped('balance'))
        ls = AML.search(base + [('date', '>=', d1), ('date', '<=', d2), '|', ('debit', '!=', 0), ('credit', '!=', 0)], order='date asc, id asc')
        run = opening
        rows = []
        for l in ls:
            run += l.balance
            mv = l.move_id
            typ = LABELS.get(mv.move_type) or (('Receipt' if l.credit else 'Payment') if mv.journal_id.type in ('bank', 'cash') else 'Journal')
            rows.append({'date': l.date.strftime('%d/%m/%Y'), 'type': typ, 'no': mv.name or '', 'text': (l.name or l.ref or '')[:60],
                         'dr': round(l.debit, 2), 'cr': round(l.credit, 2), 'run': round(run, 2), 'mid': mv.id,
                         'inv': mv.move_type in ('out_invoice', 'out_refund')})
        ag = ageing(p).get(p.id) or {'total': 0, 'slabs': [0] * 7, 'oldest': 0}
        out = {'ok': True, 'party': ser_party(p, run if d2 >= datetime.date.today() else sum(AML.search(base).mapped('balance'))),
               'from': d1.strftime('%Y-%m-%d'), 'to': d2.strftime('%Y-%m-%d'), 'opening': round(opening, 2),
               'dr': round(sum(ls.mapped('debit')), 2), 'cr': round(sum(ls.mapped('credit')), 2), 'closing': round(run, 2),
               'lines': rows[-500:], 'cut': max(0, len(rows) - 500), 'slabs': SLABS, 'ageing': ag}

    elif op == 'pdf':
        dv = need_device()
        u = dv.x_user_id
        p = own_party(u, P.get('partner'))
        d1 = pdate(P.get('from'), fy_start())
        d2 = pdate(P.get('to'), datetime.date.today())
        det = (P.get('detailed') or '') == '1'
        ls = SU['account.move.line'].search(aml_dom([p.id]) + [('date', '>=', d1), ('date', '<=', d2)])
        REP = SU['ir.actions.report']
        if ls:
            pdf = REP._render_qweb_pdf('agw_party_ledger.report_party_statement', ls.ids, data={'detailed': det, 'ctx_partners': p})[0]
        else:
            pdf = REP._render_qweb_pdf('agw_party_ledger.report_partner_statement', [p.id])[0]
        fname = 'Ledger%s - %s - %s to %s.pdf' % (' Detailed' if det else '', p.name, d1.strftime('%d-%m-%Y'), d2.strftime('%d-%m-%Y'))
        att = ATT.create({'name': fname, 'raw': pdf, 'mimetype': 'application/pdf', 'res_model': 'res.partner', 'res_id': p.id})
        base_url = ICP.get_param('web.base.url').rstrip('/')
        url = '%s/web/content/%s?access_token=%s&download=true' % (base_url, att.id, att.generate_access_token()[0])
        bal = sum(SU['account.move.line'].search(aml_dom([p.id])).mapped('balance'))
        wa = wa_number(p)
        text = 'Dear %s,\nYour account statement from Aggarwal Glass Works (%s to %s).\nBalance as on today: %s %s\nStatement (PDF): %s' % (
            p.name, d1.strftime('%d/%m/%Y'), d2.strftime('%d/%m/%Y'), inr(abs(bal)), 'payable by you' if bal >= 0 else 'advance with us', url)
        if (P.get('share') or '') == '1':
            p.message_post(body='Ledger statement (%s to %s) shared on WhatsApp by %s from the receipt app.' % (
                d1.strftime('%d/%m/%Y'), d2.strftime('%d/%m/%Y'), u.name), subtype_xmlid='mail.mt_note')
        if (P.get('share') or '') == 'file':
            p.message_post(body='Ledger statement (%s to %s) PDF opened for sharing by %s from the receipt app.' % (
                d1.strftime('%d/%m/%Y'), d2.strftime('%d/%m/%Y'), u.name), subtype_xmlid='mail.mt_note')
        out = {'ok': True, 'url': url, 'name': fname, 'wa': wa.replace('+', ''), 'text': text,
               'share_url': '%s/website/action/agw-share?i=%s&t=%s' % (base_url, att.id, att.access_token)}

    elif op == 'setmobile':
        # 3 Dec 2026 (Lakshay): a MISSING number can be added straight away; changing or deleting an existing number
        # only creates a request (x_agw_mob_req) that Vidhi or Kalra approve in Odoo (Accounting > Customers > Mobile Change Requests).
        # Odoo works out the WhatsApp number (x_wa_mobile) from the mobile, so the app has one field.
        dv = need_device()
        u = dv.x_user_id
        p = own_party(u, P.get('partner'))
        ph = clean_mobile(P.get('phone'))
        old_ph = p.phone or ''
        added = False
        req_no = ''
        if ph and (not old_ph or not p.x_wa_mobile):
            # missing, or a junk number that is not a mobile (e.g. "551") -> counts as adding; the old text stays in the chatter note
            p.write({'phone': ph})
            p.message_post(body='Mobile %s added by %s from the receipt app%s.' % (ph, u.name, (' (old entry "%s" was not a valid mobile)' % old_ph) if old_ph else ''), subtype_xmlid='mail.mt_note')
            wa_fixed(p, u.name)
            added = True
        elif old_ph and digits(ph)[-10:] != digits(old_ph)[-10:]:
            MR = SU['x_agw_mob_req']
            vals = {'x_partner_id': p.id, 'x_user_id': u.id, 'x_old_phone': old_ph, 'x_new_phone': ph, 'x_old_wa': p.x_wa_mobile or '',
                    'x_new_wa': '', 'x_reason': (P.get('reason') or '').strip()[:200], 'x_state': 'pending'}
            r = MR.search([('x_partner_id', '=', p.id), ('x_state', '=', 'pending')], limit=1)
            if r:
                r.write(vals)
            else:
                r = MR.create(vals)
                r.write({'x_name': 'MOB/%05d' % r.id})
                for aid in ids_param('agw.mobreq.approver_user_ids', '23,26,8'):
                    if aid == 8:
                        continue
                    r.activity_schedule('mail.mail_activity_data_todo', summary='Check mobile change: %s' % p.name,
                                        note='%s asks to change the mobile of %s: %s -> %s. Reason: %s. Approve or Reject on the request.' % (
                                            u.name, p.name, old_ph, ph or '(delete)', r.x_reason or '-'),
                                        user_id=aid)
            req_no = r.x_name or ''
        out = {'ok': True, 'phone': p.phone or '', 'wa_mobile': p.x_wa_mobile or '', 'added': added, 'request': req_no}

    elif op == 'target':
        # 4 Dec 2026 (Lakshay): before every vehicle the total balance must be down by ICP agw.fs.trip_target
        # (Sunil 30,000 / Sandeep 20,000) from the balance before the previous vehicle. Worked out by server action
        # "AGW Field Staff Calc" (ICP agw.fs.calc_action_id). App receipts count at once. No incentive shown here.
        dv = need_device()
        aid = int(ICP.get_param('agw.fs.calc_action_id') or 0)
        res = SU['ir.actions.server'].browse(aid).with_context(agw_uid=dv.x_user_id.id, agw_part='target').run() if aid else {}
        t = ((res or {}).get('agw') or {}).get('target') or {}
        lt = t.get('last_trip') or {}
        out = {'ok': True, 'target': {'per_trip': t.get('per_trip') or 0, 'balance_now': t.get('balance_now') or 0,
                                      'pending_app': t.get('pending_app') or 0, 'pending_n': t.get('pending_n') or 0,
                                      'last_date': lt.get('date') or '', 'last_before': lt.get('before'), 'required': t.get('required'),
                                      'need': t.get('need') or 0, 'ok': bool(t.get('ok'))}}

    elif op == 'bill':
        # one bill / credit note of an own party: items, PDF link (customer portal PDF, same layout as Odoo), WhatsApp text
        dv = need_device()
        u = dv.x_user_id
        mv = SU['account.move'].browse(int(P.get('move') or 0)).exists()
        if not mv or mv.move_type not in ('out_invoice', 'out_refund') or mv.state != 'posted':
            raise UserError('Bill not found.')
        p = own_party(u, mv.commercial_partner_id.id)
        # same "Invoice PDF" (report 255) that the WhatsApp bill template sends; one copy per bill, reused next time
        fname = '%s.pdf' % (mv.name or 'Bill').replace('/', '_')
        att = ATT.search([('res_model', '=', 'account.move'), ('res_id', '=', mv.id), ('name', '=', 'App - ' + fname)], limit=1)
        if att and att.create_date < mv.write_date:
            att.unlink()
            att = ATT
        if not att:
            pdf = SU['ir.actions.report']._render_qweb_pdf('account.report_invoice_with_payments', [mv.id])[0]
            att = ATT.create({'name': 'App - ' + fname, 'raw': pdf, 'mimetype': 'application/pdf', 'res_model': 'account.move', 'res_id': mv.id})
        base_url = ICP.get_param('web.base.url').rstrip('/')
        tok = att.access_token or att.generate_access_token()[0]
        url = '%s/web/content/%s?access_token=%s&download=true' % (base_url, att.id, tok)
        items = []
        for il in mv.invoice_line_ids:
            if il.display_type != 'product':
                continue
            items.append({'name': (il.product_id.display_name or il.name or '')[:70],
                          'qty': ('%g %s' % (il.quantity, il.product_uom_id.name or '')).strip(),
                          'price': round(il.price_unit, 2), 'disc': round(il.discount or 0, 1), 'total': round(il.price_total, 2)})
        kind = 'Credit Note' if mv.move_type == 'out_refund' else 'Bill'
        text = 'Dear %s,\nYour %s %s dated %s from Aggarwal Glass Works.\nAmount: %s\nPDF: %s' % (
            p.name, kind.lower(), mv.name, mv.invoice_date.strftime('%d/%m/%Y') if mv.invoice_date else '', inr(mv.amount_total), url)
        if (P.get('share') or '') == '1':
            mv.message_post(body='%s shared on WhatsApp by %s from the receipt app.' % (kind, u.name), subtype_xmlid='mail.mt_note')
        out = {'ok': True, 'bill': {'id': mv.id, 'no': mv.name or '', 'type': kind,
                                    'date': mv.invoice_date.strftime('%d/%m/%Y') if mv.invoice_date else '',
                                    'untaxed': round(mv.amount_untaxed, 2), 'tax': round(mv.amount_tax, 2), 'total': round(mv.amount_total, 2),
                                    'due': round(mv.amount_residual, 2), 'items': items, 'url': url, 'share_url': '%s/website/action/agw-share?i=%s&t=%s' % (base_url, att.id, tok), 'wa': wa_number(p).replace('+', ''), 'text': text}}

    elif op in ('sendinfo', 'sendpdf'):
        # 24 Dec 2026 (Lakshay): the PDF itself goes to the client from the company WhatsApp number (approved templates).
        # sendinfo = number, last sent, reason if it cannot go; sendpdf = send. Own parties only.
        dv = need_device()
        u = dv.x_user_id
        kind = 'bill' if P.get('move') else 'ledger'
        if kind == 'bill':
            mv = SU['account.move'].browse(int(P.get('move') or 0)).exists()
            if not mv:
                raise UserError('Bill not found.')
            own_party(u, mv.commercial_partner_id.id)
            rid = mv.id
        else:
            rid = own_party(u, P.get('partner')).id
        res = SU['ir.actions.server'].browse(int(ICP.get_param('agw.pdf.core_action_id') or 0)).with_context(
            agw_kind=kind, agw_id=rid, agw_do='send' if op == 'sendpdf' else 'info', agw_by='%s (receipt app)' % u.name).run()
        out = res['params']

    elif op == 'fixwa':
        # own parties whose bills could not go on WhatsApp (flag x_wa_problem set by actions 2008 / 2013)
        dv = need_device()
        ps = own_parties(dv.x_user_id)
        rows = []
        for p in ps:
            if p.x_wa_problem:
                r = ser_party(p, 0.0)
                r['problem'] = p.x_wa_problem
                rows.append(r)
        rows.sort(key=lambda r: r['name'].lower())
        out = {'ok': True, 'parties': rows}

    else:
        out = {'ok': False, 'error': 'Unknown request'}
except Exception as ex:
    env.cr.rollback()
    msg = '%s' % ex
    if 'NOT_APPROVED' in msg:
        out = {'ok': False, 'error': 'This phone is not approved yet.', 'code': 'not_approved'}
    else:
        out = {'ok': False, 'error': msg}
response = request.make_json_response(out, headers=[('Access-Control-Allow-Origin', '*'), ('Cache-Control', 'no-store')])
