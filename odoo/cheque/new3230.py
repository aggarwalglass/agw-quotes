ICP = env['ir.config_parameter'].sudo()
allowed = [int(x) for x in (ICP.get_param('agw.fr.confirm_user_ids') or '26,23,8').split(',') if x.strip().isdigit()]
if env.uid not in allowed and not env.user.has_group('base.group_system'):
    raise UserError('Only the accounts team can match receipts.')
r = records[:1].sudo()
if not r or r.x_state != 'bank' or r.x_stline_id:
    raise UserError('This receipt is not waiting for a bank match.')
REC = env['x_agw_fr_receipt'].sudo()
closed = REC.search(['|', ('x_stline_id', '!=', False), ('x_stline_ids', '!=', False)])
used = closed.mapped('x_stline_id').ids + closed.mapped('x_stline_ids').ids
since = min((r.x_signed_at or r.create_date).date(), r.x_paid_date or datetime.date.today()) - datetime.timedelta(days=7)
sts = env['account.bank.statement.line'].sudo().search([('journal_id.type', '=', 'bank'), ('partner_id', 'child_of', r.x_partner_id.commercial_partner_id.id), ('amount', '>', 0), ('date', '>=', since), ('is_reconciled', '=', True), ('id', 'not in', used)], order='date asc, id asc', limit=60)
if not sts:
    raise UserError('No bank entry of this client is free to match. First match the payment to the client in the bank, then come back here.')
# if exactly one combination adds up to the receipt, tick it already
hits = []
few = list(sts)[:12]
for mask in range(1, 2 ** len(few)):
    t = 0.0
    pick = []
    for i in range(len(few)):
        if (mask // (2 ** i)) % 2:
            t += few[i].amount
            pick.append(few[i].id)
    if abs(t - r.x_amount) < 0.01:
        hits.append(pick)
tick = hits[0] if len(hits) == 1 and len(sts) <= 12 else []
w = env['x_agw_fr_match'].create({'x_name': r.x_name, 'x_receipt_id': r.id, 'x_client': r.x_partner_id.commercial_partner_id.name, 'x_amount': r.x_amount,
    'x_line_ids': [(0, 0, {'x_name': s.move_id.name, 'x_stline_id': s.id, 'x_date': s.date, 'x_amount': s.amount, 'x_ref': s.payment_ref or '', 'x_use': s.id in tick}) for s in sts]})
action = {'type': 'ir.actions.act_window', 'name': 'Match bank entries', 'res_model': 'x_agw_fr_match', 'res_id': w.id, 'view_mode': 'form', 'views': [[7730, 'form']], 'target': 'new'}
