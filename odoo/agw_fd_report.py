# Website action /website/action/agw-fd-report (5 Dec 2026, Lakshay): daily field report per salesman, in the same layout as
# the Lystloc reports the office used to make by hand (Sr / Location / Timing / Remarks), plus meter readings, km, expenses
# and flags. Only Lakshay, Kalra and Vidhi (ICP agw.fd.check_user_ids). ?date=YYYY-MM-DD (default today, IST).
ICP = env['ir.config_parameter'].sudo()
ok_ids = [int(x) for x in (ICP.get_param('agw.fd.check_user_ids') or '23,26,8').split(',') if x.strip().isdigit()]
IST = datetime.timedelta(hours=5, minutes=30)


def esc(s):
    return ('%s' % (s or '')).replace('&', '&amp;').replace('<', '&lt;').replace('>', '&gt;')


def money(x):
    v = int(round(x or 0))
    s = '%d' % abs(v)
    if len(s) > 3:
        head, tail = s[:-3], s[-3:]
        parts = []
        while len(head) > 2:
            parts.insert(0, head[-2:])
            head = head[:-2]
        if head:
            parts.insert(0, head)
        s = ','.join(parts) + ',' + tail
    return ('-' if v < 0 else '') + 'Rs ' + s


def t(d):
    return (d + IST).strftime('%I:%M %p') if d else ''


if env.uid not in ok_ids:
    response = request.redirect('/web/login?redirect=/website/action/agw-fd-report')
else:
    SU = env['x_agw_fd_day'].sudo().env
    ds = (request.params.get('date') or '')[:10]
    try:
        day = datetime.datetime.strptime(ds, '%Y-%m-%d').date()
    except Exception:
        day = (datetime.datetime.now() + IST).date()
    uids = [int(x) for x in (ICP.get_param('agw.fd.user_ids') or '31,32').split(',') if x.strip().isdigit()]
    cards = []
    for u in SU['res.users'].with_context(active_test=False).browse(uids).exists():
        who = (u.name or '').split(' ')[0].title()
        d = SU['x_agw_fd_day'].search([('x_user_id', '=', u.id), ('x_date', '=', day)], order='id desc', limit=1)
        if not d:
            cards.append('<div class="card"><h2>%s - %s</h2><p class="note">Day not started.</p></div>' % (esc(who), day.strftime('%d/%m/%Y')))
            continue
        atts = SU['ir.attachment'].search([('res_model', '=', 'x_agw_fd_day'), ('res_id', '=', d.id)])
        photos = ' '.join(['<a href="/web/image/%s" target="_blank">%s</a>' % (a.id, esc(a.name.replace('.jpg', ''))) for a in atts])
        rows = ['<tr><td>1</td><td>%s%s</td><td>%s</td><td>Logged in%s</td></tr>' % (
            esc(d.x_start_place or ''), (' <a href="%s" target="_blank">map</a>' % d.x_start_map) if d.x_start_map else '', t(d.x_start_at),
            (' · meter %s' % d.x_start_reading) if d.x_start_reading else '')]
        n = 1
        vs = SU['x_agw_fd_visit'].search([('x_day_id', '=', d.id)], order='x_in_at asc, id asc')
        for v in vs:
            n += 1
            oc = dict([('paid', 'Payment'), ('promise', 'Promise'), ('cheque', 'Cheque ready'), ('order', 'Order'), ('no_order', 'No order'), ('not_met', 'Not met')]).get(v.x_outcome or '', '')
            rem = oc
            if v.x_outcome == 'paid':
                rem = '%s %s %s%s' % (esc(v.x_pay_mode or 'Payment'), money(v.x_amount), '' if v.x_receipt_id else '<span class="r">(no app receipt)</span>',
                                      (' · ' + esc(v.x_receipt_id.x_name)) if v.x_receipt_id else '')
            elif v.x_outcome in ('promise', 'cheque'):
                rem = '%s %s%s%s' % (oc, esc(v.x_promise_mode or ''), (' ' + money(v.x_amount)) if v.x_amount else '',
                                     (' on ' + v.x_promise_date.strftime('%d/%m')) if v.x_promise_date else '')
            elif v.x_detail:
                rem = '%s: %s' % (oc, esc(v.x_detail))
            if v.x_note:
                rem += ' — ' + esc(v.x_note)
            vatt = SU['ir.attachment'].search([('res_model', '=', 'x_agw_fd_visit'), ('res_id', '=', v.id)], limit=1)
            rows.append('<tr><td rowspan="2">%s</td><td rowspan="2">%s%s%s</td><td>%s</td><td>Checked in</td></tr><tr><td>%s</td><td>%s</td></tr>' % (
                n, esc(v.x_partner_id.name), (' <a href="%s" target="_blank">map</a>' % v.x_in_map) if v.x_in_map else '',
                (' <a href="/web/image/%s" target="_blank">photo</a>' % vatt.id) if vatt else '', t(v.x_in_at), t(v.x_out_at) or '-', rem or '-'))
        n += 1
        if d.x_end_at:
            rows.append('<tr><td>%s</td><td>%s%s</td><td>%s</td><td>Logged out · meter %s</td></tr>' % (
                n, esc(d.x_end_place or ''), (' <a href="%s" target="_blank">map</a>' % d.x_end_map) if d.x_end_map else '', t(d.x_end_at), d.x_end_reading or '-'))
        else:
            rows.append('<tr><td>%s</td><td colspan="3" class="r">%s</td></tr>' % (n, 'Day still running' if d.x_state == 'open' else 'Not logged out'))
        paid = sum(vs.filtered(lambda v: v.x_outcome == 'paid').mapped('x_amount'))
        prom = sum(vs.filtered(lambda v: v.x_outcome in ('promise', 'cheque')).mapped('x_amount'))
        st = dict([('open', 'Day running'), ('ended', 'Ended - to check'), ('auto', 'Not ended'), ('approved', 'Approved'), ('rejected', 'Rejected')]).get(d.x_state, '')
        summ = ('<table class="kv"><tr><td>Beat</td><td>%s</td></tr><tr><td>Vehicle</td><td>%s</td></tr><tr><td>Meter</td><td>%s → %s = <b>%s km</b></td></tr>'
                '<tr><td>Visits</td><td>%s</td></tr><tr><td>Collected (as noted)</td><td>%s</td></tr><tr><td>Promised</td><td>%s</td></tr>'
                '<tr><td>Expenses</td><td>km %s · food %s · bus %s · auto %s · hotel %s · other %s</td></tr><tr><td><b>Total to pay</b></td><td><b>%s</b></td></tr>'
                '<tr><td>Diesel filled</td><td>%s</td></tr><tr><td>Status</td><td><a href="/odoo/action-%s/%s">%s</a></td></tr></table>') % (
            esc(d.x_beat_txt), esc(dict([('bike', 'Bike'), ('car', 'Company car'), ('bus', 'Bus'), ('other', 'Other')]).get(d.x_vehicle, '')),
            d.x_start_reading or '-', d.x_end_reading or '-', d.x_km or 0, len(vs), money(paid), money(prom),
            money(d.x_km_amount), money(d.x_food), money(d.x_bus), money(d.x_auto), money(d.x_hotel), money(d.x_other), money(d.x_total),
            money(sum(d.x_fuel_ids.mapped('x_amount'))), ICP.get_param('agw.fd.day_action_id') or '', d.id, st)
        flags = ('<div class="bad">%s</div>' % '<br>'.join([esc(f) for f in (d.x_flags or '').split('\n') if f.strip()])) if d.x_flags else ''
        cards.append('<div class="card"><h2>%s - %s</h2>%s<table class="t"><tr><th>Sr</th><th>Location</th><th>Timing</th><th>Remarks</th></tr>%s</table>%s<p class="note">Photos: %s</p></div>' % (
            esc(who), day.strftime('%d/%m/%Y'), flags, ''.join(rows), summ, photos or '-'))
    prev = (day - datetime.timedelta(days=1)).strftime('%Y-%m-%d')
    nxt = (day + datetime.timedelta(days=1)).strftime('%Y-%m-%d')
    html = ('<!doctype html><html><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1"><title>Field report</title>'
            '<style>body{font:14px/1.4 -apple-system,system-ui,Segoe UI,Roboto,sans-serif;background:#f7f5f1;margin:0;color:#141414}header{background:#111;color:#fff;padding:12px 16px;font-weight:700;display:flex;justify-content:space-between;align-items:center}'
            'header a{color:#d9c39a;text-decoration:none;margin-left:12px}main{max-width:820px;margin:0 auto;padding:12px}.card{background:#fff;border:1px solid #e4e0d8;border-radius:12px;padding:14px;margin-bottom:12px}h2{margin:0 0 8px;font-size:17px}'
            '.bad{background:#fdecea;color:#b3261e;padding:8px 10px;border-radius:8px;margin-bottom:8px}table{width:100%%;border-collapse:collapse;margin-top:8px}'
            '.t td,.t th{border:1px solid #d8d2c6;padding:5px 6px;vertical-align:top}.t th{background:#efe9dc;font-size:12px;text-align:left}.t td:first-child{text-align:center;width:28px}'
            '.kv td{padding:4px;border-bottom:1px solid #f0ece4}.kv td:first-child{color:#6b6b6b;width:38%%}.r{color:#b3261e}.note{color:#6b6b6b;font-size:13px}a{color:#8a5d12}</style></head>'
            '<body><header><span>Field report · %s</span><span><a href="?date=%s">&larr; Prev</a><a href="?date=%s">Next &rarr;</a></span></header><main>%s</main></body></html>') % (
        day.strftime('%d %b %Y'), prev, nxt, ''.join(cards))
    response = request.make_response(html, headers=[('Content-Type', 'text/html; charset=utf-8'), ('Cache-Control', 'no-store')])
