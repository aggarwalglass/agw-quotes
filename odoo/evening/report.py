# AGW evening report to Lakshay (24 Dec 2026): what the team has not finished - WhatsApp numbers, duplicate contacts, cheques not deposited,
# online payments not matched, ledger confirmations. One WhatsApp with a PDF of the names. context agw_only_pdf = make the PDF, do not send.
ICP = env['ir.config_parameter'].sudo()
ist = datetime.datetime.utcnow() + datetime.timedelta(hours=5, minutes=30)
today = ist.date()
ACT = env['mail.activity'].sudo()
P = env['res.partner'].sudo()


def inr(x):
    s = '%d' % int(round(abs(x or 0)))
    if len(s) > 3:
        head, tail = s[:-3], s[-3:]
        parts = []
        while len(head) > 2:
            parts.insert(0, head[-2:])
            head = head[:-2]
        if head:
            parts.insert(0, head)
        s = ','.join(parts) + ',' + tail
    return s


def esc(s):
    return ('%s' % (s if s not in (None, False) else '')).replace('&', '&amp;').replace('<', '&lt;').replace('>', '&gt;')


def table(heads, rows, right):
    h = '<table><tr>'
    n = 0
    for x in heads:
        h += '<th%s>%s</th>' % (' class="r"' if n in right else '', x)
        n += 1
    h += '</tr>'
    for r in rows:
        h += '<tr>'
        n = 0
        for x in r:
            h += '<td%s>%s</td>' % (' class="r"' if n in right else '', esc(x))
            n += 1
        h += '</tr>'
    return h + '</table>'


# 1. numbers
since = {}
who = {}
for a in ACT.search(['|', '|', ('summary', '=like', 'Fix WhatsApp number%'), ('summary', '=like', 'WhatsApp not delivered%'), ('summary', '=like', 'WhatsApp failed%')]):
    rec = env[a.res_model].sudo().browse(a.res_id).exists() if a.res_model else False
    if not rec:
        continue
    cp = (rec.partner_id if a.res_model == 'account.move' else rec).commercial_partner_id
    d = a.create_date.date()
    since[cp.id] = min(since.get(cp.id) or d, d)
    who.setdefault(cp.id, set()).add((a.user_id.name or '').replace(' Staff', ''))
for m in env['x_agw_client_msg'].sudo().search([('x_state', 'in', ['nonum', 'failed'])]):
    cp = m.x_partner_id
    d = m.create_date.date()
    since[cp.id] = min(since.get(cp.id) or d, d)
    who.setdefault(cp.id, set()).update(['Lakshay Kalra', 'Vidhi'])
ids = sorted(since.keys(), key=lambda i: (since[i], i))
nums = P.browse(ids).exists()
old = set([int(x) for x in (ICP.get_param('agw.evening.nums') or '').split(',') if x.strip().isdigit()])
solved = len(old - set(nums.ids))
added = len(set(nums.ids) - old) if old else 0
v2 = '%s clients%s' % (len(nums), (' (corrected since last report: %s, new: %s)' % (solved, added)) if old else '')
s1 = table(['Client', 'Town', 'Number now', 'Balance Rs', 'Pending since', 'With'],
           [[p.name, p.city, p.phone or 'none', inr(p.x_ledger_balance), since[p.id].strftime('%d-%m-%Y'), ', '.join(sorted(who[p.id]))] for p in nums], [3])
# 2. duplicate contacts
seen = {}
for a in ACT.search([('res_model', '=', 'res.partner'), ('summary', '=like', 'Possible duplicate contact%')], order='id asc'):
    if P.browse(a.res_id).exists():
        seen.setdefault(a.res_id, a.create_date.date())
v3 = ('%s, oldest since %s' % (len(seen), min(seen.values()).strftime('%d-%m-%Y'))) if seen else 'none'
s2 = table(['Contact', 'Town', 'Number', 'Pending since'], [[P.browse(i).name, P.browse(i).city, P.browse(i).phone, seen[i].strftime('%d-%m-%Y')] for i in seen], [])
# 3. cheques received, date reached, not in the bank
REC = env['x_agw_fr_receipt'].sudo()
base = [('x_mode', '=', 'cheque'), ('x_state', 'in', ['with_collector', 'bank']), ('x_stline_id', '=', False)]
chq = REC.search(base + [('x_cheque_date', '<=', today)], order='x_cheque_date asc, id asc')
later = REC.search(base + [('x_cheque_date', '>', today)], order='x_cheque_date asc')
by = {}
for r in chq:
    by[r.x_cheque_date] = by.get(r.x_cheque_date, 0) + 1
v4 = ('%s, Rs %s. By cheque date: %s' % (len(chq), inr(sum(chq.mapped('x_amount'))), ', '.join(['%s (%s)' % (d.strftime('%d-%m'), by[d]) for d in sorted(by.keys())]))) if chq else 'none'
if later:
    v4 += '. Dated later: %s' % len(later)
ST = {'with_collector': 'With salesman', 'bank': 'In office, not in the bank yet'}
cols = ['Cheque date', 'Client', 'Cheque no.', 'Amount Rs', 'Taken by', 'Receipt', 'Where', 'Days']


def crow(r):
    return [r.x_cheque_date.strftime('%d-%m-%Y'), r.x_partner_id.commercial_partner_id.name, r.x_cheque_no, inr(r.x_amount), (r.x_collector_id.name or '').split(' ')[0].title(), r.x_name, ST.get(r.x_state, ''), max(0, (today - r.x_cheque_date).days)]


s3 = table(cols, [crow(r) for r in chq], [3, 7])
s3b = table(cols[:7], [crow(r)[:7] for r in later], [3])
# 4. online payments not matched
upi = REC.search([('x_mode', '=', 'upi'), ('x_state', '=', 'bank'), ('x_stline_id', '=', False)], order='id asc')
v5 = ('%s, Rs %s' % (len(upi), inr(sum(upi.mapped('x_amount'))))) if upi else 'none'
s4 = table(['Client', 'Amount Rs', 'Paid on', 'Receipt made', 'Receipt', 'Taken by'], [[r.x_partner_id.commercial_partner_id.name, inr(r.x_amount), r.x_paid_date.strftime('%d-%m-%Y') if r.x_paid_date else '-',
           (r.create_date + datetime.timedelta(hours=5, minutes=30)).strftime('%d-%m-%Y'), r.x_name, (r.x_collector_id.name or '').split(' ')[0].title()] for r in upi], [1])
# 5. ledger confirmations
M = env['x_agw_client_msg'].sudo()
c = {}
for m in M.search([('x_kind', '=', 'ledger')]):
    c[m.x_state] = c.get(m.x_state, 0) + 1
nsent = c.get('sent', 0) + c.get('yes', 0) + c.get('no', 0) + c.get('other', 0)
v6 = ('%s sent, %s Yes, %s No, %s no reply' % (nsent, c.get('yes', 0), c.get('no', 0) + c.get('other', 0), c.get('sent', 0))) if nsent else 'not started yet'
nos = M.search([('x_kind', '=', 'ledger'), ('x_state', 'in', ['no', 'other'])], order='x_reply_at desc')
s5 = table(['Client', 'Balance sent Rs', 'Reply', 'On'], [[m.x_name, inr(m.x_balance), m.x_reply, (m.x_reply_at + datetime.timedelta(hours=5, minutes=30)).strftime('%d-%m-%Y') if m.x_reply_at else ''] for m in nos], [1])

html = '''<!DOCTYPE html><html><head><meta charset="utf-8"/><style>body{font-family:Arial,"Noto Sans Devanagari","Noto Sans Gurmukhi",sans-serif;font-size:13px;color:#222}h1{font-size:21px;margin:0}h2{font-size:16px;margin:22px 0 6px;border-bottom:2px solid #b8862f;padding-bottom:3px}p{margin:4px 0}table{border-collapse:collapse;width:100%}tr{page-break-inside:avoid}th{background:#2b2f33;color:#fff;text-align:left;padding:5px 6px;font-size:12px}td{border-bottom:1px solid #ddd;padding:4px 6px;vertical-align:top}.r{text-align:right;white-space:nowrap}</style></head><body>'''
html += '<h1>Evening report, %s</h1><p>Aggarwal Glass Works: work still pending with the team</p>' % today.strftime('%d-%m-%Y')
html += '<h2>Cheques received but not deposited: %s</h2>%s' % (len(chq), s3 if chq else '<p>None.</p>')
if later:
    html += '<p style="margin-top:10px"><b>Dated later, nothing to do yet: %s</b></p>%s' % (len(later), s3b)
html += '<h2>Online payments not matched in the bank: %s</h2>%s' % (len(upi), s4 if upi else '<p>None.</p>')
html += '<h2>Duplicate contacts not checked: %s</h2>%s' % (len(seen), s2 if seen else '<p>None.</p>')
if nos:
    html += '<h2>Clients who said the ledger is not correct: %s</h2>%s' % (len(nos), s5)
html += '<h2>WhatsApp numbers wrong or missing: %s</h2>%s</body></html>' % (len(nums), s1 if nums else '<p>None.</p>')
pdf = env['ir.actions.report'].sudo()._run_wkhtmltopdf([html])
att = env['ir.attachment'].sudo().create({'name': 'Evening report %s.pdf' % today.strftime('%d-%m-%Y'), 'raw': pdf, 'mimetype': 'application/pdf', 'res_model': 'res.partner', 'res_id': 2688})
vals = [today.strftime('%d-%m-%Y'), v2, v3, v4, v5, v6]
log = 'pdf only'
if not env.context.get('agw_only_pdf'):
    tpl = env['whatsapp.template'].sudo().search([('template_name', '=', 'agw_evening_report'), ('status', '=', 'approved')], limit=1)
    log = 'template not approved yet'
    if tpl:
        for pid in [int(x) for x in (ICP.get_param('agw.evening.partner_ids') or '2688').split(',') if x.strip().isdigit()]:
            p = P.browse(pid).exists()
            data = {'wa_template_id': tpl.id, 'res_model': 'res.partner', 'res_ids': str([p.id]), 'phone': p.x_wa_mobile or p.phone, 'attachment_id': att.id}
            i = 1
            for v in vals:
                data['free_text_%d' % i] = v[:600]
                i += 1
            env['whatsapp.composer'].with_user(1).sudo().with_context(active_model='res.partner', active_ids=[p.id]).create(data).action_send_whatsapp_template()
        ICP.set_param('agw.evening.nums', ','.join([str(i) for i in nums.ids]) or '0')
        log = 'sent'
ICP.set_param('agw.evening.last', '%s | %s | att %s | %s' % (ist.strftime('%d-%m-%Y %H:%M'), log, att.id, ' / '.join(vals)))
