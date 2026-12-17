# AGW Sales Field app API — website action /website/action/agw-sales-api (built 17 Dec 2026 for Lakshay).
# SEPARATE lead-centric app for the TOSTEM sales team (Lalit 19, Mohit 34; later Arshdeep/Rahul/Kamal). It is NOT the
# collection app (Sunil/Sandeep) and NOT the service+sales route app (agw-sv-api). Light CRM/visit app:
#   - New Lead: the same quick-form fields as Odoo's ⚡ New Lead (action 1723), created with agw_quick_lead context so the
#     existing automations build the site, link the contact, create the follow-up activity, etc.
#   - My Leads: the salesperson's own open opportunities, with stage + latest remark; search (partial + multi-word).
#   - Mark / meeting punch: open a lead -> add a remark (into the CRM remark log x_crm_lead_line_fcca4) with GPS where they
#     punched + a photo attached to the lead + optional next follow-up (sets x_agw_followup_date + a To-Do activity).
# Device onboarding mirrors the other apps (mobile -> approve To-Do). Sales users: ICP agw.sales.user_ids. Photo upload: op chunk.
P = request.params
op = (P.get('op') or '').strip()
ICP = env['ir.config_parameter'].sudo()
SU = env['crm.lead'].sudo().env
DEV = SU['x_agw_fr_device']
LEAD = SU['crm.lead']
LINE = SU['x_crm_lead_line_fcca4']
ATT = SU['ir.attachment']
PART = SU['res.partner']
CITY = SU['x_agw_city']
COLONY = SU['x_agw_colony']
now = datetime.datetime.now()
IST = datetime.timedelta(hours=5, minutes=30)
today = (now + IST).date()
out = {'ok': False}

USERS = [int(x) for x in (ICP.get_param('agw.sales.user_ids') or '19,34').split(',') if x.strip().isdigit()]
APPROVERS = [int(x) for x in (ICP.get_param('agw.sales.approver_user_ids') or '8').split(',') if x.strip().isdigit()]
PRODUCTS = [[3, 'Tostem'], [1, 'Glass Work'], [2, 'Kitchen & Wardrobe']]
PROD_TEAM = {3: 1, 1: 5, 2: 6}          # product tag -> sales team
SOURCES = ['Self scanning', 'General Refferal', 'Architect Referral', 'Walk-in', 'Exhibition', 'Online', 'WhatsApp']
TASK_TYPES = [['meeting', 'Meeting / Site Visit'], ['call', 'Call'], ['todo', 'Follow-up (To-Do)']]
PROP_TYPES = ['Residential', 'Commercial', 'Hotel/Resort', 'Project']
OPEN_EXCLUDE = [4, 13]                   # Won, Closed Unqualified


def num(v, d=0.0):
    try:
        return float(v)
    except Exception:
        return d


def digits(s):
    return ''.join([c for c in (s or '') if c.isdigit()])


def ist(d, fmt='%d-%m-%Y %I:%M %p'):
    return (d + IST).strftime(fmt) if d else ''


def dmy(d):
    return d.strftime('%d-%m-%Y') if d else ''


def mapurl(lat, lng):
    return ('https://maps.google.com/?q=%s,%s' % (lat, lng)) if (lat or lng) else ''


def gps():
    return num(P.get('lat')), num(P.get('lng')), int(num(P.get('acc')))


def device():
    tok = (P.get('d') or '').strip()
    return DEV.search([('x_token', '=', tok)], limit=1) if len(tok) >= 30 else DEV


def need_device():
    dv = device()
    if not dv or dv.x_status != 'approved' or dv.x_user_id.id not in USERS:
        raise UserError('NOT_APPROVED')
    try:
        dv.write({'x_last_seen': now})
    except Exception:
        pass
    return dv


def chunks_take(tok):
    t = ''.join([c for c in (tok or '') if c.isalnum()])[:40]
    if len(t) < 16:
        return '', 0
    parts = ATT.search([('name', '=like', 'fr-c-' + t + '-%'), ('res_model', '=', 'x_agw_fr_receipt'), ('res_id', '=', 0)], order='name asc')
    data = ''.join([p.description or '' for p in parts])
    n = len(parts)
    parts.unlink()
    return data, n


def photo(prefix, required, msg):
    data, n = chunks_take(P.get(prefix + '_t'))
    if not data or n != int(P.get(prefix + '_n') or -1):
        if required:
            raise UserError(msg)
        return ''
    return data


def attach(model, rid, name, data):
    if not data:
        return False
    return ATT.create({'name': name, 'datas': data, 'mimetype': 'image/jpeg', 'res_model': model, 'res_id': rid}).id


def lead_city(l):
    if l.x_agw_city_id:
        return l.x_agw_city_id.x_name or ''
    return l.x_studio_city or (l.city or '')


def ser_lead(l, full=False):
    r = {'id': l.id, 'name': l.contact_name or (l.partner_id.name if l.partner_id else '') or l.name or 'Lead',
         'mobile': l.phone or '', 'city': lead_city(l), 'stage': l.stage_id.name or '',
         'remark': l.x_studio_compute_latest_remarks or '', 'followup': dmy(l.x_agw_followup_date)}
    if full:
        lines = LINE.search([('x_crm_lead_id', '=', l.id)], order='x_studio_remark_timing desc, id desc', limit=12)
        r['remarks'] = [{'text': x.x_name or '', 'at': ist(x.x_studio_remark_timing) if x.x_studio_remark_timing else ''} for x in lines]
        r['site'] = ', '.join([p for p in [l.x_agw_house or '', (l.x_agw_colony_id.x_name if l.x_agw_colony_id else ''), lead_city(l), l.x_agw_pin or ''] if p])
        r['product'] = ', '.join(l.tag_ids.mapped('name'))
        r['architect'] = l.x_studio_architect.name if l.x_studio_architect else ''
        r['source'] = l.x_studio_source or ''
        r['house'] = l.x_agw_house or ''
    return r


try:
    if op == 'hello':
        out = {'ok': True, 'app': 'AGW Sales Field'}

    elif op == 'register':
        tok = (P.get('d') or '').strip()
        if len(tok) < 30:
            raise UserError('Restart the app and try again.')
        mob = digits(P.get('mobile'))[-10:]
        if len(mob) != 10:
            raise UserError('Enter your 10-digit mobile number. अपना 10 अंकों का मोबाइल नंबर लिखें।')
        dv = DEV.search([('x_token', '=', tok)], limit=1)
        if dv:
            out = {'ok': True, 'status': dv.x_status, 'name': dv.x_user_id.name or ''}
        else:
            user = None
            for uid in USERS:
                usr = SU['res.users'].with_context(active_test=False).browse(uid)
                if not usr.exists():
                    continue
                pr = usr.partner_id
                phs = digits(pr.phone)[-10:]
                was = digits(pr.x_wa_mobile or '')[-10:]
                if mob in (phs, was):
                    user = usr
                    break
            if not user:
                raise UserError('This mobile number is not in the sales app. Ask the office. यह नंबर ऐप में नहीं है, ऑफिस से कहें।')
            ua = (request.httprequest.headers.get('User-Agent') or '')[:200]
            label = (P.get('label') or '').strip()[:60] or ('Android phone' if 'Android' in ua else 'Phone')
            dv = DEV.create({'x_name': label, 'x_user_id': user.id, 'x_status': 'requested', 'x_token': tok, 'x_ua': ua, 'x_requested_at': now})
            mid = SU['ir.model'].search([('model', '=', 'x_agw_fr_device')], limit=1).id
            for uid in APPROVERS:
                SU['mail.activity'].create({'res_model_id': mid, 'res_id': dv.id, 'user_id': uid,
                                            'activity_type_id': SU.ref('mail.mail_activity_data_todo').id,
                                            'summary': 'Approve sales app device',
                                            'note': 'Sales Field app: %s wants to use the sales app on %s.' % (user.name, label),
                                            'date_deadline': today})
            out = {'ok': True, 'status': 'requested', 'name': user.name}

    elif op == 'status':
        dv = device()
        if dv and dv.x_status == 'approved' and dv.x_user_id.id not in USERS:
            out = {'ok': True, 'status': 'wrongteam', 'name': dv.x_user_id.name or ''}
        else:
            out = {'ok': True, 'status': dv.x_status if dv else 'new', 'name': dv.x_user_id.name if (dv and dv.x_user_id) else ''}

    elif op == 'chunk':
        tok = ''.join([c for c in (P.get('token') or '') if c.isalnum()])[:40]
        seq = int(num(P.get('seq')))
        data = P.get('data') or ''
        if len(tok) >= 16 and data:
            ATT.create({'name': 'fr-c-%s-%06d' % (tok, seq), 'res_model': 'x_agw_fr_receipt', 'res_id': 0, 'description': data})
        out = {'ok': True}

    elif op == 'masters':
        dv = need_device()
        cities = CITY.search_read([], ['id', 'x_name'], order='x_name asc')
        out = {'ok': True, 'me': dv.x_user_id.name, 'products': PRODUCTS, 'sources': SOURCES,
               'task_types': TASK_TYPES, 'property_types': PROP_TYPES,
               'cities': [{'id': c['id'], 'name': c['x_name']} for c in cities]}

    elif op == 'colonies':
        need_device()
        cid = int(num(P.get('city')))
        cols = COLONY.search_read([('x_city_id', '=', cid)], ['id', 'x_name'], order='x_name asc') if cid else []
        out = {'ok': True, 'colonies': [{'id': c['id'], 'name': c['x_name']} for c in cols]}

    elif op == 'leads':
        dv = need_device()
        u = dv.x_user_id
        q = (P.get('q') or '').strip()
        dom = [('user_id', '=', u.id), ('type', '=', 'opportunity'), ('stage_id', 'not in', OPEN_EXCLUDE)]
        if q:
            qd = digits(q)
            if len(qd) >= 4:
                dom += ['|', ('phone', 'ilike', qd[-10:]), ('phone_sanitized', 'ilike', qd[-10:])]
            else:
                for w in q.split()[:5]:
                    dom += ['|', '|', ('contact_name', 'ilike', w), ('partner_id.name', 'ilike', w), ('x_studio_city', 'ilike', w)]
        ls = LEAD.search(dom, order='write_date desc', limit=60)
        out = {'ok': True, 'leads': [ser_lead(l) for l in ls]}

    elif op == 'lead':
        need_device()
        l = LEAD.search([('id', '=', int(num(P.get('lead'))))], limit=1)
        if not l:
            raise UserError('Lead not found.')
        out = {'ok': True, 'lead': ser_lead(l, full=True)}

    elif op == 'new_lead':
        dv = need_device()
        u = dv.x_user_id
        mob = digits(P.get('mobile'))[-10:]
        name = (P.get('name') or '').strip()[:120]
        if len(mob) != 10:
            raise UserError('Enter the customer 10-digit mobile number.')
        if not name:
            raise UserError('Type the customer name.')
        prod = int(num(P.get('product'))) or 3
        if prod not in PROD_TEAM:
            prod = 3
        src = (P.get('source') or 'Self scanning').strip()
        if src not in SOURCES:
            src = 'Self scanning'
        pin = digits(P.get('pin'))[:6]
        city_id = int(num(P.get('city')))
        house = (P.get('house') or '').strip()[:120]
        colony_id = int(num(P.get('colony')))
        colony_new = (P.get('colony_new') or '').strip()[:80]
        if not colony_id and colony_new and city_id:
            colony_id = COLONY.create({'x_name': colony_new, 'x_city_id': city_id}).id
        prop = (P.get('property') or '').strip()
        if prop not in PROP_TYPES:
            prop = False
        fu = P.get('followup') or ''
        try:
            fu_date = datetime.datetime.strptime(fu, '%Y-%m-%d').date() if fu else (today + datetime.timedelta(days=2))
        except Exception:
            fu_date = today + datetime.timedelta(days=2)
        vals = {'contact_name': name, 'phone': mob, 'type': 'opportunity', 'user_id': u.id,
                'team_id': PROD_TEAM.get(prod, 1), 'tag_ids': [(6, 0, [prod])], 'stage_id': 6,
                'x_studio_source': src, 'x_agw_task_type': P.get('task') if P.get('task') in ('call', 'meeting', 'todo') else 'meeting',
                'x_agw_followup_date': fu_date, 'x_agw_task_note': (P.get('note') or '').strip()[:200]}
        if pin:
            vals['x_agw_pin'] = pin
        if city_id:
            vals['x_agw_city_id'] = city_id
        if colony_id:
            vals['x_agw_colony_id'] = colony_id
        if house:
            vals['x_agw_house'] = house
        if prop:
            vals['x_agw_property_type'] = prop
        lead = LEAD.with_context(agw_quick_lead=True, default_type='opportunity', mail_create_nolog=True).create(vals)
        lat, lng, acc = gps()
        pic = photo('ph', False, '')
        aid = attach('crm.lead', lead.id, 'New lead %s.jpg' % name, pic)
        if lat or lng:
            lead.message_post(body='Lead created in the app by %s. %s' % (u.name, mapurl(lat, lng)),
                              attachment_ids=[aid] if aid else [], subtype_xmlid='mail.mt_note')
        elif aid:
            lead.message_post(body='Lead created in the app by %s.' % u.name, attachment_ids=[aid], subtype_xmlid='mail.mt_note')
        out = {'ok': True, 'lead': ser_lead(lead, full=True)}

    elif op == 'remark':
        dv = need_device()
        u = dv.x_user_id
        l = LEAD.search([('id', '=', int(num(P.get('lead'))))], limit=1)
        if not l:
            raise UserError('Lead not found.')
        text = (P.get('text') or '').strip()[:400]
        if not text:
            raise UserError('Write the remark.')
        lat, lng, acc = gps()
        body = text + ((' 📍' + mapurl(lat, lng)) if (lat or lng) else '')
        seq = (LINE.search([('x_crm_lead_id', '=', l.id)], order='x_studio_sequence desc', limit=1).x_studio_sequence or 0) + 1
        LINE.create({'x_crm_lead_id': l.id, 'x_name': body, 'x_studio_remark_timing': now, 'x_studio_sequence': seq})
        try:
            l.write({'x_studio_check_in': now})
        except Exception:
            pass
        pic = photo('ph', False, '')
        aid = attach('crm.lead', l.id, 'Visit %s.jpg' % (l.contact_name or ''), pic)
        # optional next follow-up
        fu = P.get('followup') or ''
        if fu:
            try:
                fud = datetime.datetime.strptime(fu, '%Y-%m-%d').date()
                l.write({'x_agw_followup_date': fud})
                SU['mail.activity'].create({'res_model_id': SU['ir.model'].search([('model', '=', 'crm.lead')], limit=1).id,
                                            'res_id': l.id, 'user_id': u.id,
                                            'activity_type_id': SU.ref('mail.mail_activity_data_todo').id,
                                            'summary': 'Follow up: ' + (l.contact_name or ''), 'note': text, 'date_deadline': fud})
            except Exception:
                pass
        l.message_post(body='[Visit] ' + body, attachment_ids=[aid] if aid else [], subtype_xmlid='mail.mt_note')
        out = {'ok': True, 'lead': ser_lead(l, full=True)}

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
