# AGW: send / share one bill or credit note as a PDF (button on the ledger and ageing entries). 24 Dec 2026.
mv = record.move_id
if mv.move_type not in ('out_invoice', 'out_refund') or mv.state != 'posted':
    raise UserError('This entry is not a bill or credit note.')
mv.check_access('read')
info = env['ir.actions.server'].sudo().browse(CORE_ID).with_context(agw_kind='bill', agw_id=mv.id, agw_do='info').run()['params']
word = 'Bill' if mv.move_type == 'out_invoice' else 'Credit Note'
action = {'type': 'ir.actions.client', 'tag': 'agw_pdf_share', 'params': {
    'kind': 'bill', 'rid': mv.id, 'ui_action': UI_ID, 'title': '%s %s' % (word, mv.name), 'party': mv.partner_id.name, 'info': info,
    'send_label': 'Send PDF to client', 'send_note': 'The %s PDF goes from the company WhatsApp number.' % word.lower(),
    'files': [{'label': 'Share PDF', 'url': '/report/pdf/account.report_invoice_with_payments/%s' % mv.id, 'name': ('%s - %s.pdf' % (word, mv.name)).replace('/', '-')}]}}
