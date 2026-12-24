# AGW: "Change client group" on the contact - accounts team and admins only
if env.uid not in (8, 23, 26) and not env.user.has_group('base.group_system'):
    raise UserError('Only the accounts team can change the client group.')
r = record.commercial_partner_id or record
cur = ', '.join([c.name for c in r.sudo().category_id if (c.name or '').startswith('1004')])
action = {'type': 'ir.actions.act_window', 'name': 'Change client group', 'res_model': 'x_agw_group_wiz', 'view_mode': 'form', 'views': [[VIEW_ID, 'form']], 'target': 'new',
          'context': {'default_x_name': r.name, 'default_x_partner_id': r.id, 'default_x_current': cur or 'No group'}}
