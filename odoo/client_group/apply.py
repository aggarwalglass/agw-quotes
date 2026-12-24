if env.uid not in (8, 23, 26) and not env.user.has_group('base.group_system'):
    raise UserError('Only the accounts team can change the client group.')
if not record.x_new_id:
    raise UserError('Pick the new group.')
env['ir.actions.server'].sudo().browse(CORE_ID).with_context(agw_partner=record.x_partner_id.id, agw_tag=record.x_new_id.id, agw_user=0, agw_by='Changed by %s.' % env.user.name).run()
action = {'type': 'ir.actions.client', 'tag': 'soft_reload'}
