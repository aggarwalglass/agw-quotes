# Leads tab for the owner dashboard (19 Dec 2026) - this block is inserted in action 2338 (agw-owner)
# just before the final `else:` that serves the page. The page's Leads view (HTML/JS) lives in the
# attachment agw_owner_dashboard.html (a backup of the earlier page is attached to the same action).
elif (P.get('op') or '') in ('leads', 'leadlist'):
    # 19 Dec 2026 (Lakshay): "Leads" tab - boxes for HubSpot / Sneha / Kamalpreet leads, tap through to people and leads.
    try:
        BOXES = [('hubspot', 'HubSpot Leads (LIXIL)', 'Hubspot'), ('sneha', 'Online Leads from Sneha', 'Online by Sneha'),
                 ('kp_ar', 'Kamalpreet · Architect ref', 'AR REF from Kamalpreet'), ('kp_gen', 'Kamalpreet · General ref', 'General REF from Kamalpreet')]
        L = env['crm.lead'].sudo().with_context(active_test=False)
        nowu = datetime.datetime.now()
        today = (nowu + datetime.timedelta(hours=5, minutes=30)).date()
        day0 = datetime.datetime.combine(today, datetime.time()) - datetime.timedelta(hours=5, minutes=30)
        wk0 = day0 - datetime.timedelta(days=6)
        mon0 = datetime.datetime.combine(today.replace(day=1), datetime.time()) - datetime.timedelta(hours=5, minutes=30)
        FILTERS = ['open', 'today', 'week', 'overdue', 'nofu', 'won', 'lost']

        def dom(src, f, uid=0):
            base = [('x_studio_source', '=', src), ('type', '=', 'opportunity'), ('agw_source_id', '=', False)]
            if uid:
                base = base + [('user_id', '=', uid)]
            op_ = base + [('active', '=', True), ('stage_id', 'not in', [4, 13])]
            if f == 'today':
                return base + [('create_date', '>=', day0.strftime('%Y-%m-%d %H:%M:%S'))]
            if f == 'week':
                return base + [('create_date', '>=', wk0.strftime('%Y-%m-%d %H:%M:%S'))]
            if f == 'overdue':
                return op_ + [('activity_date_deadline', '<', str(today))]
            if f == 'nofu':
                return op_ + [('activity_ids', '=', False)]
            if f == 'won':
                return base + [('stage_id', '=', 4)]
            if f == 'lost':
                return base + ['|', ('active', '=', False), ('stage_id', '=', 13)]
            return op_

        if P.get('op') == 'leads':
            boxes = []
            for key, title, src in BOXES:
                b = {'key': key, 'title': title}
                for f in FILTERS:
                    b[f] = L.search_count(dom(src, f))
                ppl = {}
                for r in L.search_read(dom(src, 'open'), ['user_id', 'activity_date_deadline', 'activity_ids', 'x_studio_compute_latest_remarks_timings']):
                    k = r['user_id'][0] if r['user_id'] else 0
                    p = ppl.setdefault(k, {'uid': k, 'name': r['user_id'][1] if r['user_id'] else 'Not assigned', 'open': 0, 'overdue': 0, 'nofu': 0, 'touched': 0, 'won': 0})
                    p['open'] += 1
                    t = r['x_studio_compute_latest_remarks_timings']
                    if t and str(t) >= wk0.strftime('%Y-%m-%d %H:%M:%S'):
                        p['touched'] += 1
                for r in L.search_read(dom(src, 'won') + [('date_closed', '>=', mon0.strftime('%Y-%m-%d %H:%M:%S'))], ['user_id']):
                    k = r['user_id'][0] if r['user_id'] else 0
                    p = ppl.setdefault(k, {'uid': k, 'name': r['user_id'][1] if r['user_id'] else 'Not assigned', 'open': 0, 'overdue': 0, 'nofu': 0, 'touched': 0, 'won': 0})
                    p['won'] += 1
                for p in ppl.values():
                    p['overdue'] = L.search_count(dom(src, 'overdue', p['uid'])) if p['uid'] else 0
                    p['nofu'] = L.search_count(dom(src, 'nofu', p['uid'])) if p['uid'] else 0
                b['people'] = sorted(ppl.values(), key=lambda x: -x['open'])
                boxes.append(b)
            at = (nowu + datetime.timedelta(hours=5, minutes=30)).strftime('%d-%m-%Y %I:%M %p')
            response = request.make_json_response({'ok': True, 'boxes': boxes, 'at': at}, headers=[('Cache-Control', 'no-store')])
        else:
            src = dict((k, s) for k, t, s in BOXES).get(P.get('box') or '', 'Hubspot')
            f = P.get('f') if P.get('f') in FILTERS else 'open'
            uid = int(P.get('uid') or 0) if str(P.get('uid') or '').isdigit() else 0
            rows = L.search_read(dom(src, f, uid), ['id', 'name', 'partner_id', 'contact_name', 'phone', 'user_id', 'stage_id', 'active',
                                                     'x_studio_compute_latest_remarks', 'x_studio_compute_latest_remarks_timings',
                                                     'activity_date_deadline', 'create_date', 'x_studio_architect', 'x_studio_city'],
                                 order='create_date desc', limit=300)
            out = []
            for r in rows:
                out.append({'id': r['id'], 'name': (r['partner_id'] and r['partner_id'][1]) or r['contact_name'] or r['name'],
                            'phone': r['phone'] or '', 'who': r['user_id'][1] if r['user_id'] else '', 'stage': 'Lost' if not r['active'] else (r['stage_id'][1] if r['stage_id'] else ''),
                            'remark': r['x_studio_compute_latest_remarks'] or '', 'next': str(r['activity_date_deadline'] or ''),
                            'created': (r['create_date'] + datetime.timedelta(hours=5, minutes=30)).strftime('%d-%m-%Y') if r['create_date'] else '',
                            'arch': r['x_studio_architect'][1] if r['x_studio_architect'] else '', 'city': r['x_studio_city'] or ''})
            response = request.make_json_response({'ok': True, 'leads': out, 'today': str(today)}, headers=[('Cache-Control', 'no-store')])
    except Exception as ex:
        env.cr.rollback()
        response = request.make_json_response({'ok': False, 'error': '%s' % ex})
