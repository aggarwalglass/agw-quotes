# AGW Field Day API (website action /website/action/agw-fd-api). Built 5 Dec 2026 for Lakshay.
# Field staff (ICP agw.fd.user_ids = Sunil 31, Sandeep 32) run their working day from the "AGW Receipts" app (Day tab):
#   start day: vehicle + beat(s) (one or two) + opening meter NUMBER and PHOTO, GPS must be inside an allowed start place
#   (ICP agw.fd.zones, per user: Sandeep only Bathinda; Sunil Goniana Mandi or Bathinda), visits: check in at a client
#   (own clients, beat shops first) and check out with an outcome from dropdowns (payment / promise / cheque ready / order /
#   no order / not met) + counter photo, diesel fills (company car: amount, litres, meter, pump slip photo),
#   end day: closing meter number + photo (Sandeep only inside Bathinda, ICP agw.fd.end_zones) + expenses
#   (food = actual amount typed, NOT a fixed allowance; bike = km x ICP agw.fd.bike_rate (Rs 3); car = diesel at actual).
# Same phone approval and photo upload (op chunk) as the receipts API (action 2162, /website/action/agw-fr-api).
# Records: x_agw_fd_day / x_agw_fd_visit / x_agw_fd_fuel / x_agw_fd_beat. Vidhi / Kalra approve days in Odoo
# (Accounting > Customers > Field Tracking > Field Days, actions 2520 / 2521).
# 19 Dec 2026 (Lakshay OK'd the one-app system): the app opens on a forced choice for today - Field / Office / Absent
#   (ops office / absent / office_end; start = field). Each choice marks Odoo Attendance (hr.attendance) for the
#   employee (ICP agw.fd.employee_ids): field = check in at Start day (or at the home punch), check out at End day;
#   office = check in now, check out with "End office day" (or 7 PM that day if left open); absent = no attendance +
#   WhatsApp (template agw_field_day_alert) to ICP agw.fd.alert_partner_ids (Lakshay, Vidhi). x_agw_fd_day.x_kind.
#   Receipt rules (in the receipts API, action 2162): office / absent day = no receipts; field day = cash and cheque only
#   for shops on today's route and only near the shop; UPI / NEFT any own shop.
# GET only (Odoo refuses outside POST).
P = request.params
op = (P.get('op') or '').strip()
ICP = env['ir.config_parameter'].sudo()
SU = env['x_agw_fd_day'].sudo().env
DEV = SU['x_agw_fr_device']
DAY = SU['x_agw_fd_day']
VIS = SU['x_agw_fd_visit']
FUEL = SU['x_agw_fd_fuel']
BEAT = SU['x_agw_fd_beat']
PT = SU['x_agw_fd_point']
ATT = SU['ir.attachment']
now = datetime.datetime.now()
IST = datetime.timedelta(hours=5, minutes=30)
today = (now + IST).date()
out = {'ok': False}
VEH = {'bike': 'Bike', 'car': 'Company car', 'bus': 'Bus', 'other': 'Other'}
DSTATES = {'open': 'Day running', 'ended': 'Ended - to check', 'auto': 'Not ended (auto closed)', 'approved': 'Approved', 'rejected': 'Rejected'}
KINDS = {'field': 'Field day', 'office': 'Office day', 'absent': 'Absent'}
OUTC = {'paid': 'Payment received', 'promise': 'Promise to pay', 'cheque': 'Cheque ready - collect', 'order': 'Order',
        'no_order': 'No order', 'not_met': 'Not met'}


def ids_param(key, default):
    return [int(x) for x in (ICP.get_param(key) or default).split(',') if x.strip().isdigit()]


USERS = ids_param('agw.fd.user_ids', '31,32')


def jparam(key, default):
    try:
        return json.loads(ICP.get_param(key) or default)
    except Exception:
        return json.loads(default)


def num(v, default=0.0):
    try:
        return float(v)
    except Exception:
        return default


def ist(d, fmt='%d-%m-%Y %I:%M %p'):
    if not d:
        return ''
    return (d + IST).strftime(fmt)


def km_between(lat1, lng1, lat2, lng2):
    # flat-earth distance, good to a few metres over 50 km in Punjab (cos 30.2 deg = 0.864)
    dy = (lat1 - lat2) * 111.32
    dx = (lng1 - lng2) * 111.32 * 0.864
    return (dx * dx + dy * dy) ** 0.5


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


def gps():
    lat = num(P.get('lat'))
    lng = num(P.get('lng'))
    acc = int(num(P.get('acc')))
    return lat, lng, acc


def mapurl(lat, lng):
    return ('https://maps.google.com/?q=%s,%s' % (lat, lng)) if (lat or lng) else ''


def zone_check(u, key, what, what_hi):
    """Returns the place name, or raises when the phone is outside every allowed place for this user."""
    zones = jparam(key, '{}').get(str(u.id))
    lat, lng, acc = gps()
    if not zones:
        return ''
    if not (lat or lng):
        raise UserError('Location is off. Turn on location (GPS) and try again. लोकेशन चालू करें।')
    best, bestd = None, 99999.0
    for z in zones:
        d = km_between(lat, lng, z['lat'], z['lng'])
        if d < bestd:
            best, bestd = z, d
        if d * 1000 <= z['r'] + min(acc, 300):
            return z['name']
    names = ' / '.join([z['name'] for z in zones])
    raise UserError('%s is allowed only from %s. You are about %s km from %s. '
                    '%s सिर्फ़ %s से ही होगी। आप %s से लगभग %s किमी दूर हैं।' % (what, names, int(round(bestd)), best['name'], what_hi, names, best['name'], int(round(bestd))))


def emp_of(u):
    eid = jparam('agw.fd.employee_ids', '{}').get(str(u.id))
    return SU['hr.employee'].browse(int(eid)).exists() if eid else SU['hr.employee']


def att_close_open(emp, before):
    """An attendance left open from an earlier day is closed at 7 PM IST of its day (or 1 minute after check in)."""
    for a in SU['hr.attendance'].search([('employee_id', '=', emp.id), ('check_out', '=', False)]):
        d0 = (a.check_in + IST).date()
        seven = datetime.datetime(d0.year, d0.month, d0.day, 13, 30)
        co = seven if seven > a.check_in else a.check_in + datetime.timedelta(minutes=1)
        if co > before:
            co = max(a.check_in + datetime.timedelta(minutes=1), before - datetime.timedelta(minutes=1))
        a.write({'check_out': co})


def att_in(u, d, at, lat, lng):
    emp = emp_of(u)
    if not emp:
        return False
    try:
        att_close_open(emp, at)
        vals = {'employee_id': emp.id, 'check_in': at}
        if lat or lng:
            vals.update({'in_latitude': lat, 'in_longitude': lng})
        a = SU['hr.attendance'].create(vals)
        d.write({'x_att_id': a.id})
        return a
    except Exception as ae:
        d.message_post(body='Attendance could not be marked: %s' % ae, subtype_xmlid='mail.mt_note')
        return False


def att_out(d, at, lat, lng):
    a = d.x_att_id
    if not a or a.check_out:
        return
    try:
        vals = {'check_out': max(at, a.check_in + datetime.timedelta(minutes=1))}
        if lat or lng:
            vals.update({'out_latitude': lat, 'out_longitude': lng})
        a.write(vals)
    except Exception as ae:
        d.message_post(body='Attendance check out failed: %s' % ae, subtype_xmlid='mail.mt_note')


def wa_number(p):
    dg = ''.join([c for c in (p.x_wa_mobile or p.phone or '') if c.isdigit()])
    if len(dg) == 12 and dg.startswith('91'):
        dg = dg[2:]
    if len(dg) == 11 and dg.startswith('0'):
        dg = dg[1:]
    return ('+91' + dg) if len(dg) == 10 else ''


def alert(u, status, detail):
    """WhatsApp to Lakshay and Vidhi (template agw_field_day_alert); also a note on the owner side if WhatsApp fails."""
    tpl = SU['whatsapp.template'].search([('template_name', '=', 'agw_field_day_alert'), ('status', '=', 'approved')], limit=1)
    sent = 0
    for ap in SU['res.partner'].browse(ids_param('agw.fd.alert_partner_ids', '2688,27447')).exists():
        ph = wa_number(ap)
        if not tpl or not ph:
            continue
        try:
            comp = SU['whatsapp.composer'].with_context(active_model='res.partner', active_ids=[ap.id]).create({
                'wa_template_id': tpl.id, 'res_model': 'res.partner', 'res_ids': str([ap.id]), 'phone': ph,
                'free_text_1': u.name or '', 'free_text_2': today.strftime('%A %d-%m-%Y'), 'free_text_3': status, 'free_text_4': detail})
            comp.action_send_whatsapp_template()
            sent += 1
        except Exception:
            pass
    return sent


def today_day(u):
    return DAY.search([('x_user_id', '=', u.id), ('x_date', '=', today)], order='id desc', limit=1)


def open_day(u):
    return DAY.search([('x_user_id', '=', u.id), ('x_state', '=', 'open')], order='id desc', limit=1)


def close_old(u):
    # a day left running from an earlier date is closed as "Not ended" (no closing reading -> nothing paid until checked)
    for d in DAY.search([('x_user_id', '=', u.id), ('x_state', '=', 'open'), ('x_date', '<', today)]):
        flags = (d.x_flags or '')
        flags += ('\n' if flags else '') + 'Day was not ended in the app.'
        d.write({'x_state': 'auto', 'x_flags': flags})
        att_out(d, d.x_gps_last or d.x_start_at or now, 0, 0)
        d.message_post(body='Day not ended in the app - closed automatically.', subtype_xmlid='mail.mt_note')


def last_close(u, vehicle):
    d = DAY.search([('x_user_id', '=', u.id), ('x_vehicle', '=', vehicle), ('x_end_reading', '>', 0)], order='x_end_at desc, id desc', limit=1)
    return d.x_end_reading if d else 0


def default_vehicle(u):
    d = DAY.search([('x_user_id', '=', u.id)], order='id desc', limit=1)
    if d and d.x_vehicle:
        return d.x_vehicle
    return {'31': 'car', '32': 'bike'}.get(str(u.id), 'bike')


def ser_beat(b):
    return {'id': b.id, 'code': b.x_code or '', 'name': b.x_name or '', 'towns': b.x_towns or '', 'km': [b.x_km_min or 0, b.x_km_max or 0],
            'shops': len(b.x_partner_ids)}


def ser_visit(v):
    return {'id': v.id, 'client': v.x_partner_id.name or '', 'city': v.x_partner_id.city or '', 'pid': v.x_partner_id.id,
            'in': ist(v.x_in_at, '%I:%M %p'), 'out': ist(v.x_out_at, '%I:%M %p') if v.x_out_at else '',
            'outcome': v.x_outcome or '', 'outcome_txt': OUTC.get(v.x_outcome or '', ''), 'detail': v.x_detail or '',
            'amount': round(v.x_amount or 0, 2), 'mode': v.x_pay_mode or '',
            'pdate': v.x_promise_date.strftime('%d-%m-%Y') if v.x_promise_date else '', 'note': v.x_note or ''}


def ser_day(d):
    if not d:
        return None
    vs = VIS.search([('x_day_id', '=', d.id)], order='x_in_at asc, id asc')
    return {'id': d.id, 'date': d.x_date.strftime('%d-%m-%Y') if d.x_date else '', 'state': d.x_state, 'kind': d.x_kind or 'field',
            'kind_txt': KINDS.get(d.x_kind or 'field', ''), 'att_in': ist(d.x_att_id.check_in, '%I:%M %p') if d.x_att_id else '',
            'att_out': ist(d.x_att_id.check_out, '%I:%M %p') if d.x_att_id and d.x_att_id.check_out else '', 'vehicle': d.x_vehicle or '',
            'vehicle_txt': VEH.get(d.x_vehicle or '', ''), 'beat': d.x_beat_txt or '', 'beat_ids': d.x_beat_ids.ids,
            'home': ist(d.x_home_at, '%I:%M %p') if d.x_home_at else '',
            'start': ist(d.x_start_at, '%I:%M %p'), 'start_reading': d.x_start_reading or 0, 'start_place': d.x_start_place or '',
            'end': ist(d.x_end_at, '%I:%M %p') if d.x_end_at else '', 'end_reading': d.x_end_reading or 0, 'km': d.x_km or 0,
            'total': round(d.x_total or 0, 2), 'collected': round(d.x_collected or 0, 2), 'flags': d.x_flags or '',
            'diesel': round(sum(d.x_fuel_ids.mapped('x_amount')), 2),
            'visits': [ser_visit(v) for v in vs]}


def own_dom(u):
    return [('agw_salesperson_ids', 'in', [u.id]), ('active', '=', True)]


def recount(d):
    vs = VIS.search([('x_day_id', '=', d.id)])
    # link the app receipt the salesman cut right after a "Payment received" visit
    for v in vs.filtered(lambda x: x.x_outcome == 'paid' and not x.x_receipt_id and x.x_in_at):
        rc = SU['x_agw_fr_receipt'].search([('x_partner_id', '=', v.x_partner_id.id), ('x_collector_id', '=', v.x_user_id.id),
                                            ('create_date', '>=', v.x_in_at - datetime.timedelta(hours=2)),
                                            ('create_date', '<=', v.x_in_at + datetime.timedelta(hours=12))], order='id asc', limit=1)
        if rc:
            v.write({'x_receipt_id': rc.id})
    d.write({'x_visits_n': len(vs), 'x_collected': sum(vs.filtered(lambda v: v.x_outcome == 'paid').mapped('x_amount'))})


def gps_stats(d):
    """GPS km for the day from the tracked points (bad fixes and impossible jumps skipped), mock count, tracking gaps while moving."""
    pts = PT.search([('x_day_id', '=', d.id)], order='x_at asc, id asc')
    km, mock, gaps, prev = 0.0, 0, [], None
    for p in pts:
        if p.x_mock:
            mock += 1
        if p.x_acc and p.x_acc > 100:
            continue
        if prev:
            dist = km_between(prev.x_lat, prev.x_lng, p.x_lat, p.x_lng)
            hrs = max((p.x_at - prev.x_at).total_seconds() / 3600.0, 1 / 3600.0)
            if dist / hrs <= 150:
                km += dist
            if hrs >= 0.33 and dist >= 3:
                gaps.append('%s-%s (%s km)' % (ist(prev.x_at, '%I:%M %p'), ist(p.x_at, '%I:%M %p'), int(round(dist))))
        prev = p
    return round(km, 1), len(pts), mock, gaps, (pts[-1].x_at if pts else False)


try:
    if op == 'hello':
        out = {'ok': True, 'app': 'AGW Field Day'}

    elif op == 'state':
        dv = need_device()
        u = dv.x_user_id
        close_old(u)
        d = open_day(u)
        if not d:
            d = DAY.search([('x_user_id', '=', u.id), ('x_date', '=', today)], order='id desc', limit=1)
        if d and d.x_state == 'open':
            recount(d)
        beats = BEAT.search([('x_user_id', '=', u.id), ('x_active', '=', True)], order='x_sequence, id')
        veh = default_vehicle(u)
        zones = jparam('agw.fd.zones', '{}').get(str(u.id)) or []
        hist = DAY.search([('x_user_id', '=', u.id), ('x_state', '!=', 'open')], order='x_date desc, id desc', limit=10)
        gap = int((now - d.x_gps_last).total_seconds() // 60) if d and d.x_state == 'open' and d.x_gps_last else (
            int((now - d.x_start_at).total_seconds() // 60) if d and d.x_state == 'open' and d.x_start_at and not d.x_gps_n else 0)
        out = {'ok': True, 'me': u.name, 'day': ser_day(d), 'gate': not d, 'gps_gap': gap, 'today': today.strftime('%A %d %b'), 'gps_n': d.x_gps_n if d else 0,
               'gps_last': ist(d.x_gps_last, '%I:%M %p') if d and d.x_gps_last else '', 'beats': [ser_beat(b) for b in beats], 'vehicle': veh,
               'last_close': {k: last_close(u, k) for k in VEH}, 'start_places': [z['name'] for z in zones],
               'rate': num(ICP.get_param('agw.fd.bike_rate') or 3),
               'history': [{'date': h.x_date.strftime('%d-%m-%Y') if h.x_date else '', 'beat': h.x_beat_txt or '', 'km': h.x_km or 0,
                            'visits': h.x_visits_n or 0, 'total': round(h.x_total or 0, 2), 'state': h.x_state,
                            'state_txt': DSTATES.get(h.x_state, '')} for h in hist]}

    elif op == 'clients':
        dv = need_device()
        u = dv.x_user_id
        q = (P.get('q') or '').strip()
        bids = [int(x) for x in (P.get('beats') or '').split(',') if x.strip().isdigit()]
        on_beat = set(BEAT.browse(bids).exists().filtered(lambda b: b.x_user_id.id == u.id).mapped('x_partner_ids').ids)
        dom = own_dom(u)
        if q:
            qd = ''.join([c for c in q if c.isdigit()])
            if len(qd) >= 4:
                dom += ['|', ('phone', 'ilike', qd[-10:]), ('phone_sanitized', 'ilike', qd[-10:])]
            else:
                dom += ['|', ('name', 'ilike', q), ('city', 'ilike', q)]
            ps = SU['res.partner'].search(dom, order='name asc', limit=60)
        else:
            ps = SU['res.partner'].browse(list(on_beat)).exists() if on_beat else SU['res.partner'].search(dom, order='name asc', limit=60)
        d = open_day(u)
        seen = set(VIS.search([('x_day_id', '=', d.id)]).mapped('x_partner_id').ids) if d else set()
        rows = []
        for p in ps:
            try:
                bal = p.x_ledger_balance or 0.0
            except Exception:
                bal = 0.0
            rows.append({'id': p.id, 'name': p.name or '', 'city': p.city or '', 'balance': round(bal, 2), 'beat': p.id in on_beat,
                         'done': p.id in seen})
        rows.sort(key=lambda r: (r['done'], not r['beat'], not r['city'], (r['city'] or '').lower(), r['name'].lower()))
        out = {'ok': True, 'clients': rows}

    elif op == 'start':
        dv = need_device()
        u = dv.x_user_id
        close_old(u)
        key = ''.join([ch for ch in (P.get('key') or '') if ch.isalnum()])[:40]
        if len(key) < 16:
            raise UserError('Bad request')
        old = DAY.search([('x_token', '=', key)], limit=1)
        if old:
            out = {'ok': True, 'day': ser_day(old), 'again': True}
        else:
            if open_day(u):
                raise UserError('Your day is already running. End it first.')
            td = today_day(u)
            if td and (td.x_kind or 'field') != 'field':
                raise UserError('Today is already marked as %s. Call the office to change it.' % KINDS.get(td.x_kind, td.x_kind))
            veh = P.get('vehicle') or ''
            if veh not in VEH:
                raise UserError('Pick the vehicle.')
            bids = [int(x) for x in (P.get('beats') or '').split(',') if x.strip().isdigit()]
            beats = BEAT.browse(bids).exists().filtered(lambda b: b.x_user_id.id == u.id)
            if not beats and (P.get('other') or '') != '1':
                raise UserError('Pick today\'s beat (one or two).')
            if len(beats) > 2:
                raise UserError('Pick at most two beats.')
            reading = int(num(P.get('reading')))
            need_meter = veh in ('bike', 'car')
            if need_meter and reading <= 0:
                raise UserError('Type the opening meter reading. मीटर रीडिंग लिखें।')
            pic = photo('ph', need_meter, 'Take the photo of the meter. मीटर की फोटो लें।')
            place = zone_check(u, 'agw.fd.zones', 'Starting the day', 'दिन की शुरुआत')
            flags = []
            lc = last_close(u, veh) if need_meter else 0
            if need_meter and lc:
                if reading < lc:
                    raise UserError('Opening reading %s is less than your last closing reading %s. Check the meter and type it again.' % (reading, lc))
                if reading - lc > 5:
                    flags.append('Opening meter is %s km more than the last closing (%s) - driven outside duty?' % (reading - lc, lc))
            lat, lng, acc = gps()
            btxt = ' + '.join(beats.mapped('x_name')) or ('Other / local: %s' % (P.get('other_txt') or '').strip()[:80])
            hlat, hlng = num(P.get('home_lat')), num(P.get('home_lng'))
            hat = False
            try:
                hs = int(float(P.get('home_at') or 0))
                if hs > 0:
                    hat = datetime.datetime(1970, 1, 1) + datetime.timedelta(seconds=hs)
            except Exception:
                hat = False
            d = DAY.create({'x_name': '%s · %s' % (u.name, today.strftime('%d-%m-%Y')), 'x_user_id': u.id, 'x_date': today,
                            'x_state': 'open', 'x_vehicle': veh, 'x_beat_ids': [(6, 0, beats.ids)], 'x_beat_txt': btxt,
                            'x_start_at': now, 'x_start_reading': reading, 'x_start_place': place,
                            'x_start_lat': lat, 'x_start_lng': lng, 'x_start_acc': acc, 'x_start_map': mapurl(lat, lng),
                            'x_home_at': hat, 'x_home_lat': hlat, 'x_home_lng': hlng, 'x_home_map': mapurl(hlat, hlng) if hat else False,
                            'x_device_id': dv.id, 'x_token': key, 'x_flags': '\n'.join(flags) or False, 'x_kind': 'field'})
            att_in(u, d, hat if (hat and hat < now and (now - hat).total_seconds() < 6 * 3600) else now, hlat if hat else lat, hlng if hat else lng)
            aid = attach('x_agw_fd_day', d, 'Opening meter %s %s.jpg' % (reading, today.strftime('%d-%m-%Y')), pic)
            if hat:
                d.message_post(body='Left home at %s %s' % (ist(hat, '%I:%M %p'), mapurl(hlat, hlng)), subtype_xmlid='mail.mt_note')
            d.message_post(body='Day started by %s at %s from %s. %s. Beat: %s. Opening meter: %s. Location: %s (about %s m)' % (
                u.name, ist(now, '%I:%M %p'), place or '-', VEH[veh], btxt, reading or '-', mapurl(lat, lng) or 'no GPS', acc),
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
            p = SU['res.partner'].search(own_dom(u) + [('id', '=', int(num(P.get('partner'))))], limit=1)
            if not p:
                raise UserError('Pick a client from your list.')
            lat, lng, acc = gps()
            if not (lat or lng):
                raise UserError('Location is off. Turn on location (GPS) and try again. लोकेशन चालू करें।')
            v = VIS.create({'x_name': '%s · %s' % (p.name, today.strftime('%d-%m-%Y')), 'x_day_id': d.id, 'x_user_id': u.id,
                            'x_partner_id': p.id, 'x_in_at': now, 'x_in_lat': lat, 'x_in_lng': lng, 'x_in_acc': acc,
                            'x_in_map': mapurl(lat, lng), 'x_token': key or False})
            recount(d)
            out = {'ok': True, 'visit': ser_visit(v)}

    elif op == 'visit_out':
        dv = need_device()
        u = dv.x_user_id
        v = VIS.search([('id', '=', int(num(P.get('visit')))), ('x_user_id', '=', u.id)], limit=1)
        if not v:
            raise UserError('Visit not found.')
        if v.x_out_at:
            out = {'ok': True, 'visit': ser_visit(v), 'again': True}
        else:
            oc = P.get('outcome') or ''
            if oc not in OUTC:
                raise UserError('Pick what happened at the shop.')
            vals = {'x_outcome': oc, 'x_detail': (P.get('detail') or '').strip()[:120], 'x_note': (P.get('note') or '').strip()[:300]}
            if oc == 'paid':
                amt = round(num(P.get('amount')), 2)
                if amt <= 0:
                    raise UserError('Enter the amount received.')
                vals.update({'x_amount': amt, 'x_pay_mode': (P.get('mode') or '').strip()[:30]})
            if oc in ('promise', 'cheque'):
                pd = (P.get('pdate') or '')[:10]
                if len(pd) != 10:
                    raise UserError('Pick the date.')
                vals.update({'x_promise_date': pd, 'x_promise_mode': (P.get('pmode') or '').strip()[:30], 'x_promise_state': 'open'})
                pa = round(num(P.get('amount')), 2)
                if pa > 0:
                    vals['x_amount'] = pa
            lat, lng, acc = gps()
            vals.update({'x_out_at': now, 'x_out_lat': lat, 'x_out_lng': lng, 'x_out_acc': acc, 'x_out_map': mapurl(lat, lng)})
            pic = photo('ph', False, '')
            v.write(vals)
            # link the app receipt cut for this client today (if any)
            if oc == 'paid':
                rc = SU['x_agw_fr_receipt'].search([('x_partner_id', '=', v.x_partner_id.id), ('x_collector_id', '=', u.id),
                                                    ('create_date', '>=', v.x_in_at - datetime.timedelta(hours=2))], order='id desc', limit=1)
                if rc:
                    v.write({'x_receipt_id': rc.id})
            aid = attach('x_agw_fd_visit', v, 'Counter %s.jpg' % (v.x_partner_id.name or ''), pic)
            line = '%s: %s%s%s' % (OUTC[oc], vals.get('x_detail') or '', (' Rs %s' % vals['x_amount']) if vals.get('x_amount') else '',
                                   (' by %s' % vals['x_pay_mode']) if vals.get('x_pay_mode') else '')
            v.message_post(body=line + (' — ' + vals['x_note'] if vals['x_note'] else ''), attachment_ids=[aid] if aid else [],
                           subtype_xmlid='mail.mt_note')
            if v.x_day_id:
                recount(v.x_day_id)
            out = {'ok': True, 'visit': ser_visit(v)}

    elif op == 'visit_cancel':
        # checked in at the wrong shop by mistake (only before checking out)
        dv = need_device()
        v = VIS.search([('id', '=', int(num(P.get('visit')))), ('x_user_id', '=', dv.x_user_id.id), ('x_out_at', '=', False)], limit=1)
        if v:
            d = v.x_day_id
            v.unlink()
            if d:
                recount(d)
        out = {'ok': True}

    elif op == 'fuel':
        dv = need_device()
        u = dv.x_user_id
        key = ''.join([ch for ch in (P.get('key') or '') if ch.isalnum()])[:40]
        old = FUEL.search([('x_token', '=', key)], limit=1) if len(key) >= 16 else FUEL
        if old:
            out = {'ok': True, 'again': True}
        else:
            amt = round(num(P.get('amount')), 2)
            lit = round(num(P.get('litres')), 2)
            rd = int(num(P.get('reading')))
            if amt <= 0 or lit <= 0 or rd <= 0:
                raise UserError('Enter amount, litres and the meter reading.')
            pic = photo('ph', True, 'Take the photo of the pump slip.')
            lat, lng, acc = gps()
            d = open_day(u)
            f = FUEL.create({'x_name': 'Diesel %s · %s' % (u.name, today.strftime('%d-%m-%Y')), 'x_day_id': d.id if d else False,
                             'x_user_id': u.id, 'x_at': now, 'x_amount': amt, 'x_litres': lit, 'x_reading': rd,
                             'x_pump': (P.get('pump') or '').strip()[:80], 'x_at_lat': lat, 'x_at_lng': lng, 'x_at_acc': acc,
                             'x_at_map': mapurl(lat, lng), 'x_token': key or False})
            aid = attach('x_agw_fd_fuel', f, 'Pump slip %s.jpg' % today.strftime('%d-%m-%Y'), pic)
            f.message_post(body='Diesel Rs %s, %s litres at meter %s. %s' % (amt, lit, rd, mapurl(lat, lng)),
                           attachment_ids=[aid] if aid else [], subtype_xmlid='mail.mt_note')
            # km per litre since the previous fill
            prev = FUEL.search([('x_user_id', '=', u.id), ('id', '!=', f.id), ('x_reading', '>', 0)], order='x_at desc, id desc', limit=1)
            kmpl = ''
            if prev and rd > prev.x_reading:
                kmpl = round((rd - prev.x_reading) / lit, 1)
            out = {'ok': True, 'kmpl': kmpl}

    elif op == 'track':
        # GPS points from the phone (background tracking in the APK). pts = "epochSec,lat,lng,acc,kmh,mock;..."
        dv = need_device()
        u = dv.x_user_id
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
            raise UserError('Closing reading %s is less than the opening reading %s. Check the meter.' % (reading, d.x_start_reading))
        pic = photo('ph', need_meter, 'Take the photo of the meter. मीटर की फोटो लें।')
        place = zone_check(u, 'agw.fd.end_zones', 'Ending the day', 'दिन की समाप्ति')
        lat, lng, acc = gps()
        km = (reading - (d.x_start_reading or 0)) if need_meter else 0
        rate = num(ICP.get_param('agw.fd.bike_rate') or 3) if veh == 'bike' else 0.0
        food = round(num(P.get('food')), 2)
        bus = round(num(P.get('bus')), 2) if veh in ('bus', 'other') else 0.0
        auto = round(num(P.get('auto')), 2)
        hotel = round(num(P.get('hotel')), 2)
        other = round(num(P.get('other')), 2)
        diesel = round(sum(d.x_fuel_ids.mapped('x_amount')), 2)
        kma = round(km * rate, 2)
        total = round(kma + food + bus + auto + hotel + other, 2)
        flags = [f for f in (d.x_flags or '').split('\n') if f.strip()]
        if d.x_beat_ids and need_meter:
            hi = max(d.x_beat_ids.mapped('x_km_max') or [0])
            lo = min(d.x_beat_ids.mapped('x_km_min') or [0])
            if len(d.x_beat_ids) > 1:
                hi = int(hi * 1.4)
            if hi and km > hi * 1.15:
                flags.append('Km %s is more than usual for this beat (up to about %s).' % (km, hi))
            if lo and km < lo * 0.6:
                flags.append('Km %s is much less than usual for this beat (from about %s).' % (km, lo))
        gkm, gn, gmock, ggaps, glast = gps_stats(d)
        if gn < 5:
            flags.append('GPS tracking was off for most of the day (%s points).' % gn)
        else:
            if need_meter and km > gkm * 1.25 + 10:
                flags.append('Meter km %s but GPS shows about %s km.' % (km, int(round(gkm))))
            if ggaps:
                flags.append('GPS off while moving: %s.' % ', '.join(ggaps[:5]))
        if gmock:
            flags.append('FAKE GPS app detected (%s points).' % gmock)
        if hotel and not P.get('hb_t'):
            flags.append('Hotel amount without a bill photo.')
        if bus and not P.get('tk_t'):
            flags.append('Bus / train amount without a ticket photo.')
        vals = {'x_state': 'ended', 'x_end_at': now, 'x_end_reading': reading, 'x_end_place': place,
                'x_end_lat': lat, 'x_end_lng': lng, 'x_end_acc': acc, 'x_end_map': mapurl(lat, lng),
                'x_km': km, 'x_rate': rate, 'x_km_amount': kma, 'x_food': food, 'x_bus': bus, 'x_auto': auto, 'x_hotel': hotel,
                'x_other': other, 'x_other_note': (P.get('other_note') or '').strip()[:120], 'x_diesel': diesel, 'x_total': total,
                'x_flags': '\n'.join(flags) or False, 'x_gps_km': gkm}
        d.write(vals)
        att_out(d, now, lat, lng)
        recount(d)
        miss = VIS.search([('x_day_id', '=', d.id), ('x_outcome', '=', 'paid'), ('x_receipt_id', '=', False)])
        if miss:
            flags += ['Payment Rs %s at %s noted but NO app receipt cut.' % (m.x_amount, m.x_partner_id.name) for m in miss]
            d.write({'x_flags': '\n'.join(flags)})
        atts = [a for a in [attach('x_agw_fd_day', d, 'Closing meter %s %s.jpg' % (reading, today.strftime('%d-%m-%Y')), pic),
                            attach('x_agw_fd_day', d, 'Hotel bill %s.jpg' % today.strftime('%d-%m-%Y'), photo('hb', False, '')),
                            attach('x_agw_fd_day', d, 'Ticket %s.jpg' % today.strftime('%d-%m-%Y'), photo('tk', False, ''))] if a]
        d.message_post(body='Day ended at %s at %s. Closing meter %s, km %s. Expenses: km Rs %s, food Rs %s, bus Rs %s, auto Rs %s, hotel Rs %s, other Rs %s. Total Rs %s. Diesel filled Rs %s. %s' % (
            ist(now, '%I:%M %p'), place or '-', reading or '-', km, kma, food, bus, auto, hotel, other, total, diesel, mapurl(lat, lng)),
            attachment_ids=atts, subtype_xmlid='mail.mt_note')
        out = {'ok': True, 'day': ser_day(d)}

    elif op in ('office', 'absent'):
        dv = need_device()
        u = dv.x_user_id
        close_old(u)
        td = today_day(u)
        if td:
            out = {'ok': True, 'day': ser_day(td), 'again': True}
        else:
            lat, lng, acc = gps()
            if op == 'office' and not (lat or lng):
                raise UserError('Location is off. Turn on location (GPS) and try again. लोकेशन चालू करें।')
            reason = (P.get('reason') or '').strip()[:200]
            d = DAY.create({'x_name': '%s · %s · %s' % (u.name, today.strftime('%d-%m-%Y'), KINDS[op]), 'x_user_id': u.id, 'x_date': today,
                            'x_kind': op, 'x_state': 'approved', 'x_start_at': now, 'x_start_lat': lat, 'x_start_lng': lng,
                            'x_start_acc': acc, 'x_start_map': mapurl(lat, lng), 'x_device_id': dv.id, 'x_beat_txt': KINDS[op],
                            'x_flags': ('Reason: ' + reason) if reason else False})
            if op == 'office':
                att_in(u, d, now, lat, lng)
                d.message_post(body='Office day marked by %s at %s. Location: %s (about %s m)' % (u.name, ist(now, '%I:%M %p'), mapurl(lat, lng), acc),
                               subtype_xmlid='mail.mt_note')
            else:
                n = alert(u, 'Absent today', 'Marked absent in the app at %s.%s' % (ist(now, '%I:%M %p'), (' Reason: ' + reason) if reason else ''))
                d.message_post(body='Absent marked by %s at %s.%s WhatsApp sent to %s.' % (u.name, ist(now, '%I:%M %p'), (' Reason: ' + reason) if reason else '', n),
                               subtype_xmlid='mail.mt_note')
            out = {'ok': True, 'day': ser_day(d)}

    elif op == 'office_end':
        dv = need_device()
        u = dv.x_user_id
        td = today_day(u)
        if not td or td.x_kind != 'office':
            raise UserError('No office day today.')
        lat, lng, acc = gps()
        att_out(td, now, lat, lng)
        td.write({'x_end_at': now, 'x_end_lat': lat, 'x_end_lng': lng, 'x_end_acc': acc, 'x_end_map': mapurl(lat, lng)})
        td.message_post(body='Office day ended at %s. %s' % (ist(now, '%I:%M %p'), mapurl(lat, lng)), subtype_xmlid='mail.mt_note')
        out = {'ok': True, 'day': ser_day(td)}

    elif op == 'add_beat':
        # 21 Dec 2026 (Lakshay): a client from a nearby area calls during the day - the salesman adds one more route himself
        # (at most 3 routes a day); Lakshay and Vidhi get a WhatsApp, and it is noted on the day.
        dv = need_device()
        u = dv.x_user_id
        d = open_day(u)
        if not d:
            raise UserError('Start your day first.')
        b = BEAT.search([('id', '=', int(num(P.get('beat')))), ('x_user_id', '=', u.id), ('x_active', '=', True)], limit=1)
        if not b:
            raise UserError('Pick a route.')
        reason = (P.get('reason') or '').strip()[:150]
        if len(reason) < 3:
            raise UserError('Write why you are adding this route (e.g. which client called).')
        if b.id not in d.x_beat_ids.ids:
            if len(d.x_beat_ids) >= 3:
                raise UserError('At most 3 routes in a day. Call the office.')
            d.write({'x_beat_ids': [(4, b.id)], 'x_beat_txt': ((d.x_beat_txt or '') + ' + ' + (b.x_name or '')).strip(' +')})
            msg = 'Route %s added at %s. Reason: %s' % (b.x_name, ist(now, '%I:%M %p'), reason)
            fl = [f for f in (d.x_flags or '').split('\n') if f.strip()]
            fl.append(msg)
            d.write({'x_flags': '\n'.join(fl)})
            d.message_post(body=msg, subtype_xmlid='mail.mt_note')
            alert(u, 'Route added during the day', '%s. Today now: %s' % (msg, d.x_beat_txt))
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
