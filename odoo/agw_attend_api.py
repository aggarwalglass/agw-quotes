# AGW Attendance + location API — website action /website/action/agw-attend-api (built 22 Dec 2026 for Lakshay).
# Shared by all the field apps (Receipts, Field, Sales, Kamalpreet). Two things:
#  1) AUTO LOCATION: op 'ping' logs the staff GPS to x_agw_loc_ping each time they open their app (home, on the way, showroom).
#  2) ATTENDANCE PUNCH: op 'punch' (dir in/out) marks hr.attendance ONLY when they are within <radius> m of the showroom.
# Showroom point + radius in ICPs agw.attend.show_lat / show_lng / radius. Owner sets the point with op 'set_showroom' (needs PIN
# agw.attend.set_pin). Employee resolved from the device: x_employee_id, else the device user's employee, else device-name match.
P = request.params
op = (P.get('op') or '').strip()
ICP = env['ir.config_parameter'].sudo()
SU = env['res.users'].sudo().env
DEV = SU['x_agw_fr_device']
EMP = SU['hr.employee']
HR = SU['hr.attendance']
PING = SU['x_agw_loc_ping']
now = datetime.datetime.utcnow()
IST = datetime.timedelta(hours=5, minutes=30)
today = (now + IST).date()
out = {'ok': False}

RADIUS = float(ICP.get_param('agw.attend.radius') or '150')
SHOW_LAT = float(ICP.get_param('agw.attend.show_lat') or '0')
SHOW_LNG = float(ICP.get_param('agw.attend.show_lng') or '0')
SET_PIN = (ICP.get_param('agw.attend.set_pin') or '4043').strip()
LNG_FACTOR = 0.864   # cos(latitude) for Bathinda ~30.2N, for the local metres conversion

NAME_EMP = [('sunil', 122), ('sandeep', 342), ('kamalpreet', 341), ('lalit', 10),
            ('mohit', 316), ('paras', 300), ('rahul', 295), ('ashish', 320), ('arshdeep', 327)]


def num(v, d=0.0):
    try:
        return float(v)
    except Exception:
        return d


def ist(d, fmt='%d-%m-%Y %I:%M %p'):
    return (d + IST).strftime(fmt) if d else ''


def mapurl(lat, lng):
    return ('https://maps.google.com/?q=%s,%s' % (lat, lng)) if (lat or lng) else ''


def device():
    tok = (P.get('d') or '').strip()
    return DEV.search([('x_token', '=', tok)], limit=1) if len(tok) >= 30 else DEV


def emp_of(dv):
    if dv.x_employee_id:
        return dv.x_employee_id
    if dv.x_user_id:
        e = EMP.search([('user_id', '=', dv.x_user_id.id)], limit=1)
        if e:
            return e
    nm = (dv.x_name or '').lower()
    for k, eid in NAME_EMP:
        if k in nm:
            return EMP.browse(eid)
    return EMP.browse()


def dist_m(lat, lng):
    if not SHOW_LAT and not SHOW_LNG:
        return -1.0
    dlat = (lat - SHOW_LAT) * 111320.0
    dlng = (lng - SHOW_LNG) * 111320.0 * LNG_FACTOR
    return (dlat * dlat + dlng * dlng) ** 0.5


def log_ping(dv, emp, lat, lng, acc, app, kind):
    try:
        PING.create({'x_name': (emp.name if emp else (dv.x_name or 'ping')) + ' ' + ist(now),
                     'x_employee_id': emp.id if emp else False, 'x_device_id': dv.id if dv else False,
                     'x_lat': lat, 'x_lng': lng, 'x_acc': int(acc or 0), 'x_app': (app or '')[:40],
                     'x_when': now, 'x_maps': mapurl(lat, lng), 'x_kind': kind})
    except Exception:
        pass


try:
    if op == 'hello':
        out = {'ok': True, 'app': 'AGW Attendance', 'showroom_set': bool(SHOW_LAT or SHOW_LNG), 'radius': RADIUS}

    elif op == 'status':
        dv = device()
        if not dv or dv.x_status != 'approved':
            out = {'ok': False, 'error': 'not_approved'}
        else:
            emp = emp_of(dv)
            open_att = HR.search([('employee_id', '=', emp.id), ('check_out', '=', False)], limit=1) if emp else HR
            out = {'ok': True, 'employee': emp.name if emp else '', 'has_employee': bool(emp),
                   'showroom_set': bool(SHOW_LAT or SHOW_LNG), 'radius': RADIUS,
                   'checked_in': bool(open_att), 'since': ist(open_att.check_in) if open_att else ''}

    elif op == 'ping':
        dv = device()
        if dv and dv.x_status == 'approved':
            emp = emp_of(dv)
            lat, lng, acc = num(P.get('lat')), num(P.get('lng')), num(P.get('acc'))
            if lat or lng:
                log_ping(dv, emp, lat, lng, acc, P.get('app'), 'open')
        out = {'ok': True}

    elif op == 'punch':
        dv = device()
        if not dv or dv.x_status != 'approved':
            raise UserError('This phone is not approved yet.')
        emp = emp_of(dv)
        if not emp:
            raise UserError('No employee is linked to this phone. Ask the office to set it.')
        lat, lng, acc = num(P.get('lat')), num(P.get('lng')), num(P.get('acc'))
        direction = (P.get('dir') or 'in').strip()
        d = dist_m(lat, lng)
        if d < 0:
            raise UserError('Showroom location is not set yet. The owner must set it first (Set showroom at the office).')
        if d > RADIUS:
            out = {'ok': False, 'far': True, 'distance': int(d), 'radius': int(RADIUS),
                   'error': 'You are about %d m from the showroom. Attendance is marked only at the showroom (within %d m).' % (int(d), int(RADIUS))}
        else:
            open_att = HR.search([('employee_id', '=', emp.id), ('check_out', '=', False)], limit=1)
            if direction == 'out':
                if open_att:
                    open_att.write({'check_out': now})
                    log_ping(dv, emp, lat, lng, acc, P.get('app'), 'punch-out')
                    out = {'ok': True, 'marked': 'out', 'employee': emp.name, 'at': ist(now)}
                else:
                    out = {'ok': False, 'error': 'You are not checked in.'}
            else:
                if open_att:
                    out = {'ok': True, 'already': True, 'employee': emp.name, 'since': ist(open_att.check_in),
                           'error': 'Already checked in since ' + ist(open_att.check_in)}
                else:
                    HR.create({'employee_id': emp.id, 'check_in': now})
                    log_ping(dv, emp, lat, lng, acc, P.get('app'), 'punch-in')
                    out = {'ok': True, 'marked': 'in', 'employee': emp.name, 'at': ist(now)}

    elif op == 'set_showroom':
        dv = device()
        if not dv or dv.x_status != 'approved':
            raise UserError('This phone is not approved yet.')
        if (P.get('pin') or '').strip() != SET_PIN:
            raise UserError('Wrong PIN. Only the owner can set the showroom location.')
        lat, lng = num(P.get('lat')), num(P.get('lng'))
        if not (lat or lng):
            raise UserError('Could not read the current location. Turn on GPS and try again at the showroom.')
        ICP.set_param('agw.attend.show_lat', repr(lat))
        ICP.set_param('agw.attend.show_lng', repr(lng))
        out = {'ok': True, 'set': True, 'lat': lat, 'lng': lng, 'maps': mapurl(lat, lng)}

    else:
        out = {'ok': False, 'error': 'Unknown request'}
except Exception as ex:
    env.cr.rollback()
    msg = '%s' % ex
    out = {'ok': False, 'error': msg}
response = request.make_json_response(out, headers=[('Access-Control-Allow-Origin', '*'), ('Cache-Control', 'no-store')])
