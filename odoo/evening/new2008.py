# AGW: send posted customer invoices / credit notes on WhatsApp (and ledger+ageing to wholesale clients)
CUTOFF = '2026-11-26 07:30:03'
INV = env['whatsapp.template'].browse(19)
CN = env['whatsapp.template'].browse(20)
LED = env['whatsapp.template'].browse(21)
INTERNAL = ['PAYTM BILL', 'SMALL RC', 'BIG RC', 'TOUGHENED ORDER', 'TRIPLICATE', 'STAFF', 'SALARY', 'IMPREST', 'SLP APPLIANCES', 'AGGARWAL TOUGHENED']
wholesale_tags = env['res.partner.category'].search([('id', 'child_of', [189, 190])]).ids
moves = env['account.move'].search([('move_type', 'in', ['out_invoice', 'out_refund']), ('state', '=', 'posted'), ('x_wa_sent', '=', False), ('create_date', '>=', CUTOFF)], order='id', limit=40)
for move in moves:
    tmpl = INV if move.move_type == 'out_invoice' else CN
    if tmpl.status != 'approved':
        continue
    partner = move.partner_id
    cp = partner.commercial_partner_id
    pname = (cp.name or '').upper()
    if [k for k in INTERNAL if k in pname]:
        move.write({'x_wa_sent': True, 'x_wa_status': 'Skipped (internal account)'})
        continue
    if not partner.x_wa_mobile:
        why = 'no mobile number' if not (partner.phone or '').strip() else 'invalid mobile number "%s"' % partner.phone
        move.write({'x_wa_sent': True, 'x_wa_failed': True, 'x_wa_status': 'Not sent: %s' % why})
        cp.write({'x_wa_problem': 'Bills cannot be sent on WhatsApp: %s. Please correct the Phone field.' % why})
        move.message_post(body='WhatsApp not sent: %s. Correct the customer phone number.' % why)
        # 3 Dec 2026 (Lakshay): field staff (group 185: Sunil, Sandeep) add the number from the receipt app ("WhatsApp numbers" list);
        # the To-Do goes to Kalra (23) and Vidhi (26), due in 2 days, and closes by itself when the number is added.
        if move.invoice_user_id and 185 in move.invoice_user_id.all_group_ids.ids:
            for fix_uid in [23, 26]:
                move.activity_schedule('mail.mail_activity_data_todo', date_deadline=datetime.date.today() + datetime.timedelta(days=2), summary='Fix WhatsApp number: %s' % cp.name, note='Bill %s was not sent on WhatsApp: %s. %s has been asked to add the number from the receipt app; if it is still missing, correct the phone number on the customer.' % (move.name, why, move.invoice_user_id.name), user_id=fix_uid)
        else:
            # 24 Dec 2026 (Lakshay): never to him - bills without a salesman, or his own, go to Kalra (23) and Vidhi (26); one To-Do per client
            for fix_uid in ([move.invoice_user_id.id] if move.invoice_user_id and move.invoice_user_id.id not in (1, 8) else [23, 26]):
                if not env['mail.activity'].sudo().search_count([('summary', '=', 'Fix WhatsApp number: %s' % cp.name), ('user_id', '=', fix_uid)]):
                    move.activity_schedule('mail.mail_activity_data_todo', summary='Fix WhatsApp number: %s' % cp.name, note='Bill %s was not sent on WhatsApp: %s. Correct the phone number on the customer.' % (move.name, why), user_id=fix_uid)
        continue
    move.write({'x_wa_sent': True, 'x_wa_status': 'Sending'})
    try:
        c = env['whatsapp.composer'].with_context(active_model='account.move', active_ids=move.ids, active_id=move.id).create({'res_model': 'account.move', 'res_ids': str(move.ids), 'wa_template_id': tmpl.id})
        c.action_send_whatsapp_template()
    except Exception as e:
        move.write({'x_wa_failed': True, 'x_wa_status': 'Not sent: %s' % e})
        move.message_post(body='WhatsApp send failed: %s' % e)
        move.activity_schedule('mail.mail_activity_data_todo', summary='WhatsApp failed: %s' % cp.name, note='Bill %s could not be sent: %s' % (move.name, e), user_id=(move.invoice_user_id.id if move.invoice_user_id.id not in (False, 1, 8) else 23))
        continue
    if LED.status == 'approved' and cp.x_wa_mobile and set(cp.category_id.ids) & set(wholesale_tags):
        try:
            c2 = env['whatsapp.composer'].with_context(active_model='res.partner', active_ids=cp.ids, active_id=cp.id).create({'res_model': 'res.partner', 'res_ids': str(cp.ids), 'wa_template_id': LED.id})
            c2.action_send_whatsapp_template()
        except Exception as e:
            move.message_post(body='WhatsApp ledger send failed: %s' % e)
