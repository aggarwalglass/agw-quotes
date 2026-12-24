# AGW: client's reply to the ledger confirmation (Yes / No button, or typed on that message). 24 Dec 2026.
def plain(h):
    out = ''
    inside = False
    for ch in (h or ''):
        if ch == '<':
            inside = True
        elif ch == '>':
            inside = False
        elif not inside:
            out += ch
    return ' '.join(out.replace('&nbsp;', ' ').split()).strip()


for wm in records.sudo():
    if wm.message_type != 'inbound' or not wm.parent_id:
        continue
    r = env['x_agw_client_msg'].sudo().search([('x_msg_id', '=', wm.parent_id.id), ('x_kind', '=', 'ledger')], limit=1)
    if not r:
        continue
    txt = plain(wm.body)
    p = r.x_partner_id
    st = 'yes' if txt.startswith('हाँ') else ('no' if txt.startswith('नहीं') else 'other')
    r.write({'x_state': st, 'x_reply': txt[:200], 'x_reply_at': datetime.datetime.utcnow()})
    amt = 'Rs %.2f %s' % (abs(r.x_balance), 'due from the client' if r.x_balance >= 0 else 'advance with us')
    if st == 'yes':
        p.message_post(body='Ledger confirmed by the client on WhatsApp: %s, as on %s.' % (amt, r.x_sent_at.strftime('%d-%m-%Y')), subtype_xmlid='mail.mt_note')
    else:
        what = 'says the ledger is NOT correct' if st == 'no' else 'wrote about the ledger: "%s"' % txt[:150]
        p.message_post(body='The client %s (%s, sent %s).' % (what, amt, r.x_sent_at.strftime('%d-%m-%Y')), subtype_xmlid='mail.mt_note')
        uid = int(env['ir.config_parameter'].sudo().get_param('agw.lc.todo_user_id') or 23)
        p.activity_schedule('mail.mail_activity_data_todo', summary='Ledger not confirmed: %s' % p.name, user_id=uid,
                            note='The client %s. Balance sent: %s. Call the client, check the ledger and write the result here.' % (what, amt))
