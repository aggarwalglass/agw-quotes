# AGW PDF send (Party Ledger, group 26): checks the user may see the party / bill, then runs the core.
kind = env.context.get('agw_kind') or 'ledger'
rid = int(env.context.get('agw_id') or 0)
rec = env['account.move' if kind == 'bill' else 'res.partner'].browse(rid).exists()
if not rec:
    raise UserError('Not found.')
rec.check_access('read')
if not (kind == 'bill' or env['res.partner'].search_count([('id', '=', rec.id)])):
    raise UserError('This party is not in your list.')
action = env['ir.actions.server'].sudo().browse(CORE_ID).with_context(agw_kind=kind, agw_id=rid, agw_do=env.context.get('agw_do') or 'info', agw_by=env.user.name).run()
