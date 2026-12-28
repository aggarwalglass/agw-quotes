# Panel Reading App API - website action /website/action/agw-panel-api (built 22 Dec 2026 for Lakshay).
# Santosh Kumar Chandel (contact in ICP agw.pr.partner_ids, NOT an Odoo user) photographs the factory power-factor meter
# (L&T etaCON M) with: both machines ON / one machine ON / both machines OFF. The phone reads cos phi + WPF from the photo,
# he confirms, and the reading is stored in x_agw_panel_reading with the photo.
# 28 Dec 2026 (Lakshay): NO WhatsApp to him per reading any more. He gets one message a week, only if there is a problem, from
# odoo/agw_panel_daily.py, which also reminds Santosh. Here, a wrongly taken reading is answered to Santosh himself on WhatsApp.
# Phones: x_agw_fr_device, name starts "Panel App - " (approve in Phone Approvals).
P = request.params
op = (P.get('op') or '').strip()
ICP = env['ir.config_parameter'].sudo()
SU = env['x_agw_panel_reading'].sudo().env
RD = SU['x_agw_panel_reading']
DEV = SU['x_agw_fr_device']
ATT = SU['ir.attachment']
now = datetime.datetime.now()
IST = datetime.timedelta(hours=5, minutes=30)
today = (now + IST).date()
PRE = 'Panel App - '
STATES = {'both_on': 'Both machines ON', 'one_on': 'One machine ON', 'both_off': 'Both machines OFF'}


def ids(key, dflt):
    return [int(x) for x in (ICP.get_param(key) or dflt).split(',') if x.strip().isdigit()]


def digits(s):
    return ''.join([c for c in (s or '') if c.isdigit()])


def alnum(s):
    return ''.join([c for c in (s or '') if c.isalnum()])[:40]


def pf(v):
    # power factor typed / read on the phone: 0.00 - 1.00, or None when empty
    v = (v or '').strip()
    if not v:
        return None
    try:
        f = round(float(v), 2)
    except Exception:
        raise UserError('Reading must be a number like 0.98')
    if f != f or f < 0 or f > 1:
        raise UserError('Reading must be between 0 and 1.00')
    return f


def device():
    tok = (P.get('d') or '').strip()
    return DEV.search([('x_token', '=', tok), ('x_name', '=like', PRE + '%')], limit=1) if len(tok) >= 30 else DEV


def need_device():
    dv = device()
    if not dv or dv.x_status != 'approved':
        raise UserError('NOT_APPROVED')
    dv.write({'x_last_seen': now})
    return dv


def ser(r):
    return {'id': r.id, 'at': (r.x_at + IST).strftime('%d-%m-%Y %I:%M %p'), 'state': r.x_state, 'cos': r.x_cos,
            'wpf': r.x_wpf if r.x_has_wpf else None, 'alarm': r.x_alarm or '', 'low': r.x_low, 'photo': r.x_photo_url or ''}


def send_wa(text):
    # approved template "AGW Office message (any text)"; one line only (WhatsApp refuses line breaks in a variable)
    tpl = SU['whatsapp.template'].search([('template_name', '=', 'agw_office_message'), ('status', '=', 'approved')], limit=1)
    sent = 0
    for ap in SU['res.partner'].browse(ids('agw.pr.partner_ids', '26363')).exists():
        dg = digits(ap.x_wa_mobile or ap.phone)[-10:]
        if tpl and len(dg) == 10:
            comp = SU['whatsapp.composer'].with_context(active_model='res.partner', active_ids=[ap.id]).create({
                'wa_template_id': tpl.id, 'res_model': 'res.partner', 'res_ids': str([ap.id]), 'phone': '+91' + dg, 'free_text_1': text})
            comp.action_send_whatsapp_template()
            sent += 1
    return sent


try:
    MIN = float(ICP.get_param('agw.pr.min_pf') or 0.95)
    if op == 'hello':
        out = {'ok': True, 'app': 'Panel Reading'}

    elif op == 'register':
        tok = alnum(P.get('d'))
        mob = digits(P.get('mobile'))[-10:]
        if len(tok) < 30:
            raise UserError('Restart the app and try again.')
        if len(mob) != 10:
            raise UserError('Enter your 10-digit mobile number.')
        who = None
        for p in SU['res.partner'].browse(ids('agw.pr.partner_ids', '26363')).exists():
            if mob in (digits(p.phone)[-10:], digits(p.x_wa_mobile)[-10:]):
                who = p
                break
        if not who:
            raise UserError('This mobile number is not allowed in this app. Use your company number, or ask the office.')
        dv = device()
        if not dv:
            dv = DEV.create({'x_name': PRE + (who.name or '').title(), 'x_status': 'requested', 'x_token': tok,
                             'x_ua': (P.get('ua') or '')[:200], 'x_requested_at': now})
            mid = SU['ir.model'].search([('model', '=', 'x_agw_fr_device')], limit=1).id
            for uid in ids('agw.pr.approver_user_ids', '8'):
                SU['mail.activity'].create({'res_model_id': mid, 'res_id': dv.id, 'user_id': uid, 'activity_type_id': 4,
                                            'summary': 'Approve Panel Reading app phone: ' + (who.name or ''), 'date_deadline': today})
        out = {'ok': True, 'status': dv.x_status}

    elif op == 'status':
        dv = device()
        out = {'ok': True, 'status': dv.x_status if dv else 'new', 'name': dv.x_name[len(PRE):] if dv else '', 'min': MIN}

    elif op == 'chunk':
        need_device()
        tok = alnum(P.get('ref'))
        seq = int(P.get('seq') or 0)
        data = P.get('data') or ''
        if len(tok) < 16 or not data or len(data) > 20000 or seq < 0 or seq > 400:
            raise UserError('Photo piece not valid.')
        nm = 'pr-c-%s-%06d' % (tok, seq)
        if not ATT.search_count([('name', '=', nm), ('res_model', '=', 'x_agw_panel_reading'), ('res_id', '=', 0)]):
            ATT.create({'name': nm, 'res_model': 'x_agw_panel_reading', 'res_id': 0, 'description': data})
        out = {'ok': True}

    elif op == 'save':
        dv = need_device()
        ref = alnum(P.get('ref'))
        if len(ref) < 16:
            raise UserError('Restart the app and try again.')
        told = ''
        r = RD.search([('x_ref', '=', ref)], limit=1)
        if not r:
            st = P.get('state') or ''
            if st not in STATES:
                raise UserError('Choose: both ON, one ON or both OFF.')
            cos = pf(P.get('cos'))
            wpf = pf(P.get('wpf'))
            if cos is None:
                raise UserError('Main reading is missing.')
            if wpf is None and st != 'both_off':
                raise UserError('WPF reading is missing.')
            rcos = pf(P.get('rcos'))
            rwpf = pf(P.get('rwpf'))
            parts = ATT.search([('name', '=like', 'pr-c-' + ref + '-%'), ('res_model', '=', 'x_agw_panel_reading'), ('res_id', '=', 0)], order='name asc')
            pic = ''.join([p.description or '' for p in parts])
            if not parts or len(parts) != int(P.get('n') or -1):
                raise UserError('PHOTO_MISSING')
            parts.unlink()
            low = cos < MIN or (wpf is not None and wpf < MIN)
            changed = (rcos is not None and rcos != cos) or (rwpf is not None and rwpf != wpf)
            hid = (rcos is not None and rcos < MIN and cos >= MIN) or (rwpf is not None and rwpf < MIN and (wpf is None or wpf >= MIN))
            nm = '%s - %s' % ((now + IST).strftime('%d-%m-%Y %I:%M %p'), STATES[st])
            # what is wrong with the way it was taken (told to Santosh, in the app and on WhatsApp)
            alarm = alnum(P.get('alarm'))[:6]
            wrong = []
            if st != 'both_off' and alarm == 'A03':
                wrong.append('मीटर पर A03 है (मशीन बंद), पर आपने "%s" चुना है। मशीन की सही हालत चुनें।' % STATES[st])
            if st != 'both_off' and P.get('lab') == '0':
                wrong.append('फोटो में नीचे वाली लाइन पर WPF नहीं है। मीटर का तीर वाला बटन दबाएं, जब WPF लिखा आए तब फोटो लें।')
            elif changed:
                wrong.append('फोटो में नंबर %s पढ़ा गया, पर आपने cos %.2f / WPF %s लिखा है। साफ़ फोटो लेकर दोबारा भेजें।' % (
                    'cos %s / WPF %s' % (rcos if rcos is not None else '-', rwpf if rwpf is not None else '-'), cos, '%.2f' % wpf if wpf is not None else '-'))
            r = RD.create({'x_name': nm, 'x_ref': ref, 'x_at': now, 'x_state': st, 'x_cos': cos, 'x_wpf': wpf or 0.0, 'x_has_wpf': wpf is not None,
                           'x_alarm': alarm, 'x_low': low, 'x_changed': changed, 'x_by': dv.x_name[len(PRE):],
                           'x_read': 'cos %s / WPF %s' % (rcos if rcos is not None else '-', rwpf if rwpf is not None else '-'), 'x_photo': pic})
            att = ATT.create({'name': 'Panel %s.jpg' % nm.replace(':', '.'), 'datas': pic, 'mimetype': 'image/jpeg', 'res_model': 'x_agw_panel_reading', 'res_id': r.id})
            at = att.generate_access_token()[0]
            url = '%s/web/image/%s?access_token=%s' % (ICP.get_param('web.base.url'), att.id, at)
            r.write({'x_photo_url': url})
            if hid:
                r.write({'x_low': True})
            if wrong:
                told = ' '.join(wrong)
                try:
                    note = 'Told Santosh' if send_wa('Panel Reading %s: %s' % ((now + IST).strftime('%d-%m-%Y %I:%M %p'), told + ' ऐप में सही रीडिंग दोबारा डालें।')) else 'Santosh not told: no template or number'
                except Exception as ex:
                    note = 'Santosh not told: %s' % ex
                r.write({'x_alert': note[:200]})
        out = {'ok': True, 'reading': ser(r), 'told': told}

    elif op == 'list':
        need_device()
        out = {'ok': True, 'min': MIN, 'rows': [ser(r) for r in RD.search([], order='x_at desc', limit=40)]}

    else:
        out = {'ok': False, 'error': 'Unknown request'}
except Exception as ex:
    env.cr.rollback()
    msg = '%s' % ex
    code = 'not_approved' if 'NOT_APPROVED' in msg else ('photo' if 'PHOTO_MISSING' in msg else '')
    out = {'ok': False, 'code': code, 'error': {'not_approved': 'This phone is not approved yet.', 'photo': 'Photo did not upload fully. Tap Save again.'}.get(code, msg)}
response = request.make_json_response(out, headers=[('Access-Control-Allow-Origin', '*'), ('Cache-Control', 'no-store')])
