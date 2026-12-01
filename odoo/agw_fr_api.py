# AGW Field Receipts API (website action /website/action/agw-fr-api). Built 1 Dec 2026 for Lakshay.
# Field collectors (ICP agw.fr.user_ids = Sunil 31, Sandeep 32) cut client receipts from the "AGW Receipts" Android app.
# Login = the phone's random token (param d), approved once by the admin (To-Do "Approve app device" -> WhatsApp Approve/Block).
# Cash/cheque: client signs on the phone + front-camera photo + GPS. UPI: client's payment screenshot.
# Each receipt: x_agw_fr_receipt (FR/<year>/0001) + DRAFT customer payment; WhatsApp receipt to the client; alert to
# Lakshay, Kalra, Vidhi (ICP agw.fr.alert_partner_ids). Cash/cheque stay "With collector" until accounts click "Received in office".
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
            'wa': r.x_wa_client or '', 'cheque': r.x_cheque_no or '', 'utr': r.x_utr or ''}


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
        ps = SU['res.partner'].search(dom, order='name asc', limit=40)
        out = {'ok': True, 'clients': [ser_client(p) for p in ps], 'me': dv.x_user_id.name}

    elif op == 'mine':
        dv = need_device()
        rs = REC.search([('x_collector_id', '=', dv.x_user_id.id)], order='id desc', limit=40)
        held = REC.search([('x_collector_id', '=', dv.x_user_id.id), ('x_state', '=', 'with_collector')])
        out = {'ok': True, 'receipts': [ser_rec(r) for r in rs], 'holding': inr(sum(held.mapped('x_amount'))),
               'holding_n': len(held), 'me': dv.x_user_id.name}

    elif op == 'chunk':
        need_device()
        tok = ''.join([ch for ch in (P.get('token') or '') if ch.isalnum()])[:40]
        if len(tok) < 16:
            raise UserError('Bad token')
        seq = int(P.get('seq') or 0)
        ATT.create({'name': 'fr-c-%s-%05d' % (tok, seq), 'res_model': 'x_agw_fr_receipt', 'res_id': 0, 'type': 'binary',
                    'description': P.get('data') or ''})
        out = {'ok': True, 'seq': seq}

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
            else:
                shot, n3 = chunks_take(P.get('sh_t'))
                if not shot or n3 != int(P.get('sh_n') or -1):
                    raise UserError('Payment screenshot did not reach the office. Please save again.')
            lat = float(P.get('lat') or 0)
            lng = float(P.get('lng') or 0)
            acc = int(float(P.get('acc') or 0))
            cd = (P.get('chq_date') or '')[:10]
            vals = {'x_name': SU['ir.sequence'].next_by_code('x_agw_fr') or '/', 'x_partner_id': partner.id, 'x_collector_id': u.id,
                    'x_amount': amt, 'x_mode': mode, 'x_state': 'bank' if mode == 'upi' else 'with_collector',
                    'x_signed_at': now, 'x_lat': lat, 'x_lng': lng, 'x_geo_acc': acc,
                    'x_map': ('https://maps.google.com/?q=%s,%s' % (lat, lng)) if (lat or lng) else '',
                    'x_cheque_no': (P.get('chq_no') or '').strip()[:30], 'x_cheque_bank': (P.get('chq_bank') or '').strip()[:60],
                    'x_cheque_date': cd if len(cd) == 10 else False, 'x_utr': (P.get('utr') or '').strip()[:40],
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
            # draft payment for the accounts team
            pay_txt = ''
            try:
                jid = int(ICP.get_param('agw.fr.cash_journal_id' if mode == 'cash' else 'agw.fr.bank_journal_id') or (14 if mode == 'cash' else 6))
                memo = 'Field receipt %s - %s%s collected by %s' % (r.x_name, MODES[mode],
                                                                   (' no. ' + r.x_cheque_no) if r.x_cheque_no else ((' ref ' + r.x_utr) if r.x_utr else ''), u.name)
                pay = SU['account.payment'].create({'payment_type': 'inbound', 'partner_type': 'customer',
                                                    'partner_id': partner.commercial_partner_id.id, 'amount': amt,
                                                    'date': (now + datetime.timedelta(hours=5, minutes=30)).date(),
                                                    'journal_id': jid, 'memo': memo})
                r.write({'x_payment_id': pay.id})
                pay_txt = ' Draft payment %s created.' % (pay.name or ('#%s' % pay.id))
            except Exception as pe:
                pay_txt = ' Draft payment NOT created: %s' % pe
            lines = ['Receipt %s cut by %s on the receipt app.' % (r.x_name, u.name),
                     'Client: %s. Amount: %s by %s.' % (partner.display_name, inr(amt), MODES[mode])]
            if r.x_cheque_no:
                lines.append('Cheque no. %s %s %s' % (r.x_cheque_no, r.x_cheque_bank or '', r.x_cheque_date or ''))
            if r.x_utr:
                lines.append('UPI ref: %s' % r.x_utr)
            if r.x_map:
                lines.append('Location: %s (accuracy about %s m)' % (r.x_map, acc))
            r.message_post(body='\n'.join(lines) + pay_txt, attachment_ids=atts, subtype_xmlid='mail.mt_note')
            # WhatsApp receipt to the client
            when = ist(now)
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
