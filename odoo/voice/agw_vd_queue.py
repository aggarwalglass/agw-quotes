# AGW Voice Tasks: WhatsApps kept back at night go out from 08:00 IST.
q = env['x_agw_vtask'].sudo().search([('x_state', '=', 'open'), ('x_wa_state', '=', 'queued')], order='id', limit=40)
if q:
    env['ir.actions.server'].sudo().browse(int(env['ir.config_parameter'].sudo().get_param('agw.vd.send_action_id'))).with_context(active_model='x_agw_vtask', active_id=q[0].id, active_ids=q.ids).run()
