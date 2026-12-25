# AGW Voice Tasks: To-Do marked done in Odoo -> the task is done in the app too.
for a in records.sudo():
    t = env['x_agw_vtask'].sudo().browse(a.res_id).exists()
    if t and t.x_state == 'open':
        t.write({'x_state': 'done', 'x_done_at': datetime.datetime.utcnow()})
