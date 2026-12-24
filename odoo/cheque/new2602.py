# AGW Field Receipts: every 30 min. Cheque / UPI receipts "Waiting for bank match" are closed when Kalra has matched a bank line
# for the same client and amount (from 3 days before the receipt / cheque date). Salesman, Lakshay and the matcher get the WhatsApp. 8 Dec 2026.
ICP = env['ir.config_parameter'].sudo()
REC = env['x_agw_fr_receipt'].sudo()
wa = env['ir.actions.server'].sudo().browse(int(ICP.get_param('agw.fr.received_wa_action_id') or 0)).exists()
# waits until Meta approves the WhatsApp, so the salesman always gets his message
used = REC.search([('x_stline_id', '!=', False)]).mapped('x_stline_id').ids
used += REC.search([('x_stline_ids', '!=', False)]).mapped('x_stline_ids').ids  # 24 Dec 2026: entries matched by hand
ready = env['whatsapp.template'].sudo().search_count([('template_name', '=', 'agw_fr_received'), ('status', '=', 'approved')])
for r in (REC.search([('x_state', '=', 'bank'), ('x_stline_id', '=', False)]) if ready else REC.browse()):
    cp = r.x_partner_id.commercial_partner_id
    # cheques (often PDC) can clear only on/after the cheque date; UPI from 3 days before the receipt
    if r.x_mode == 'cheque' and r.x_cheque_date:
        since = r.x_cheque_date - datetime.timedelta(days=1)
    else:
        since = (r.x_paid_date or (r.x_signed_at or r.create_date).date()) - datetime.timedelta(days=3)
    cands = env['account.bank.statement.line'].sudo().search([('journal_id.type', '=', 'bank'), ('partner_id', 'child_of', cp.id),
        ('amount', '=', r.x_amount), ('date', '>=', since), ('is_reconciled', '=', True), ('id', 'not in', used)], order='date asc, id asc')
    chq = (r.x_cheque_no or '').strip().lstrip('0')
    st = (cands.filtered(lambda l: chq and chq in (l.payment_ref or '')) or cands)[:1]
    if r.x_paid_date and r.x_mode == 'upi':  # 24 Dec 2026: online payment entered later - the bank entry on / after the day the client paid
        utr = (r.x_utr or '').strip()
        st = (cands.filtered(lambda l: len(utr) >= 8 and utr in (l.payment_ref or '')) or cands.filtered(lambda l: l.date >= r.x_paid_date) or cands)[:1]
    if not st:
        continue
    used.append(st.id)
    r.write({'x_stline_id': st.id, 'x_state': 'done', 'x_received_at': datetime.datetime.now(), 'x_received_by': st.write_uid.id})
    r.message_post(body='Matched with bank entry %s (%s) on %s by %s. Receipt closed.' % (st.move_id.name, st.journal_id.name, st.date.strftime('%d-%m-%Y'), st.write_uid.name), subtype_xmlid='mail.mt_note')
    if wa:
        wa.with_context(active_model='x_agw_fr_receipt', active_ids=[r.id], agw_receiver=st.write_uid.id).run()
