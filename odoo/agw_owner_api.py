# AGW Owner dashboard (website action /website/action/agw-owner). Built 4 Dec 2026 for Lakshay.
# Only users in ICP agw.owner.user_ids (Lakshay = 8); others are sent to the Odoo login.
# Page = attachment "agw_owner_dashboard.html" (repo odoo/owner_dashboard.html). op=data -> numbers for each field
# staff member (ICP agw.fr.user_ids) from server action "AGW Field Staff Calc" (ICP agw.fs.calc_action_id).
P = request.params
ICP = env['ir.config_parameter'].sudo()
ok_ids = [int(x) for x in (ICP.get_param('agw.owner.user_ids') or '8').split(',') if x.strip().isdigit()]
if env.uid not in ok_ids:
    response = request.redirect('/web/login?redirect=/website/action/agw-owner')
elif (P.get('op') or '') == 'data':
    try:
        aid = int(ICP.get_param('agw.fs.calc_action_id') or 0)
        people = []
        for x in (ICP.get_param('agw.fr.user_ids') or '31,32').split(','):
            if not x.strip().isdigit():
                continue
            res = env['ir.actions.server'].sudo().browse(aid).with_context(agw_uid=int(x), agw_part='both', agw_month=(P.get('month') or '')[:7]).run()
            d = (res or {}).get('agw') or {}
            nm = (d.get('name') or '').split(' ')
            d['short'] = (nm[0] if nm else '').title()
            people.append(d)
        at = (datetime.datetime.now() + datetime.timedelta(hours=5, minutes=30)).strftime('%d-%m-%Y %I:%M %p')
        response = request.make_json_response({'ok': True, 'people': people, 'at': at}, headers=[('Cache-Control', 'no-store')])
    except Exception as ex:
        env.cr.rollback()
        response = request.make_json_response({'ok': False, 'error': '%s' % ex})
else:
    att = env['ir.attachment'].sudo().search([('name', '=', 'agw_owner_dashboard.html'), ('res_model', '=', 'ir.actions.server')], limit=1)
    response = request.make_response(att.raw or b'Not set up', headers=[('Content-Type', 'text/html; charset=utf-8'), ('Cache-Control', 'no-store')])
