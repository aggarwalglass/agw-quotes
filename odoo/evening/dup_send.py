# AGW duplicate contacts (24 Dec 2026, Lakshay): Kalra and Vidhi get each one on WhatsApp with two buttons: Same client / Different client.
NOW = datetime.datetime.utcnow() + datetime.timedelta(hours=5, minutes=30)
tpl = env['whatsapp.template'].sudo().search([('template_name', '=', 'agw_dup_contact'), ('status', '=', 'approved')], limit=1)


def line(p):
    b = int(round(p.x_ledger_balance or 0))
    return ', '.join([x for x in [p.name, p.phone or 'no number', p.city or '', 'balance Rs %s' % b if b else ''] if x])[:200]


if tpl and 9 <= NOW.hour < 20:
    for a in env['mail.activity'].sudo().search([('res_model', '=', 'res.partner'), ('summary', '=like', 'Possible duplicate contact%'), ('user_id', 'in', [23, 26]), ('x_wa_msg_id', '=', False), ('x_agw_dup_id', '!=', False)], order='id', limit=10):
        r = env['res.partner'].sudo().browse(a.res_id).exists()
        o = a.x_agw_dup_id
        p = a.user_id.partner_id
        if not r or not o or r.id == o.id or not o.active or not r.active:
            a.action_feedback(feedback='Already one contact')
            continue
        env['whatsapp.composer'].with_user(1).sudo().with_context(active_model='res.partner', active_ids=[p.id]).create({'wa_template_id': tpl.id, 'res_model': 'res.partner', 'res_ids': str([p.id]),
            'phone': p.x_wa_mobile or p.phone, 'free_text_1': line(r), 'free_text_2': line(o)}).action_send_whatsapp_template()
        wm = env['whatsapp.message'].sudo().search([('wa_template_id', '=', tpl.id), ('mail_message_id.res_id', '=', p.id)], order='id desc', limit=1)
        a.write({'x_wa_msg_id': wm.id, 'x_wa_state': 'sent', 'x_wa_sent_on': NOW.date()})
