# AGW: track delivery of WhatsApp bills/ledgers and flag failures
CUTOFF = '2026-11-26 07:30:03'
LABEL = {'outgoing': 'Queued', 'sent': 'Sent', 'delivered': 'Delivered', 'read': 'Read', 'error': 'Not delivered', 'bounced': 'Not delivered', 'cancel': 'Cancelled'}
CODES = {'131026': 'number is not on WhatsApp or cannot receive messages', '131021': 'number is the same as our business number', '131049': 'held back by Meta (too many business messages to this number)', '131048': 'blocked by Meta spam limit', '131042': 'Meta payment problem', '131047': 'reply window expired', '130472': 'number is in a Meta test group, will retry', '131053': 'attachment could not be uploaded', '131000': 'Meta error'}
msgs = env['whatsapp.message'].search([('message_type', '=', 'outbound'), ('create_date', '>=', CUTOFF), ('mail_message_id.model', 'in', ['account.move', 'res.partner'])], order='id')
for m in msgs:
    if m.x_wa_synced == m.state:
        continue
    mm = m.mail_message_id
    rec = env[mm.model].browse(mm.res_id).exists()
    failed = m.state in ('error', 'bounced')
    reason = ''
    if failed:
        raw = m.failure_reason or 'unknown error'
        code = raw.split(':')[0].strip()
        reason = CODES.get(code, raw)
        reason = '%s (number used: %s)' % (reason, m.mobile_number)
    if rec and mm.model == 'account.move':
        cp = rec.partner_id.commercial_partner_id
        if failed:
            rec.write({'x_wa_failed': True, 'x_wa_status': 'Not delivered: %s' % reason})
            cp.write({'x_wa_problem': 'Last WhatsApp bill was not delivered: %s' % reason})
            rec.message_post(body='WhatsApp not delivered: %s. Check the customer phone number.' % reason)
            # 24 Dec 2026 (Lakshay): never to him; one To-Do per client
            for fix_uid in ([rec.invoice_user_id.id] if rec.invoice_user_id and rec.invoice_user_id.id not in (1, 8) else [23, 26]):
                if not env['mail.activity'].sudo().search_count([('summary', '=', 'WhatsApp not delivered: %s' % cp.name), ('user_id', '=', fix_uid)]):
                    rec.activity_schedule('mail.mail_activity_data_todo', summary='WhatsApp not delivered: %s' % cp.name, note='Bill %s was not delivered on WhatsApp: %s. Check the phone number.' % (rec.name, reason), user_id=fix_uid)
        else:
            rec.write({'x_wa_failed': False, 'x_wa_status': LABEL.get(m.state, m.state)})
            if m.state in ('delivered', 'read') and cp.x_wa_problem:
                cp.write({'x_wa_problem': False})
    elif rec and mm.model == 'res.partner' and failed:
        rec.write({'x_wa_problem': 'Ledger statement was not delivered on WhatsApp: %s' % reason})
        rec.message_post(body='WhatsApp ledger not delivered: %s' % reason)
    m.write({'x_wa_synced': m.state})
