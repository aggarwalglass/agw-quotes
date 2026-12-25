# AGW Voice Tasks: the staff member's WhatsApp answer (Done / Tomorrow / Next week button, or typed as a reply to the task).
today = (datetime.datetime.utcnow() + datetime.timedelta(hours=5, minutes=30)).date()


def plain(h):
    o, inside = '', False
    for ch in (h or ''):
        if ch == '<':
            inside = True
        elif ch == '>':
            inside = False
        elif not inside:
            o += ch
    return ' '.join(o.replace('&nbsp;', ' ').replace('&amp;', '&').split()).strip()


def ten(s):
    return ''.join([c for c in (s or '') if c.isdigit()])[-10:]


for m in records.sudo():
    if m.message_type != 'inbound' or not m.parent_id:
        continue
    t = env['x_agw_vtask'].sudo().search([('x_wa_msg_ids', 'like', ',%s,' % m.parent_id.id)], limit=1)
    if not t or t.x_state != 'open' or not ten(m.mobile_number) or ten(m.mobile_number) != ten(t.x_partner_id.x_wa_mobile):
        continue
    txt = plain(m.body)
    low = txt.lower()
    acts = env['mail.activity'].sudo().search([('res_model', '=', 'x_agw_vtask'), ('res_id', '=', t.id)])
    if low == 'done':
        t.write({'x_state': 'done', 'x_done_at': datetime.datetime.utcnow(), 'x_reply': 'Done'})
        for a in acts:
            a.action_feedback(feedback='Done (replied on WhatsApp)')
    elif low in ('tomorrow', 'next week'):
        d = today + datetime.timedelta(days=1 if low == 'tomorrow' else 7)
        t.write({'x_due': d, 'x_time': False, 'x_reply': 'Moved to %s' % d.strftime('%d-%m-%Y')})
        acts.write({'date_deadline': d})
    elif txt:
        t.write({'x_reply': txt[:300]})
