# AGW Field Day nightly job (scheduled action, every night ~23:45 IST). Built 5 Dec 2026.
# 1) Days still running are closed as "Not ended (auto closed)" with a flag: no closing reading -> office checks before paying.
# 19 Dec: also checks out the Odoo Attendance of days left open.
# 2) Promises / cheques to collect: after the promised date, marked Kept (an app receipt or a bank/cash credit to that
#    client since the visit) or Missed.
now = datetime.datetime.now()
today = (now + datetime.timedelta(hours=5, minutes=30)).date()
SU = env['x_agw_fd_day'].sudo().env
for d in SU['x_agw_fd_day'].search([('x_state', '=', 'open'), ('x_date', '<=', today)]):
    fl = [f for f in (d.x_flags or '').split('\n') if f.strip()]
    fl.append('Day was not ended in the app (no closing meter reading).')
    d.write({'x_state': 'auto', 'x_flags': '\n'.join(fl)})
    if d.x_att_id and not d.x_att_id.check_out:
        d.x_att_id.write({'check_out': max(d.x_gps_last or d.x_start_at or d.x_att_id.check_in, d.x_att_id.check_in + datetime.timedelta(minutes=1))})
    d.message_post(body='Day not ended in the app - closed automatically at night.', subtype_xmlid='mail.mt_note')
for v in SU['x_agw_fd_visit'].search([('x_promise_state', '=', 'open'), ('x_promise_date', '<', today)]):
    since = v.x_in_at or v.create_date
    paid = SU['x_agw_fr_receipt'].search_count([('x_partner_id', '=', v.x_partner_id.id), ('create_date', '>=', since), ('x_state', '!=', 'cancelled')])
    if not paid:
        p = v.x_partner_id.commercial_partner_id
        paid = SU['account.move.line'].search_count([('partner_id', 'child_of', p.id), ('parent_state', '=', 'posted'),
                                                     ('account_id.account_type', '=', 'asset_receivable'), ('credit', '>', 0),
                                                     ('date', '>=', since.date()), ('move_id.journal_id.type', 'in', ('bank', 'cash'))])
    v.write({'x_promise_state': 'kept' if paid else 'missed'})
# 19 Dec 2026: office days not ended in the app -> attendance checked out at 7 PM IST of that day
for d in SU['x_agw_fd_day'].search([('x_kind', '=', 'office'), ('x_date', '<=', today), ('x_att_id', '!=', False)]):
    a = d.x_att_id
    if a.check_out:
        continue
    seven = datetime.datetime(d.x_date.year, d.x_date.month, d.x_date.day, 13, 30)
    a.write({'check_out': seven if seven > a.check_in else a.check_in + datetime.timedelta(minutes=1)})
    d.message_post(body='Office day not ended in the app - attendance checked out at 7 PM.', subtype_xmlid='mail.mt_note')
