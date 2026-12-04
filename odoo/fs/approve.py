# Button "Approve bill (owner)" on a draft customer invoice (4 Dec 2026): only ICP agw.owner.user_ids (Lakshay).
ICP = env['ir.config_parameter'].sudo()
ok_ids = [int(x) for x in (ICP.get_param('agw.owner.user_ids') or '8').split(',') if x.strip().isdigit()]
if env.uid not in ok_ids:
    raise UserError('Only the owner can approve this bill.')
for m in records:
    m.sudo().write({'x_fs_bill_ok': True})
    acts = env['mail.activity'].sudo().search([('res_model', '=', 'account.move'), ('res_id', '=', m.id), ('summary', '=like', 'Approve bill%')])
    if acts:
        acts.action_feedback(feedback='Approved by %s.' % env.user.name)
    m.message_post(body='Bill approved by %s although the field staff collection target was not met.' % env.user.name, subtype_xmlid='mail.mt_note')
