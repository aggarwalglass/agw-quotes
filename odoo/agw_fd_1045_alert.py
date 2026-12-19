# AGW Field Day: 10:45 AM check (scheduled action, Mon-Sat 10:45 IST). Built 19 Dec 2026 for Lakshay.
# If Sunil or Sandeep (ICP agw.fd.user_ids) has not chosen today in the AGW Receipts app (Field / Office / Absent) by 10:45,
# WhatsApp (template agw_field_day_alert) to ICP agw.fd.alert_partner_ids (Lakshay, Vidhi). Sunday skipped.
ICP = env['ir.config_parameter'].sudo()
SU = env['x_agw_fd_day'].sudo().env
now = datetime.datetime.now()
today = (now + datetime.timedelta(hours=5, minutes=30)).date()
users = [int(x) for x in (ICP.get_param('agw.fd.user_ids') or '31,32').split(',') if x.strip().isdigit()]
alerts = [int(x) for x in (ICP.get_param('agw.fd.alert_partner_ids') or '2688,27447').split(',') if x.strip().isdigit()]
tpl = SU['whatsapp.template'].search([('template_name', '=', 'agw_field_day_alert'), ('status', '=', 'approved')], limit=1)
if today.weekday() != 6:
    for u in SU['res.users'].with_context(active_test=False).browse(users).exists():
        if SU['x_agw_fd_day'].search_count([('x_user_id', '=', u.id), ('x_date', '=', today)]):
            continue
        for ap in SU['res.partner'].browse(alerts).exists():
            dg = ''.join([c for c in (ap.x_wa_mobile or ap.phone or '') if c.isdigit()])
            if len(dg) == 12 and dg.startswith('91'):
                dg = dg[2:]
            if not tpl or len(dg) != 10:
                continue
            try:
                comp = SU['whatsapp.composer'].with_context(active_model='res.partner', active_ids=[ap.id]).create({
                    'wa_template_id': tpl.id, 'res_model': 'res.partner', 'res_ids': str([ap.id]), 'phone': '+91' + dg,
                    'free_text_1': u.name or '', 'free_text_2': today.strftime('%A %d-%m-%Y'), 'free_text_3': 'No day chosen by 10:45 AM',
                    'free_text_4': 'Has not marked Field, Office or Absent in the AGW Receipts app yet. Please call him.'})
                comp.action_send_whatsapp_template()
            except Exception:
                pass
