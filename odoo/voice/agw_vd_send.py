# AGW Voice Tasks: send the WhatsApp of queued tasks (called by the app and every 5 minutes by the queue job).
# No WhatsApp between 21:00 and 08:00 IST (same rule as the other To-Dos) unless the speaker chose "send now".
IST = datetime.timedelta(hours=5, minutes=30)
h = (datetime.datetime.utcnow() + IST).hour
ok_time = 8 <= h < 21 or env.context.get('vd_now')
tpl = env['whatsapp.template'].sudo().search([('template_name', '=', 'agw_todo_general'), ('status', '=', 'approved')], limit=1)


def one(s, n):
    s = ' '.join((s or '').split()) or '-'
    return s if len(s) <= n else s[:n - 3] + '...'


for t in (records or env['x_agw_vtask']).sudo():
    if not ok_time or t.x_state != 'open' or t.x_wa_state != 'queued':
        continue
    p = t.x_partner_id
    num = p.x_wa_mobile or ''
    last = ''.join([c for c in num if c.isdigit()])[-10:]
    if not tpl or len(last) < 10:
        t.write({'x_wa_state': 'none'})
        continue
    act = env['mail.activity'].sudo().search([('res_model', '=', 'x_agw_vtask'), ('res_id', '=', t.id)], limit=1)
    due = act.date_deadline or t.x_due
    data = {'wa_template_id': tpl.id, 'res_model': 'res.partner', 'res_ids': str([p.id]), 'phone': num,
            'free_text_1': one(t.x_name, 120), 'free_text_2': one('Given by %s' % (t.x_by_id.name or ''), 100),
            'free_text_3': '%s%s' % (due.strftime('%d-%m-%Y') if due else '-', (' ' + t.x_time) if t.x_time else ''), 'free_text_4': one(t.x_note, 300)}
    WM = env['whatsapp.message'].sudo()
    before = WM.search([], order='id desc', limit=1).id or 0
    try:
        env['whatsapp.composer'].sudo().with_context(active_model='res.partner', active_id=p.id, active_ids=[p.id]).create(data).action_send_whatsapp_template()
        msg = WM.search([('id', '>', before), ('wa_template_id', '=', tpl.id)], order='id desc').filtered(lambda m: ''.join([c for c in (m.mobile_number or '') if c.isdigit()])[-10:] == last)[:1]
        if msg:
            t.write({'x_wa_state': 'sent', 'x_wa_msg_id': msg.id, 'x_wa_msg_ids': (t.x_wa_msg_ids or ',') + '%s,' % msg.id})
        else:
            t.write({'x_wa_state': 'failed'})
    except Exception as e:
        log('Voice Tasks WhatsApp failed: %s' % e, level='warning')
        t.write({'x_wa_state': 'failed'})
