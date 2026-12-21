# Kamalpreet App API — website action /website/action/agw-kamalpreet-api (built 21 Dec 2026 for Lakshay).
# Kamalpreet Kaur (Sales Executive, NOT an Odoo user) visits architects and logs the leads she gets there.
# Location is captured at the moment she enters a lead (per-punch GPS, NOT continuous tracking).
#   - New Lead: she picks the architect she is visiting (or a general referral), fills the lead quick-form, GPS + optional photo.
#     Lead is created in Odoo CRM with x_studio_architect set and source "AR REF from Kamalpreet" / "General REF from Kamalpreet",
#     routed by product to the CRM owner (Tostem/Kitchen -> Kamal 15, Glass -> Aman 29), with agw_quick_lead automations.
#   - My Leads: the referrals she has entered (both Kamalpreet sources), newest first, with stage + latest remark.
# Device onboarding mirrors the other apps (register -> office approves the phone). She has no Odoo user, so the device is
# approved on its own (no user link). Approvers: ICP agw.kp.approver_user_ids (default 8). Photo upload: op chunk.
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

APPROVERS = [int(x) for x in (ICP.get_param('agw.kp.approver_user_ids') or '8').split(',') if x.strip().isdigit()]
PRODUCTS = [[3, 'Tostem'], [1, 'Glass Work'], [2, 'Kitchen & Wardrobe']]
PROD_TEAM = {3: 1, 1: 5, 2: 6}          # product tag -> sales team
OWNER = {3: 15, 1: 29, 2: 15}           # product tag -> CRM owner (Tostem/Kitchen -> Kamal 15, Glass -> Aman 29)
PROP_TYPES = ['Residential', 'Commercial', 'Hotel/Resort', 'Project']
ARCH_CAT = 184                          # res.partner.category "Architect"
KP_AR = 'AR REF from Kamalpreet'
KP_GEN = 'General REF from Kamalpreet'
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
    if not dv or dv.x_status != 'approved':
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
         'source': l.x_studio_source or '', 'architect': l.x_studio_architect.name if l.x_studio_architect else '',
         'remark': l.x_studio_compute_latest_remarks or '', 'followup': dmy(l.x_agw_followup_date)}
    if full:
        lines = LINE.search([('x_crm_lead_id', '=', l.id)], order='x_studio_remark_timing desc, id desc', limit=12)
        r['remarks'] = [{'text': x.x_name or '', 'at': ist(x.x_studio_remark_timing) if x.x_studio_remark_timing else ''} for x in lines]
        r['site'] = ', '.join([p for p in [l.x_agw_house or '', (l.x_agw_colony_id.x_name if l.x_agw_colony_id else ''), lead_city(l), l.x_agw_pin or ''] if p])
        r['product'] = ', '.join(l.tag_ids.mapped('name'))
        r['owner'] = l.user_id.name or ''
    return r


try:
    if op == 'hello':
        out = {'ok': True, 'app': 'Kamalpreet App'}

    elif op == 'register':
        tok = ''.join([c for c in (P.get('d') or '') if c.isalnum()])[:40]
        mob = digits(P.get('mobile'))[-10:]
        if len(tok) < 30:
            raise UserError('Bad device token.')
        if len(mob) != 10:
            raise UserError('Enter your 10-digit mobile number.')
        dv = DEV.search([('x_token', '=', tok)], limit=1)
        if dv:
            out = {'ok': True, 'status': dv.x_status, 'name': dv.x_name or ''}
        else:
            nm = (P.get('name') or '').strip()[:60]
            label = 'Kamalpreet App - ' + (nm or mob)
            ua = (P.get('ua') or '')[:120]
            dv = DEV.create({'x_name': label, 'x_status': 'requested', 'x_token': tok, 'x_ua': ua, 'x_requested_at': now})
            mid = env['ir.model'].sudo().search([('model', '=', 'x_agw_fr_device')], limit=1).id
            for uid in APPROVERS:
                try:
                    SU['mail.activity'].create({'res_model_id': mid, 'res_id': dv.id, 'user_id': uid,
                                                'summary': 'Approve Kamalpreet App phone: ' + label,
                                                'activity_type_id': 4, 'date_deadline': today})
                except Exception:
                    pass
            out = {'ok': True, 'status': 'requested', 'name': label}

    elif op == 'status':
        dv = device()
        out = {'ok': True, 'status': dv.x_status if dv else 'new', 'name': (dv.x_name if dv else '') or 'Kamalpreet'}

    elif op == 'chunk':
        tok = ''.join([c for c in (P.get('ref') or '') if c.isalnum()])[:40]
        seq = int(num(P.get('seq')))
        data = P.get('data') or ''
        if tok and data:
            ATT.create({'name': 'fr-c-%s-%06d' % (tok, seq), 'res_model': 'x_agw_fr_receipt', 'res_id': 0, 'description': data})
        out = {'ok': True}

    elif op == 'masters':
        dv = need_device()
        archs = PART.search_read([('category_id', 'in', [ARCH_CAT])], ['id', 'name'], order='name asc', limit=1500)
        cities = CITY.search_read([], ['id', 'x_name'], order='x_name asc', limit=2000)
        out = {'ok': True, 'me': dv.x_name or 'Kamalpreet', 'products': PRODUCTS, 'property_types': PROP_TYPES,
               'architects': [{'id': a['id'], 'name': a['name']} for a in archs],
               'cities': [{'id': c['id'], 'name': c['x_name']} for c in cities]}

    elif op == 'colonies':
        dv = need_device()
        cid = int(num(P.get('city')))
        cols = COLONY.search_read([('x_city_id', '=', cid)], ['id', 'x_name'], order='x_name asc', limit=400) if cid else []
        out = {'ok': True, 'colonies': [{'id': c['id'], 'name': c['x_name']} for c in cols]}

    elif op == 'leads':
        dv = need_device()
        q = (P.get('q') or '').strip()
        dom = [('x_studio_source', 'in', [KP_AR, KP_GEN]), ('type', '=', 'opportunity')]
        if q:
            qd = digits(q)
            if len(qd) >= 4:
                dom += ['|', ('phone', 'ilike', qd[-10:]), ('phone_sanitized', 'ilike', qd[-10:])]
            else:
                for w in q.split()[:3]:
                    dom += ['|', '|', ('contact_name', 'ilike', w), ('partner_id.name', 'ilike', w), ('x_studio_architect.name', 'ilike', w)]
        ls = LEAD.search(dom, order='create_date desc', limit=60)
        out = {'ok': True, 'leads': [ser_lead(l) for l in ls]}

    elif op == 'lead':
        dv = need_device()
        l = LEAD.search([('id', '=', int(num(P.get('lead'))))], limit=1)
        if not l:
            raise UserError('Lead not found.')
        out = {'ok': True, 'lead': ser_lead(l, full=True)}

    elif op == 'new_lead':
        dv = need_device()
        mob = digits(P.get('mobile'))[-10:]
        name = (P.get('name') or '').strip()[:120]
        if len(mob) != 10:
            raise UserError('Enter the customer 10-digit mobile number.')
        if not name:
            raise UserError('Type the customer name.')
        prod = int(num(P.get('product'))) or 3
        if prod not in PROD_TEAM:
            prod = 3
        mode = (P.get('mode') or 'architect').strip()
        arch_id = int(num(P.get('architect')))
        arch_new = (P.get('architect_new') or '').strip()[:120]
        if mode == 'architect' and not arch_id and arch_new:
            exist = PART.search([('name', '=', arch_new), ('category_id', 'in', [ARCH_CAT])], limit=1)
            if exist:
                arch_id = exist.id
            else:
                avals = {'name': arch_new, 'category_id': [(4, ARCH_CAT)], 'company_type': 'person'}
                amob = digits(P.get('architect_mobile'))[-10:]
                if len(amob) == 10:
                    avals['phone'] = amob
                    avals['x_wa_mobile'] = '+91' + amob
                afirm = (P.get('architect_firm') or '').strip()[:120]
                if afirm:
                    avals['company_name'] = afirm
                aaddr = (P.get('architect_address') or '').strip()[:200]
                if aaddr:
                    avals['street'] = aaddr
                arch_id = PART.create(avals).id
        if mode == 'architect' and not arch_id:
            raise UserError('Choose or type the architect you are visiting.')
        src = KP_AR if mode == 'architect' else KP_GEN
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
        vals = {'contact_name': name, 'phone': mob, 'type': 'opportunity', 'user_id': OWNER.get(prod, 15),
                'team_id': PROD_TEAM.get(prod, 1), 'tag_ids': [(6, 0, [prod])], 'stage_id': 6,
                'x_studio_source': src, 'x_agw_task_type': 'call',
                'x_agw_followup_date': fu_date, 'x_agw_task_note': (P.get('note') or '').strip()[:200]}
        if arch_id:
            vals['x_studio_architect'] = arch_id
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
        aid = attach('crm.lead', lead.id, 'KP lead %s.jpg' % name, pic)
        where = (' at architect %s' % lead.x_studio_architect.name) if lead.x_studio_architect else ''
        body = 'Lead entered in the Kamalpreet App%s.' % where
        if lat or lng:
            body += ' ' + mapurl(lat, lng)
        lead.message_post(body=body, attachment_ids=[aid] if aid else [], subtype_xmlid='mail.mt_note')
        out = {'ok': True, 'lead': ser_lead(lead, full=True)}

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
