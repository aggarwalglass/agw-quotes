# Website action /website/action/agw-fs-targets (4 Dec 2026, Lakshay): Vidhi, Kalra and Lakshay (ICP agw.fs.view_user_ids)
# see each field staff area's collection target (no incentive) and draft bills waiting for the owner's approval.
ICP = env['ir.config_parameter'].sudo()
ok_ids = [int(x) for x in (ICP.get_param('agw.fs.view_user_ids') or '8,23,26').split(',') if x.strip().isdigit()]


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


def esc(s):
    return (s or '').replace('&', '&amp;').replace('<', '&lt;').replace('>', '&gt;')


if env.uid not in ok_ids:
    response = request.redirect('/web/login?redirect=/website/action/agw-fs-targets')
else:
    aid = int(ICP.get_param('agw.fs.calc_action_id') or 0)
    cards = []
    for x in (ICP.get_param('agw.fr.user_ids') or '31,32').split(','):
        if not x.strip().isdigit():
            continue
        res = env['ir.actions.server'].sudo().browse(aid).with_context(agw_uid=int(x), agw_part='target').run()
        a = (res or {}).get('agw') or {}
        t = a.get('target') or {}
        lt = t.get('last_trip') or {}
        who = (a.get('name') or '').split(' ')[0].title()
        head = ('<div class="ok">&#10003; Bills can be made</div>' if t.get('ok') else
                '<div class="bad">Collect <b>%s</b> before the next bill / vehicle</div>' % money(t.get('need')))
        rows = ''.join(['<tr><td>%s%s</td><td>%s</td><td>%s</td><td>%s</td></tr>' % (
            esc(r.get('date')), ' (start)' if r.get('start') else '', money(r.get('bills')) if r.get('bills') else '-', money(r.get('before')),
            ('-' if r.get('drop') is None else ('<span class="%s">%s</span>' % ('g' if r.get('met') else 'r', money(r.get('drop'))))))
            for r in reversed(t.get('trips') or [])])
        cards.append('<div class="card"><h2>%s area</h2>%s<table class="kv"><tr><td>%s</td><td>%s</td></tr><tr><td>Must come down by</td><td>%s</td></tr>'
                     '<tr><td><b>Target balance</b></td><td><b>%s</b></td></tr><tr><td>Balance now (clients owe)</td><td>%s</td></tr>%s</table>'
                     '<table class="t"><tr><th>Vehicle</th><th>Bills</th><th>Balance before</th><th>Came down</th></tr>%s</table></div>' % (
                         who, head, 'Starting balance (4 Dec)' if lt.get('start') else 'Balance before last vehicle (%s)' % esc(lt.get('date')),
                         money(lt.get('before')), money(t.get('per_trip')), money(t.get('required')), money(t.get('balance_now')),
                         ('<tr><td>App receipts not yet in books</td><td>%s (%s)</td></tr>' % (money(t.get('pending_app')), t.get('pending_n'))) if t.get('pending_n') else '',
                         rows))
    waiting = env['mail.activity'].sudo().search([('res_model', '=', 'account.move'), ('summary', '=like', 'Approve bill:%')])
    wl = ''.join(['<li><a href="/odoo/action-account.action_move_out_invoice_type/%s">%s</a> - asked %s</li>' % (w.res_id, esc(w.summary), w.create_date.strftime('%d/%m %H:%M')) for w in waiting]) or '<li>None</li>'
    bf = ICP.get_param('agw.fs.block_from') or '2026-12-10'
    html = ('<!doctype html><html><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1"><title>Field staff targets</title>'
            '<style>body{font:15px/1.4 -apple-system,system-ui,Segoe UI,Roboto,sans-serif;background:#f7f5f1;margin:0;color:#141414}header{background:#111;color:#fff;padding:12px 16px;font-weight:700}'
            'main{max-width:760px;margin:0 auto;padding:12px}.card{background:#fff;border:1px solid #e4e0d8;border-radius:12px;padding:14px;margin-bottom:12px}h2{margin:0 0 8px;font-size:17px}'
            '.ok{background:#e5f3e9;color:#1d7a3a;padding:8px 10px;border-radius:8px}.bad{background:#fdecea;color:#b3261e;padding:8px 10px;border-radius:8px}'
            'table{width:100%%;border-collapse:collapse;margin-top:8px}td,th{padding:5px 4px;border-bottom:1px solid #f0ece4;text-align:right}td:first-child,th:first-child{text-align:left}th{color:#6b6b6b;font-size:12px}'
            '.g{color:#1d7a3a}.r{color:#b3261e}.note{color:#6b6b6b;font-size:13px}</style></head><body><header>Field staff collection targets</header><main>'
            '<p class="note">From %s a bill for a client in Sunil\'s or Sandeep\'s area (whatever salesman name is on it) is stopped until that area\'s target is met. '
            'If a bill must go, open the draft bill and click "Ask owner to approve".</p>%s'
            '<div class="card"><h2>Bills waiting for the owner\'s approval</h2><ul>%s</ul></div></main></body></html>') % (esc(bf), ''.join(cards), wl)
    response = request.make_response(html, headers=[('Content-Type', 'text/html; charset=utf-8'), ('Cache-Control', 'no-store')])
