# Button "Ask owner to approve" on a draft customer invoice (4 Dec 2026): To-Do to the owner (ICP agw.owner.user_ids).
ICP = env['ir.config_parameter'].sudo()
ok_ids = [int(x) for x in (ICP.get_param('agw.owner.user_ids') or '8').split(',') if x.strip().isdigit()]
for m in records:
    for uid in ok_ids:
        m.sudo().activity_schedule('mail.mail_activity_data_todo', summary='Approve bill: %s' % (m.partner_id.commercial_partner_id.name or ''),
                                   note='%s asks to make this bill. %s' % (env.user.name, m.x_fs_status or ''), user_id=uid)
    m.message_post(body='%s asked the owner to approve this bill. %s' % (env.user.name, m.x_fs_status or ''), subtype_xmlid='mail.mt_note')
