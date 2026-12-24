# AGW PDF send - core (24 Dec 2026, Lakshay). Sends the ledger (+ ageing) or a bill as a real PDF from the company WhatsApp
# number, with the approved templates. Runs only in sudo mode, called by "AGW PDF send" (Party Ledger) and the Receipts app API.
# context: agw_kind ledger|bill, agw_id, agw_do info|send|shared, agw_by (name)
if not env.su:
    raise UserError('Not allowed.')
kind = env.context.get('agw_kind') or 'ledger'
rid = int(env.context.get('agw_id') or 0)
do = env.context.get('agw_do') or 'info'
by = env.context.get('agw_by') or env.user.name
why = ''
if kind == 'bill':
    rec = env['account.move'].browse(rid).exists()
    if not rec or rec.move_type not in ('out_invoice', 'out_refund') or rec.state != 'posted':
        raise UserError('Bill not found.')
    p = rec.partner_id
    tmpl = env['whatsapp.template'].browse(19 if rec.move_type == 'out_invoice' else 20)
    what = 'Bill %s' % rec.name if rec.move_type == 'out_invoice' else 'Credit note %s' % rec.name
else:
    rec = env['res.partner'].browse(rid).exists().commercial_partner_id
    if not rec:
        raise UserError('Party not found.')
    p = rec
    tmpl = env['whatsapp.template'].browse(21)
    what = 'Ledger with ageing'
    rows = env['account.move.line']._read_group([('partner_id', 'child_of', rec.id), ('parent_state', '=', 'posted'), ('account_id.account_type', '=', 'liability_payable')], [], ['balance:sum'])
    if abs((rows and rows[0][0]) or 0.0) > 1:
        why = 'We also buy from this party, so the balance in the company message would not match the ledger. Use Share PDF.'
wa = p.x_wa_mobile or ''
if not wa:
    why = 'No valid mobile number saved for this party. Add it first, or use Share PDF.'
elif tmpl.status != 'approved':
    why = 'The company WhatsApp message is not approved at the moment. Use Share PDF.'
last = env['whatsapp.message'].search([('wa_template_id', '=', tmpl.id), ('mail_message_id.model', '=', rec._name), ('mail_message_id.res_id', '=', rec.id), ('state', 'in', ['outgoing', 'sent', 'delivered', 'read'])], order='id desc', limit=1)
last_txt = ''
if last:
    last_txt = '%s (%s)' % ((last.create_date + datetime.timedelta(hours=5, minutes=30)).strftime('%d/%m/%Y %I:%M %p'), {'outgoing': 'sending'}.get(last.state, last.state))
out = {'ok': True, 'phone': ('%s %s' % (wa[3:8], wa[8:])) if wa else '', 'why': why, 'last': last_txt}
if do == 'shared':
    rec.message_post(body='%s: PDF opened for sharing by %s.' % (what, by), subtype_xmlid='mail.mt_note')
elif do == 'send':
    if why:
        raise UserError(why)
    if last and last.create_date > datetime.datetime.now() - datetime.timedelta(minutes=2):
        raise UserError('This was sent to the client just now. Please wait 2 minutes before sending it again.')
    if not env.context.get('agw_test'):
        # as the system user: the app calls this without a login, and the template fields are not readable for that user
        env['whatsapp.composer'].with_user(1).sudo().with_context(active_model=rec._name, active_ids=rec.ids, active_id=rec.id).create({'res_model': rec._name, 'res_ids': str(rec.ids), 'wa_template_id': tmpl.id}).action_send_whatsapp_template()
    rec.message_post(body='%s sent to %s as a PDF from the company WhatsApp by %s.' % (what, wa, by), subtype_xmlid='mail.mt_note')
    out['msg'] = '%s sent to %s from the company number.' % (what, out['phone'])
action = {'type': 'ir.actions.client', 'tag': 'agw_pdf_result', 'params': out}
