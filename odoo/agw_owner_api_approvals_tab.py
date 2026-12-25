# Approvals tab for the owner dashboard (19 Dec 2026) - inserted in action 2338 (agw-owner) before the final `else:`.
# Page part lives in attachment agw_owner_dashboard.html (view "dev"; ?view=dev opens it). Odoo home menu "Phone Approvals" -> this view.
elif (P.get('op') or '') in ('devs', 'devact'):
    # 19 Dec 2026 (Lakshay): "Approvals" tab - every app phone waiting for approval (all apps), Approve / Block here.
    try:
        nowu = datetime.datetime.now()
        MODELS = [('x_agw_fr_device', 'x_status', 'requested'), ('x_agw_rfq_device', 'x_status', 'requested'),
                  ('x_agw_arch_device', 'x_status', 'requested'), ('x_agw_svc_device', 'x_state', 'pending')]
        LA_NAMES = {'sneha': 'Sneha', 'kamalpreet': 'Kamalpreet'}

        def info(m, r):
            ua = r.x_ua or ''
            dev = 'iPhone' if 'iPhone' in ua else ('Android phone' if 'Android' in ua else ('Windows PC' if 'Windows' in ua else 'Phone'))
            if m == 'x_agw_svc_device':
                return 'Service app', (r.x_partner_id.name or r.x_name or '-'), dev, r.create_date, bool(r.x_partner_id)
            nm = r.x_name or ''
            if m == 'x_agw_fr_device' and nm.startswith('LA:'):
                key = nm[3:].split('|')[0]
                return 'Leads app', LA_NAMES.get(key, key), (nm.split('|')[1] if '|' in nm else dev), r.x_requested_at or r.create_date, True
            if m == 'x_agw_fr_device' and nm.startswith('VD:'):
                key = nm[3:].split('|')[0]
                pn = env['res.partner'].sudo().browse(int(key)).exists() if key.isdigit() else False
                return 'Voice Tasks app', '%s (%s)' % (pn.name, pn.x_wa_mobile or pn.phone or '-') if pn else '-', (nm.split('|')[1] if '|' in nm else dev), r.x_requested_at or r.create_date, True
            app = {'x_agw_fr_device': 'Staff app (Receipts / Sales)', 'x_agw_rfq_device': 'TOSTEM RFQ app', 'x_agw_arch_device': 'Architect app'}[m]
            who = r.x_user_id.name or '-'
            if m == 'x_agw_rfq_device' and r.x_firm:
                who = '%s (%s)' % (who, r.x_firm)
            return app, who, nm or dev, r.x_requested_at or r.create_date, True

        if P.get('op') == 'devs':
            rows = []
            for m, f, pend in MODELS:
                for r in env[m].sudo().search([(f, '=', pend)], order='id desc', limit=100):
                    app, who, dev, when, ok = info(m, r)
                    rows.append({'model': m, 'id': r.id, 'app': app, 'who': who, 'dev': dev, 'ok': ok,
                                 'when': (when + datetime.timedelta(hours=5, minutes=30)).strftime('%d-%m-%Y %I:%M %p') if when else ''})
            response = request.make_json_response({'ok': True, 'devs': rows}, headers=[('Cache-Control', 'no-store')])
        else:
            m = P.get('model') or ''
            if m not in [x[0] for x in MODELS]:
                raise UserError('Unknown app')
            r = env[m].sudo().browse(int(P.get('id') or 0)).exists()
            if not r:
                raise UserError('Phone not found')
            what = P.get('do') or ''
            me = env.user
            if what == 'approve':
                if m == 'x_agw_svc_device':
                    if not r.x_partner_id:
                        raise UserError('This Service app phone is not linked to a Service Team contact yet - open it in Odoo and pick the contact first.')
                    r.write({'x_state': 'approved', 'x_approved_by': me.id})
                else:
                    vals = {'x_status': 'approved', 'x_approved_at': nowu}
                    if m != 'x_agw_arch_device':
                        vals['x_approved_by'] = me.name
                    r.write(vals)
            elif what == 'block':
                if m == 'x_agw_svc_device':
                    r.write({'x_state': 'blocked'})
                else:
                    r.write({'x_status': 'revoked'})
            else:
                raise UserError('Unknown action')
            for a in env['mail.activity'].sudo().search([('res_model', '=', m), ('res_id', '=', r.id)]):
                a.action_feedback(feedback='%s by %s (owner dashboard)' % ('Approved' if what == 'approve' else 'Blocked', me.name))
            response = request.make_json_response({'ok': True}, headers=[('Cache-Control', 'no-store')])
    except Exception as ex:
        env.cr.rollback()
        response = request.make_json_response({'ok': False, 'error': '%s' % ex})
