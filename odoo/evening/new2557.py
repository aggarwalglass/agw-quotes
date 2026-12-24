# Pavas 5 Dec 2026 18:18: "All the To-Dos should close automatically once the required action is taken by any user."
# Every 15 minutes: each kind of system To-Do is checked against the record it belongs to; when the action is done, it is marked done.
# Manual reminders people write themselves (lead follow-ups, calls ...) are not touched.
ACT = env['mail.activity'].sudo()
done = {}

def close(a, why):
    if not a.exists():
        return
    try:
        a.action_feedback(feedback=why)
    except Exception:
        # some records close their own To-Do as soon as it is touched
        if a.exists():
            return
    k = (a.summary or '').split(':')[0][:40]
    done[k] = done.get(k, 0) + 1

def rec(a):
    try:
        r = env[a.res_model].sudo().browse(a.res_id).exists()
    except Exception:
        r = False
    return r

def lot_go_placed(lot):
    return env['x_agw_glass_order'].sudo().with_context(active_test=False).search_count([('x_lot_id', '=', lot.id), ('x_state', 'not in', ['draft', 'cancel'])]) > 0

RULES = [
    # (model, summary starts with (lower case), test(record, activity) -> reason or False)
    # 9 Dec 2026: the red-flag reminder ends once the go-ahead is given (lot at Red Flag Approved or later, or go-ahead date filled)
    ('x_tostem_lot', 'send lixil reminder by hand: red-flag', lambda r, a: (bool(r.x_redflag_date) or (r.x_stage_id.x_sequence or 0) >= 45) and 'Red-flag go-ahead given'),
    ('sale.order', 'client overpaid', lambda r, a: (r.x_client_balance or 0) >= -500 and 'Overpayment settled'),
    ('sale.order', 'place glass order', lambda r, a: (not r.x_glass_pending) and 'Glass order placed'),
    ('sale.order', 'check the wcs before it goes to lixil', lambda r, a: all([(l.x_stage_id.x_sequence or 0) >= 40 for l in env['x_tostem_lot'].sudo().search([('x_sale_order_id', '=', r.id), ('x_active', '=', True)])]) and 'WCS sent to LIXIL'),
    ('x_tostem_lot', 'check the wcs before it goes to lixil', lambda r, a: (r.x_stage_id.x_sequence or 0) >= 40 and 'WCS sent to LIXIL'),
    ('x_tostem_lot', 'pay lixil', lambda r, a: all([(x.x_paid_pct or 0) >= 0.995 for x in env['x_tostem_lixil'].sudo().search([('x_lot_id', '=', r.id)])]) and env['x_tostem_lixil'].sudo().search_count([('x_lot_id', '=', r.id), ('x_final_dp', '>', 0)]) > 0 and 'LIXIL paid in full'),
    ('x_tostem_lot', 'glass receipt', lambda r, a: bool(r.x_glass_recd_date) and 'Glass received'),
    ('x_tostem_lot', 'order glass', lambda r, a: (lot_go_placed(r) or ((r.x_glass_order_no or '').strip() not in ('', 'NA'))) and 'Glass ordered'),
    ('x_tostem_lot', 'review glass order', lambda r, a: lot_go_placed(r) and 'Glass order placed'),
    ('x_tostem_lot', 'ask lixil for glass drawings', lambda r, a: (bool(r.x_act_drg_date) or r.x_glass_drg_state == 'ok' or (r.x_stage_id.x_sequence or 0) >= 52) and 'Glass drawings received'),
    ('x_tostem_lot', 'club before lixil', lambda r, a: (bool(r.x_clubbed_into_id) or (r.x_stage_id.x_sequence or 0) >= 40) and 'Clubbed / sent to LIXIL'),
    ('x_tostem_lot', 'record the lixil payment to move the lot', lambda r, a: (not r.x_lixil_hold_stage_id) and 'LIXIL payment recorded'),
    ('x_tostem_lot', 'final size scan could not be read', lambda r, a: (env['x_tostem_window'].sudo().search_count([('x_lot_id', '=', r.id), ('x_f_removed', '=', False)]) > 0 and env['x_tostem_window'].sudo().search_count([('x_lot_id', '=', r.id), ('x_f_removed', '=', False), ('x_f_width', 'in', [0, False])]) == 0) and 'Final sizes are in'),
    # 23 Dec 2026: scan no longer needed once glass is ordered, or where the dealer orders the glass; DP draft once the DP is approved
    ('x_tostem_lot', 'upload the final size scan', lambda r, a: ((bool(r.x_glass_ordered_date) and 'Glass already ordered') or (str(r.x_zone_id.id) in (env['ir.config_parameter'].sudo().get_param('agw.glass.dealer_zone_ids') or '').replace(' ', '').split(',') and 'Dealer orders the glass in this zone'))),
    ('x_tostem_lot', 'review dp reply draft', lambda r, a: bool(r.x_drg_approval_date and a.create_date and r.x_drg_approval_date >= a.create_date.date()) and 'DP / drawings already approved'),
    ('x_tostem_lot', 'hubspot: log-in', lambda r, a: bool(r.x_hs_login_sync) and 'HubSpot log-in form filled'),
    ('x_tostem_lot', 'hubspot: order', lambda r, a: bool(r.x_hs_order_sync) and 'HubSpot order details filled'),
    ('x_agw_glass_order', 'check and place glass order', lambda r, a: r.x_state != 'draft' and 'Glass order placed / closed'),
    ('x_agw_glass_order', 'glass order not placed', lambda r, a: r.x_state != 'draft' and 'Glass order placed / closed'),
    ('x_agw_glass_order', 'not done: place', lambda r, a: r.x_state != 'draft' and 'Glass order placed / closed'),
    ('x_agw_glass_order', 'confirm glass quantity', lambda r, a: r.x_state != 'draft' and 'Glass order placed / closed'),
    ('x_agw_glass_order', 'enter glass pieces', lambda r, a: (bool(r.x_line_ids) or r.x_state in ('received', 'cancel')) and 'Pieces entered'),
    ('x_agw_glass_order', 'check glass pieces', lambda r, a: r.x_state != 'draft' and 'Glass order placed / closed'),
    ('x_agw_glass_order', 'vendor pi', lambda r, a: (bool(r.x_pi_conf_date) or r.x_state in ('received', 'cancel')) and 'PI confirmed / order closed'),
    ('x_agw_glass_rfq', 'glass quote received', lambda r, a: r.x_state in ('confirmed', 'cancel') and 'Quote request closed'),
    ('x_agw_glass_rfq', 'not done', lambda r, a: (r.x_state != 'draft' and not r.x_app_send_uid) and 'Request sent / closed'),
    ('x_agw_lixil_inv', 'raise the client invoice', lambda r, a: r.x_client_inv_state not in ('pending', False) and 'Client invoice raised'),
    ('x_agw_lixil_slip', 'pick the lot', lambda r, a: r.x_state != 'todo' and 'Lot picked'),
    ('x_agw_rfq_device', 'approve app device', lambda r, a: r.x_status != 'requested' and 'Device approved / refused'),
    ('x_agw_client_receipt', 'allocate receipt', lambda r, a: r.x_state == 'done' and 'Receipt allocated'),
    ('x_agw_wcs_issue', 'fix the wcs by hand', lambda r, a: r.x_state == 'fixed' and 'WCS fixed'),
    ('x_agw_wcs_issue', 'check the new wcs', lambda r, a: r.x_state == 'fixed' and 'WCS checked'),
    # 24 Dec 2026: Odoo 19 has no "mobile" field on contacts, so these never closed; a usable WhatsApp number closes them now
    ('account.move', 'fix whatsapp number', lambda r, a: bool(r.partner_id.x_wa_mobile or r.partner_id.commercial_partner_id.x_wa_mobile) and 'Phone number corrected'),
    ('account.move', 'whatsapp not delivered', lambda r, a: bool(r.partner_id.x_wa_mobile) and (r.partner_id.x_wa_mobile[-10:] not in ''.join([c for c in (r.x_wa_status or '') if c.isdigit()])) and 'Phone number corrected'),
]

for model, start, test in RULES:
    for a in ACT.search([('res_model', '=', model), ('summary', '=ilike', start + '%')]):
        if not a.exists():
            continue
        r = rec(a)
        if not r:
            # the record was deleted; the To-Do is left over
            a.unlink()
            done['Record deleted'] = done.get('Record deleted', 0) + 1
            continue
        try:
            why = test(r, a)
        except Exception:
            why = False
        if why:
            close(a, why)

# LIXIL mail To-Dos carry the mail event id in brackets: "LIXIL mail: ... [149]"
for a in ACT.search([('res_model', '=', 'x_tostem_lot'), ('summary', '=like', 'LIXIL mail:%')]):
    s = a.summary or ''
    i = s.rfind('[')
    j = s.rfind(']')
    eid = s[i + 1:j] if i >= 0 and j > i else ''
    if eid.isdigit():
        ev = env['x_tostem_mail_event'].sudo().browse(int(eid)).exists()
        if not ev or ev.x_state in ('done', 'superseded'):  # 24 Dec 2026: 'No match' is not handled
            close(a, 'LIXIL mail handled')

if done:
    env['ir.config_parameter'].sudo().set_param('agw.todo_closer.last', '%s %s' % ((datetime.datetime.utcnow() + datetime.timedelta(hours=5, minutes=30)).strftime('%d/%m %H:%M'), done))
