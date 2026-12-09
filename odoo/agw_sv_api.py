# AGW Service + Sales field app API — website action /website/action/agw-sv-api (built 9 Dec 2026 for Lakshay).
# SEPARATE app from the Sunil/Sandeep collection app (that one is agw-fd-api, untouched). Shares the x_agw_fd_* models so the
# office sees everyone in one place, but this is its own app + API for the TOSTEM service team (Ashish, Arshdeep, Santosh, Bunty)
# and sales team (Mohit, Lalit). Team per user: ICP agw.sv.user_team = {"34":"sales",...}. Start from ANYWHERE (no zone). Bike
# km x ICP agw.sv.bike_rate (Rs 3) + actual expenses. Each visit: pick a client, an outcome (service or sales set), a remark, a
# photo, GPS. SALES visits link to the client's CRM lead and store the remark; the remark is written into the lead's CRM remark
# log ONLY when ICP agw.sv.crm_push = "1" (OFF until Monday 15 Dec go-live). Photo upload reuses the receipts API (2162 op chunk).
P = request.params
op = (P.get('op') or '').strip()
ICP = env['ir.config_parameter'].sudo()
SU = env['x_agw_fd_day'].sudo().env
DEV = SU['x_agw_fr_device']
DAY = SU['x_agw_fd_day']
VIS = SU['x_agw_fd_visit']
FUEL = SU['x_agw_fd_fuel']
ATT = SU['ir.attachment']
LEAD = SU['crm.lead']
now = datetime.datetime.now()
IST = datetime.timedelta(hours=5, minutes=30)
today = (now + IST).date()
out = {'ok': False}
VEH = {'bike': 'Bike', 'car': 'Car', 'bus': 'Bus', 'other': 'Other'}
OUTC = {
    'service': [('done', 'Done'), ('pending', 'Pending'), ('part', 'Part needed'), ('measure', 'Measurement'),
                ('revisit', 'Revisit needed'), ('not_met', 'Customer not available')],
    'sales': [('met', 'Met client'), ('measure', 'Measurement done'), ('quote', 'Quote given'), ('order', 'Order confirmed'),
              ('followup', 'Follow-up'), ('not_met', 'Not available')],
}

try:
    TEAMMAP = json.loads(ICP.get_param('agw.sv.user_team') or '{}')
except Exception:
    TEAMMAP = {}
USERS = [int(k) for k in TEAMMAP if str(k).isdigit()]
CRM_PUSH = (ICP.get_param('agw.sv.crm_push') or '0') == '1'
RATE = float(ICP.get_param('agw.sv.bike_rate') or 3)
APPROVERS = [int(x) for x in (ICP.get_param('agw.sv.approver_user_ids') or '8').split(',') if x.strip().isdigit()]


def team_of(u):
    return TEAMMAP.get(str(u.id), 'service')


def outc_map(tm):
    return dict(OUTC.get(tm, OUTC['service']))


def num(v, d=0.0):
    try:
        return float(v)
    except Exception:
        return d


def ist(d, fmt='%I:%M %p'):
    return (d + IST).strftime(fmt) if d else ''


def mapurl(lat, lng):
    return ('https://maps.google.com/?q=%s,%s' % (lat, lng)) if (lat or lng) else ''


def gps():
    return num(P.get('lat')), num(P.get('lng')), int(num(P.get('acc')))


def device():
    tok = (P.get('d') or '').strip()
    if len(tok) < 30:
        return DEV
    return DEV.search([('x_token', '=', tok)], limit=1)


def need_device():
    dv = device()
    if not dv or dv.x_status != 'approved' or dv.x_user_id.id not in USERS:
        raise UserError('NOT_APPROVED')
    return dv


def chunks_take(tok):
    t = ''.join([ch for ch in (tok or '') if ch.isalnum()])[:40]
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


def attach(model, rec, name, data):
    if not data:
        return False
    return ATT.create({'name': name, 'datas': data, 'mimetype': 'image/jpeg', 'res_model': model, 'res_id': rec.id}).id


def open_day(u):
    return DAY.search([('x_user_id', '=', u.id), ('x_state', '=', 'open')], order='id desc', limit=1)


def close_old(u):
    for d in DAY.search([('x_user_id', '=', u.id), ('x_state', '=', 'open'), ('x_date', '<', today)]):
        fl = (d.x_flags or '')
        fl += ('\n' if fl else '') + 'Day was not ended in the app.'
        d.write({'x_state': 'auto', 'x_flags': fl})


def last_close(u, vehicle):
    d = DAY.search([('x_user_id', '=', u.id), ('x_vehicle', '=', vehicle), ('x_end_reading', '>', 0)], order='x_end_at desc, id desc', limit=1)
    return d.x_end_reading if d else 0


def own_dom(u):
    return [('agw_salesperson_ids', 'in', [u.id]), ('active', '=', True)]


def ser_visit(v):
    tm = team_of(v.x_user_id)
    return {'id': v.id, 'client': v.x_partner_id.name or '', 'pid': v.x_partner_id.id,
            'in': ist(v.x_in_at), 'out': ist(v.x_out_at) if v.x_out_at else '', 'outcome': v.x_outcome or '',
            'outcome_txt': outc_map(tm).get(v.x_outcome or '', ''), 'remark': v.x_remark or ''}


def recount(d):
    d.write({'x_visits_n': VIS.search_count([('x_day_id', '=', d.id)])})


def ser_day(d):
    if not d:
        return None
    vs = VIS.search([('x_day_id', '=', d.id)], order='x_in_at asc, id asc')
    return {'id': d.id, 'date': d.x_date.strftime('%d-%m-%Y') if d.x_date else '', 'state': d.x_state, 'team': d.x_team or '',
            'vehicle': d.x_vehicle or '', 'vehicle_txt': VEH.get(d.x_vehicle or '', ''),
            'home': ist(d.x_home_at) if d.x_home_at else '', 'start': ist(d.x_start_at), 'start_reading': d.x_start_reading or 0,
            'end': ist(d.x_end_at) if d.x_end_at else '', 'km': d.x_km or 0, 'total': round(d.x_total or 0, 2),
            'flags': d.x_flags or '', 'visits': [ser_visit(v) for v in vs]}


try:
    if op == 'hello':
        out = {'ok': True, 'app': 'AGW Service & Sales'}

    elif op == 'register':
        tok = (P.get('d') or '').strip()
        if len(tok) < 30:
            raise UserError('Restart the app and try again.')
        mob = ''.join([c for c in (P.get('mobile') or '') if c.isdigit()])[-10:]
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
                phs = ''.join([c for c in (pr.phone or '') if c.isdigit()])[-10:]
                was = ''.join([c for c in (pr.x_wa_mobile or '') if c.isdigit()])[-10:]
                if mob in (phs, was):
                    user = usr
                    break
            if not user:
                raise UserError('This mobile number is not allowed in the field app. Ask the office. यह नंबर ऐप में नहीं है, ऑफिस से कहें।')
            ua = (request.httprequest.headers.get('User-Agent') or '')[:200]
            label = (P.get('label') or '').strip()[:60] or ('Android phone' if 'Android' in ua else 'Phone')
            dv = DEV.create({'x_name': label, 'x_user_id': user.id, 'x_status': 'requested', 'x_token': tok, 'x_ua': ua, 'x_requested_at': now})
            mid = SU['ir.model'].search([('model', '=', 'x_agw_fr_device')], limit=1).id
            team = team_of(user)
            for uid in APPROVERS:
                SU['mail.activity'].create({'res_model_id': mid, 'res_id': dv.id, 'user_id': uid,
                                            'activity_type_id': SU.ref('mail.mail_activity_data_todo').id,
                                            'summary': 'Approve field app device',
                                            'note': 'Field app (%s): %s wants to use the service/sales app on %s.' % (team, user.name, label),
                                            'date_deadline': today})
            out = {'ok': True, 'status': 'requested', 'name': user.name}

    elif op == 'status':
        tok = (P.get('d') or '').strip()
        dv = DEV.search([('x_token', '=', tok)], limit=1) if len(tok) >= 30 else DEV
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

    elif op == 'state':
        dv = need_device()
        u = dv.x_user_id
        close_old(u)
        d = open_day(u) or DAY.search([('x_user_id', '=', u.id), ('x_date', '=', today)], order='id desc', limit=1)
        if d and d.x_state == 'open':
            recount(d)
        tm = team_of(u)
        hist = DAY.search([('x_user_id', '=', u.id), ('x_state', '!=', 'open')], order='x_date desc, id desc', limit=8)
        out = {'ok': True, 'me': u.name, 'team': tm, 'day': ser_day(d), 'rate': RATE,
               'outcomes': OUTC.get(tm, OUTC['service']), 'crm_push': CRM_PUSH,
               'last_close': {k: last_close(u, k) for k in VEH},
               'history': [{'date': h.x_date.strftime('%d-%m-%Y') if h.x_date else '', 'km': h.x_km or 0,
                            'visits': h.x_visits_n or 0, 'total': round(h.x_total or 0, 2), 'state': h.x_state} for h in hist]}

    elif op == 'clients':
        dv = need_device()
        u = dv.x_user_id
        q = (P.get('q') or '').strip()
        scope = P.get('scope') or 'all'
        base = own_dom(u) if scope == 'mine' else [('active', '=', True)]
        if q:
            qd = ''.join([c for c in q if c.isdigit()])
            if len(qd) >= 4:
                dom = base + ['|', ('phone', 'ilike', qd[-10:]), ('phone_sanitized', 'ilike', qd[-10:])]
            else:
                dom = list(base)
                for w in q.split()[:5]:
                    dom += ['|', ('name', 'ilike', w), ('city', 'ilike', w)]
        else:
            dom = base
        ps = SU['res.partner'].search(dom, order='name asc', limit=50)
        d = open_day(u)
        seen = set(VIS.search([('x_day_id', '=', d.id)]).mapped('x_partner_id').ids) if d else set()
        rows = [{'id': p.id, 'name': p.name or '', 'city': p.city or '', 'done': p.id in seen} for p in ps]
        rows.sort(key=lambda r: (r['done'], (r['city'] or '').lower(), r['name'].lower()))
        out = {'ok': True, 'clients': rows, 'scope': scope, 'has_own': bool(SU['res.partner'].search_count(own_dom(u)))}

    elif op == 'start':
        dv = need_device()
        u = dv.x_user_id
        close_old(u)
        key = ''.join([ch for ch in (P.get('key') or '') if ch.isalnum()])[:40]
        old = DAY.search([('x_token', '=', key)], limit=1) if len(key) >= 16 else DAY
        if old:
            out = {'ok': True, 'day': ser_day(old), 'again': True}
        elif open_day(u):
            raise UserError('Your day is already running. End it first.')
        else:
            veh = P.get('vehicle') or ''
            if veh not in VEH:
                raise UserError('Pick the vehicle.')
            reading = int(num(P.get('reading')))
            need_meter = veh in ('bike', 'car')
            if need_meter and reading <= 0:
                raise UserError('Type the opening meter reading. मीटर रीडिंग लिखें।')
            pic = photo('ph', need_meter, 'Take the photo of the meter. मीटर की फोटो लें।')
            flags = []
            lc = last_close(u, veh) if need_meter else 0
            if need_meter and lc and reading < lc:
                raise UserError('Opening reading %s is less than your last closing reading %s.' % (reading, lc))
            lat, lng, acc = gps()
            hlat, hlng = num(P.get('home_lat')), num(P.get('home_lng'))
            hat = False
            try:
                hs = int(float(P.get('home_at') or 0))
                if hs > 0:
                    hat = datetime.datetime(1970, 1, 1) + datetime.timedelta(seconds=hs)
            except Exception:
                hat = False
            d = DAY.create({'x_name': '%s · %s' % (u.name, today.strftime('%d-%m-%Y')), 'x_user_id': u.id, 'x_date': today,
                            'x_state': 'open', 'x_team': team_of(u), 'x_vehicle': veh, 'x_beat_txt': 'Service/Sales',
                            'x_start_at': now, 'x_start_reading': reading, 'x_start_lat': lat, 'x_start_lng': lng,
                            'x_start_acc': acc, 'x_start_map': mapurl(lat, lng), 'x_home_at': hat, 'x_home_lat': hlat,
                            'x_home_lng': hlng, 'x_home_map': mapurl(hlat, hlng) if hat else False,
                            'x_device_id': dv.id, 'x_token': key, 'x_flags': '\n'.join(flags) or False})
            aid = attach('x_agw_fd_day', d, 'Opening meter %s %s.jpg' % (reading, today.strftime('%d-%m-%Y')), pic)
            d.message_post(body='Day started by %s (%s) at %s. %s. Opening meter: %s. %s' % (
                u.name, team_of(u), ist(now), VEH[veh], reading or '-', mapurl(lat, lng) or 'no GPS'),
                attachment_ids=[aid] if aid else [], subtype_xmlid='mail.mt_note')
            out = {'ok': True, 'day': ser_day(d)}

    elif op == 'visit_in':
        dv = need_device()
        u = dv.x_user_id
        d = open_day(u)
        if not d:
            raise UserError('Start your day first.')
        key = ''.join([ch for ch in (P.get('key') or '') if ch.isalnum()])[:40]
        old = VIS.search([('x_token', '=', key)], limit=1) if len(key) >= 16 else VIS
        if old:
            out = {'ok': True, 'visit': ser_visit(old), 'again': True}
        else:
            run = VIS.search([('x_day_id', '=', d.id), ('x_out_at', '=', False)], limit=1)
            if run:
                raise UserError('Finish the visit at %s first.' % run.x_partner_id.name)
            p = SU['res.partner'].search([('id', '=', int(num(P.get('partner')))), ('active', '=', True)], limit=1)
            if not p:
                raise UserError('Pick a client.')
            lat, lng, acc = gps()
            if not (lat or lng):
                raise UserError('Location is off. Turn on location (GPS) and try again. लोकेशन चालू करें।')
            lead = LEAD.search(['|', ('partner_id', '=', p.id), ('partner_id', 'child_of', p.commercial_partner_id.id),
                                ('user_id', '=', u.id)], order='id desc', limit=1) if team_of(u) == 'sales' else LEAD
            v = VIS.create({'x_name': '%s · %s' % (p.name, today.strftime('%d-%m-%Y')), 'x_day_id': d.id, 'x_user_id': u.id,
                            'x_partner_id': p.id, 'x_in_at': now, 'x_in_lat': lat, 'x_in_lng': lng, 'x_in_acc': acc,
                            'x_in_map': mapurl(lat, lng), 'x_lead_id': lead.id if lead else False, 'x_token': key or False})
            recount(d)
            out = {'ok': True, 'visit': ser_visit(v)}

    elif op == 'visit_out':
        dv = need_device()
        u = dv.x_user_id
        tm = team_of(u)
        v = VIS.search([('id', '=', int(num(P.get('visit')))), ('x_user_id', '=', u.id)], limit=1)
        if not v:
            raise UserError('Visit not found.')
        if v.x_out_at:
            out = {'ok': True, 'visit': ser_visit(v), 'again': True}
        else:
            oc = P.get('outcome') or ''
            if oc not in outc_map(tm):
                raise UserError('Pick what happened at the visit.')
            remark = (P.get('remark') or '').strip()[:300]
            lat, lng, acc = gps()
            pic = photo('ph', False, '')
            v.write({'x_outcome': oc, 'x_remark': remark, 'x_out_at': now, 'x_out_lat': lat, 'x_out_lng': lng,
                     'x_out_acc': acc, 'x_out_map': mapurl(lat, lng)})
            aid = attach('x_agw_fd_visit', v, 'Visit %s.jpg' % (v.x_partner_id.name or ''), pic)
            v.message_post(body='%s: %s%s' % (outc_map(tm).get(oc, oc), remark, (' ' + mapurl(lat, lng)) if lat else ''),
                           attachment_ids=[aid] if aid else [], subtype_xmlid='mail.mt_note')
            # sales: write the remark into the lead's CRM remark log — only when CRM push is ON (from go-live)
            if tm == 'sales' and remark and v.x_lead_id and CRM_PUSH and not v.x_crm_pushed:
                try:
                    SU['x_crm_lead_line_fcca4'].create({'x_crm_lead_id': v.x_lead_id.id, 'x_name': '[Visit] ' + remark,
                                                        'x_studio_remark_timing': now})
                    v.write({'x_crm_pushed': True})
                except Exception:
                    pass
            if v.x_day_id:
                recount(v.x_day_id)
            out = {'ok': True, 'visit': ser_visit(v)}

    elif op == 'visit_cancel':
        dv = need_device()
        v = VIS.search([('id', '=', int(num(P.get('visit')))), ('x_user_id', '=', dv.x_user_id.id), ('x_out_at', '=', False)], limit=1)
        if v:
            d = v.x_day_id
            v.unlink()
            if d:
                recount(d)
        out = {'ok': True}

    elif op == 'track':
        dv = need_device()
        u = dv.x_user_id
        PT = SU['x_agw_fd_point']
        d = open_day(u) or DAY.search([('x_user_id', '=', u.id), ('x_date', '=', today)], order='id desc', limit=1)
        if not d:
            out = {'ok': True, 'saved': 0, 'noday': True}
        else:
            last = PT.search([('x_day_id', '=', d.id)], order='x_at desc, id desc', limit=1)
            lastt = last.x_at if last else (d.x_home_at or (d.x_start_at - datetime.timedelta(minutes=10) if d.x_start_at else False))
            rows = []
            for chunk in (P.get('pts') or '').split(';')[:200]:
                f = chunk.split(',')
                if len(f) < 4:
                    continue
                try:
                    at = datetime.datetime(1970, 1, 1) + datetime.timedelta(seconds=int(float(f[0])))
                    lat, lng = float(f[1]), float(f[2])
                except Exception:
                    continue
                if not (5 < lat < 40 and 65 < lng < 100):
                    continue
                if lastt and at <= lastt:
                    continue
                if at > now + datetime.timedelta(minutes=10):
                    continue
                rows.append({'x_day_id': d.id, 'x_user_id': u.id, 'x_at': at, 'x_lat': lat, 'x_lng': lng, 'x_acc': int(num(f[3])),
                             'x_speed': round(num(f[4]) if len(f) > 4 else 0, 1), 'x_mock': (len(f) > 5 and f[5] == '1')})
                lastt = at
            if rows:
                PT.create(rows)
                d.write({'x_gps_n': (d.x_gps_n or 0) + len(rows), 'x_gps_last': rows[-1]['x_at']})
            out = {'ok': True, 'saved': len(rows)}

    elif op == 'end':
        dv = need_device()
        u = dv.x_user_id
        d = open_day(u)
        if not d:
            raise UserError('No day is running.')
        run = VIS.search([('x_day_id', '=', d.id), ('x_out_at', '=', False)], limit=1)
        if run:
            raise UserError('Finish the visit at %s first.' % run.x_partner_id.name)
        veh = d.x_vehicle
        need_meter = veh in ('bike', 'car')
        reading = int(num(P.get('reading')))
        if need_meter and reading <= 0:
            raise UserError('Type the closing meter reading. मीटर रीडिंग लिखें।')
        if need_meter and reading < (d.x_start_reading or 0):
            raise UserError('Closing reading %s is less than the opening %s.' % (reading, d.x_start_reading))
        pic = photo('ph', need_meter, 'Take the photo of the meter. मीटर की फोटो लें।')
        lat, lng, acc = gps()
        km = (reading - (d.x_start_reading or 0)) if need_meter else 0
        rate = RATE if veh == 'bike' else 0.0
        food = round(num(P.get('food')), 2)
        bus = round(num(P.get('bus')), 2) if veh in ('bus', 'other') else 0.0
        auto = round(num(P.get('auto')), 2)
        hotel = round(num(P.get('hotel')), 2)
        other = round(num(P.get('other')), 2)
        kma = round(km * rate, 2)
        total = round(kma + food + bus + auto + hotel + other, 2)
        flags = [f for f in (d.x_flags or '').split('\n') if f.strip()]
        if hotel and not P.get('hb_t'):
            flags.append('Hotel amount without a bill photo.')
        d.write({'x_state': 'ended', 'x_end_at': now, 'x_end_reading': reading, 'x_end_lat': lat, 'x_end_lng': lng,
                 'x_end_acc': acc, 'x_end_map': mapurl(lat, lng), 'x_km': km, 'x_rate': rate, 'x_km_amount': kma,
                 'x_food': food, 'x_bus': bus, 'x_auto': auto, 'x_hotel': hotel, 'x_other': other,
                 'x_other_note': (P.get('other_note') or '').strip()[:120], 'x_total': total, 'x_flags': '\n'.join(flags) or False})
        recount(d)
        atts = [a for a in [attach('x_agw_fd_day', d, 'Closing meter %s.jpg' % reading, pic),
                            attach('x_agw_fd_day', d, 'Hotel bill.jpg', photo('hb', False, ''))] if a]
        d.message_post(body='Day ended at %s. Closing meter %s, km %s. Expenses: km Rs %s, food Rs %s, auto Rs %s, hotel Rs %s, other Rs %s. Total Rs %s.' % (
            ist(now), reading or '-', km, kma, food, auto, hotel, other, total), attachment_ids=atts, subtype_xmlid='mail.mt_note')
        out = {'ok': True, 'day': ser_day(d)}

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
