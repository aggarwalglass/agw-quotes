# AGW Voice Tasks page (website action /website/action/agw-voice). Page = attachment "agw_voice_tasks.html" (repo odoo/voice/app.html).
# It is served from Odoo so that a phone logged in to Odoo can use Odoo's own AI listening. Without a login the page still works
# with the phone's listening. The page itself holds no data; every request needs an approved phone (agw-voice-api).
att = env['ir.attachment'].sudo().search([('name', '=', 'agw_voice_tasks.html'), ('res_model', '=', 'ir.actions.server')], order='id desc', limit=1)
html = (att.raw or b'').decode('utf-8').replace('__ODOO_LOGIN__', '0' if env.user.share else '1')
response = request.make_response(html, headers=[('Content-Type', 'text/html; charset=utf-8'), ('Cache-Control', 'no-store')])
