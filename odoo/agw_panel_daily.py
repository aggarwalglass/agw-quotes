# AGW Panel Reading: daily check, run by a scheduled action at 11:00 IST (built 28 Dec 2026 for Lakshay).
# 1. Mon-Sat: no panel reading saved today by 11:00 -> WhatsApp reminder to Santosh Chandel (ICP agw.pr.partner_ids).
# 2. Monday: ONE message to Lakshay (ICP agw.pr.alert_partner_ids) for the last 7 days, ONLY if a reading was below
#    ICP agw.pr.min_pf or a working day has no reading. All well -> nothing is sent.
# Context agw_no_send = dry run; agw_day = 'YYYY-MM-DD' pretends that day.
ICP = env['ir.config_parameter'].sudo()
SU = env['x_agw_panel_reading'].sudo().env
RD = SU['x_agw_panel_reading']
IST = datetime.timedelta(hours=5, minutes=30)
dry = bool(env.context.get('agw_no_send'))
today = (datetime.datetime.now() + IST).date()
if env.context.get('agw_day'):
    today = datetime.datetime.strptime(env.context['agw_day'], '%Y-%m-%d').date()
LINK = 'https://aggarwalglass.github.io/agw-quotes/panel/'
MIN = float(ICP.get_param('agw.pr.min_pf') or 0.95)
START = datetime.date(2026, 12, 25)      # first day the app was used
log_out = []


def readings(d1, d2):
    a = datetime.datetime.combine(d1, datetime.time(0, 0)) - IST
    b = datetime.datetime.combine(d2, datetime.time(0, 0)) + datetime.timedelta(days=1) - IST
    return RD.search([('x_at', '>=', a), ('x_at', '<', b)], order='x_at')


def send(key, dflt, text):
    log_out.append([key, text])
    if dry:
        return
    tpl = SU['whatsapp.template'].search([('template_name', '=', 'agw_office_message'), ('status', '=', 'approved')], limit=1)
    for ap in SU['res.partner'].browse([int(x) for x in (ICP.get_param(key) or dflt).split(',') if x.strip().isdigit()]).exists():
        dg = ''.join([c for c in (ap.x_wa_mobile or ap.phone or '') if c.isdigit()])[-10:]
        if tpl and len(dg) == 10:
            comp = SU['whatsapp.composer'].with_context(active_model='res.partner', active_ids=[ap.id]).create({
                'wa_template_id': tpl.id, 'res_model': 'res.partner', 'res_ids': str([ap.id]), 'phone': '+91' + dg, 'free_text_1': text})
            comp.action_send_whatsapp_template()


if today.weekday() != 6 and not readings(today, today) and (dry or ICP.get_param('agw.pr.last_reminder') != str(today)):
    if not dry:
        ICP.set_param('agw.pr.last_reminder', str(today))
    send('agw.pr.partner_ids', '26363', 'संतोष जी, आज की पैनल रीडिंग ऐप में नहीं आई है। कृपया मीटर की फोटो डालें (नीचे वाली लाइन में WPF दिखना चाहिए): ' + LINK)

if today.weekday() == 0 and (dry or ICP.get_param('agw.pr.last_weekly') != str(today)):
    d1 = today - datetime.timedelta(days=7)
    d2 = today - datetime.timedelta(days=1)
    rs = readings(d1, d2)
    low = rs.filtered(lambda r: r.x_low)
    done = set([(r.x_at + IST).date() for r in rs])
    days = [d1 + datetime.timedelta(days=i) for i in range(7)]
    missed = [d for d in days if d >= START and d.weekday() != 6 and d not in done]
    bits = []
    if low:
        lc = [r.x_cos for r in low if r.x_cos < MIN]
        lw = [r.x_wpf for r in low if r.x_has_wpf and r.x_wpf < MIN]
        if lc:
            bits.append('Power factor was below %.2f in %s of %s readings, lowest %.2f' % (MIN, len(lc), len(rs), min(lc)))
        if lw:
            bits.append('weekly average (WPF) was below %.2f in %s readings, lowest %.2f' % (MIN, len(lw), min(lw)))
        if not lc and not lw:
            bits.append('a low number read from the photo was changed by hand in %s readings' % len(low))
        if low[-1].x_photo_url:
            bits.append('last photo ' + low[-1].x_photo_url)
    if missed:
        bits.append('no reading on ' + ', '.join([d.strftime('%a %d-%m') for d in missed]))
    if bits:
        if not dry:
            ICP.set_param('agw.pr.last_weekly', str(today))
        send('agw.pr.alert_partner_ids', '2688', 'PANEL, week %s to %s: %s.' % (d1.strftime('%d-%m'), d2.strftime('%d-%m'), '; '.join(bits)))
action = {'type': 'ir.actions.act_window_close', 'agw': log_out}
