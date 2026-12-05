# AGW Daily stock on WhatsApp (5 Dec 2026, Lakshay): every morning a picture of the sheet stock in hand, split into
# Clear / Black-Brown / Mirror (same look as the list Lakshay shares), sent with template agw_daily_stock to
# ICP agw.stock.wa_partner_ids. Context agw_partner_ids overrides the recipients (used for samples).
# Left out: reflective (REF), Trendz/Trends, fluted, Climaguard, ACP, items not kept in sheets, stock already booked.
ICP = env['ir.config_parameter'].sudo()
SU = env['res.partner'].sudo().env
Q = SU['stock.quant']
tot = {}
names = {}
for q in Q.search([('location_id.usage', '=', 'internal'), ('product_id.uom_id.name', '=', 'Sheet')]):
    pid = q.product_id.id
    tot[pid] = tot.get(pid, 0) + q.quantity - q.reserved_quantity
    names[pid] = ' '.join((q.product_id.name or '').strip().rstrip('.').split())
groups = {'CLEAR': [], 'BLACK': [], 'MIRROR': []}
for pid in tot:
    n = names[pid]
    u = n.upper()
    qty = int(round(tot[pid]))
    if qty <= 0 or not u[:1].isdigit() or 'X' not in u.replace(' ', ''):
        continue
    w = u.replace('.', ' ').split()
    skip = False
    for bad in ['REF', 'ACP']:
        if bad in w:
            skip = True
    for bad in ['TRENDZ', 'TRENDS', 'FLUTED', 'CLIMA']:
        if bad in u:
            skip = True
    if skip:
        continue
    if 'MIR' in u:
        g = 'MIRROR'
    elif 'BLK' in w or 'BRN' in w:
        g = 'BLACK'
    else:
        g = 'CLEAR'
    mm = ''
    for ch in u:
        if ch.isdigit() or ch == '.':
            mm += ch
        else:
            break
    try:
        th = float(mm)
    except Exception:
        th = 0.0
    groups[g].append((th, n, qty))
now = datetime.datetime.now() + datetime.timedelta(hours=5, minutes=30)
stamp = now.strftime('%d %b %Y, %I:%M %p')
TITLES = [('CLEAR', 'CLEAR GLASS'), ('BLACK', 'BLACK / BROWN GLASS'), ('MIRROR', 'MIRROR')]
pics = []
for key, title in TITLES:
    rows = sorted(groups[key])
    body = ''
    i = 0
    s = 0
    for th, n, qty in rows:
        bg = '#ffffff' if i % 2 == 0 else '#f2f2f2'
        body += '<tr style="background:' + bg + '"><td class="n">' + n + '</td><td class="q">' + str(qty) + '</td><td class="u">Sheet</td></tr>'
        i += 1
        s += qty
    html = ('<html><head><meta charset="utf-8"><style>body{margin:0;font-family:DejaVu Sans,Arial,sans-serif}'
            'table{border-collapse:collapse;width:600px}td{border:1px solid #000;padding:5px 7px;font-size:21px}'
            '.h{background:#1f4e79;color:#fff;border:none;font-size:25px;font-weight:bold;padding:8px 9px 2px}'
            '.h2{background:#1f4e79;color:#dce6f1;border:none;font-size:19px;padding:0 9px 9px}'
            '.q{text-align:right;width:60px}.u{color:#1f4e79;width:70px}.t td{background:#dce6f1;font-weight:bold}</style></head><body>'
            '<table><tr><td class="h" colspan="3">AGW STOCK - ' + title + '</td></tr>'
            '<tr><td class="h2" colspan="3">' + stamp + ' - sheets in hand</td></tr>' + body +
            '<tr class="t"><td>TOTAL (' + str(len(rows)) + ' items)</td><td class="q">' + str(s) + '</td><td></td></tr></table></body></html>')
    img = env['ir.actions.report']._run_wkhtmltoimage([html], 602, 110 + 38 * (len(rows) + 1))[0]
    pics.append((title, len(rows), s, img))
pids = env.context.get('agw_partner_ids') or [int(x) for x in (ICP.get_param('agw.stock.wa_partner_ids') or '').split(',') if x.strip().isdigit()]
tpl = SU['whatsapp.template'].search([('template_name', '=', 'agw_daily_stock'), ('status', '=', 'approved')], limit=1)
sent = []
if tpl and not env.context.get('agw_no_send'):
    for p in SU['res.partner'].browse(pids):
        phone = p.phone or ''
        if not phone:
            continue
        for title, n, s, img in pics:
            att = SU['ir.attachment'].create({'name': 'AGW Stock ' + title.split(' ')[0].title() + ' ' + now.strftime('%d-%m-%Y') + '.jpg',
                                             'raw': img, 'mimetype': 'image/jpeg', 'res_model': 'res.partner', 'res_id': p.id})
            comp = SU['whatsapp.composer'].with_context(active_model='res.partner', active_ids=[p.id]).create({
                'wa_template_id': tpl.id, 'res_model': 'res.partner', 'res_ids': str([p.id]), 'phone': phone, 'attachment_id': att.id,
                'free_text_1': title.title(), 'free_text_2': stamp, 'free_text_3': '%d items, %d sheets' % (n, s)})
            comp.action_send_whatsapp_template()
        sent.append(p.name)
action = {'agw': {'sent': sent, 'template': bool(tpl), 'groups': [[t, n, s] for t, n, s, i in pics]}}
