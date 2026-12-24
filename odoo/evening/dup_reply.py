# AGW duplicate contacts: reply of Kalra / Vidhi. Same client = the newer contact is merged into the older one; Different client = both stay.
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
    return ' '.join(out.replace('&nbsp;', ' ').split()).strip().lower()


for m in records.sudo():
    if m.message_type != 'inbound' or not m.parent_id:
        continue
    a = env['mail.activity'].sudo().search([('x_wa_msg_id', '=', m.parent_id.id), ('summary', '=like', 'Possible duplicate contact%')], limit=1)
    if not a:
        continue
    u = a.user_id
    mine = ''.join([c for c in (u.partner_id.x_wa_mobile or u.partner_id.phone or '') if c.isdigit()])[-10:]
    if not mine or ''.join([c for c in (m.mobile_number or '') if c.isdigit()])[-10:] != mine:
        continue
    env['ir.actions.server'].sudo().browse(DECIDE_ID).with_context(agw_act=a.id, agw_uid=u.id, agw_choice={'same client': 'same', 'different client': 'diff'}.get(plain(m.body), '')).run()
