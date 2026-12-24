# AGW client messages (24 Dec 2026, Lakshay): ledger confirmation (Yes / No) and "no paper receipts" notice to Sunil's and Sandeep's clients.
# Cron every 10 min. Sends only when ICP agw.lc.enabled = 1, 10:00-18:30 IST, few per run, daily cap. Records: x_agw_client_msg.
ICP = env['ir.config_parameter'].sudo()
M = env['x_agw_client_msg'].sudo()
now = datetime.datetime.utcnow()
ist = now + datetime.timedelta(hours=5, minutes=30)
AML = env['account.move.line'].sudo()


def inr(x):
    s = '%.2f' % abs(x)
    ip, dp = s.split('.')
    if len(ip) > 3:
        head = ip[:-3]
        parts = []
        while len(head) > 2:
            parts.insert(0, head[-2:])
            head = head[:-2]
        if head:
            parts.insert(0, head)
        ip = ','.join(parts) + ',' + ip[-3:]
    return ip if dp == '00' else ip + '.' + dp


# delivery result of what was sent
for r in M.search([('x_state', '=', 'sent'), ('x_msg_id', '!=', False)]):
    if r.x_msg_id.state in ('error', 'bounced', 'cancel'):
        r.write({'x_state': 'failed', 'x_note': r.x_msg_id.failure_reason or 'Not delivered on WhatsApp'})
# number corrected by the office -> goes again by itself
for r in M.search([('x_state', 'in', ['failed', 'nonum'])]):
    if r.x_partner_id.x_wa_mobile and r.x_partner_id.x_wa_mobile != r.x_phone:
        r.write({'x_state': 'queued', 'x_note': 'Number corrected, sending again', 'x_phone': r.x_partner_id.x_wa_mobile})
hm = ist.hour * 60 + ist.minute
test = env.context.get('agw_lc_ids')
if test or (ICP.get_param('agw.lc.enabled') == '1' and 600 <= hm <= 1110 and ist.weekday() != 6):
    day0 = now.replace(hour=0, minute=0, second=0, microsecond=0) if ist.hour >= 6 else now
    left = int(ICP.get_param('agw.lc.daily_max') or 150) - M.search_count([('x_sent_at', '>=', day0)])
    todo = M.browse(test) if test else M.search([('x_state', '=', 'queued')], order='id asc', limit=max(0, min(8, left)))
    for r in todo:
        p = r.x_partner_id
        tpl = env['whatsapp.template'].sudo().browse(int(ICP.get_param('agw.lc.tpl_' + r.x_kind) or 0)).exists()
        if not tpl or tpl.status != 'approved':
            continue
        if not p.x_wa_mobile:
            r.write({'x_state': 'nonum', 'x_note': 'No valid mobile number'})
            continue
        if r.x_kind == 'ledger':
            ls = AML.search([('partner_id', 'child_of', p.id), ('parent_state', '=', 'posted'), ('account_id.account_type', 'in', ['asset_receivable', 'liability_payable'])])
            bal = round(sum(ls.mapped('balance')), 2)
            # the ledger already goes with every wholesale bill (not with payments)
            if not test and env['whatsapp.message'].sudo().search_count([('mobile_number', '=', p.x_wa_mobile), ('wa_template_id', '=', 21), ('state', 'in', ['sent', 'delivered', 'read', 'replied']), ('create_date', '>=', now - datetime.timedelta(days=7))]):
                r.write({'x_state': 'skipped', 'x_note': 'Ledger already sent in the last 7 days'})
                continue
            if abs(bal) < 1:
                r.write({'x_state': 'skipped', 'x_note': 'Balance is nil'})
                continue
            txt = inr(bal) + (' (आपकी तरफ़ बाकी / ਤੁਹਾਡੇ ਵੱਲ ਬਾਕੀ)' if bal > 0 else ' (आपका एडवांस / ਤੁਹਾਡਾ ਐਡਵਾਂਸ)')
            vals = [p.name, ist.strftime('%d-%m-%Y'), txt]
        else:
            bal = 0.0
            vals = [p.name, ICP.get_param('agw.lc.office_phone') or '']
            if not vals[1]:
                continue
        data = {'res_model': 'res.partner', 'res_ids': str([p.id]), 'wa_template_id': tpl.id}
        i = 1
        for v in vals:
            data['free_text_%d' % i] = v
            i += 1
        try:
            env['whatsapp.composer'].with_user(1).sudo().with_context(active_model='res.partner', active_ids=[p.id], active_id=p.id).create(data).action_send_whatsapp_template()
            wm = env['whatsapp.message'].sudo().search([('wa_template_id', '=', tpl.id), ('mail_message_id.model', '=', 'res.partner'), ('mail_message_id.res_id', '=', p.id)], order='id desc', limit=1)
            r.write({'x_state': 'sent', 'x_sent_at': now, 'x_phone': p.x_wa_mobile, 'x_balance': bal, 'x_msg_id': wm.id, 'x_note': False})
        except Exception as e:
            r.write({'x_state': 'failed', 'x_phone': p.x_wa_mobile, 'x_note': ('%s' % e)[:200]})
