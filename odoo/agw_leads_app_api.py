# AGW Leads app API — website action /website/action/agw-leads-api (built 19 Dec 2026 for Lakshay).
# Small app for the people who BRING leads but are not salespeople: Sneha (online leads) and Kamalpreet
# (architect / general references). They add a lead (client, mobile, city, product Glass / TOSTEM / Kitchen,
# remarks; Kamalpreet also picks AR REF or General REF and the architect), and then follow every lead they
# brought: stage, who has it, every update the team makes, and a small dashboard
# (working / untouched / no work for 7+ days / won / lost).
# Leads go into Odoo exactly like Sneha's sheet did: Glass -> Aman (29), TOSTEM -> Kamal (15), Kitchen -> Kamal (15),
# with a Call task (+ WhatsApp to the owner). Lakshay (8) gets an Odoo notification for every new lead.
# Phones: x_agw_fr_device rows WITHOUT a user, x_name "LA:<person>|<label>"; Lakshay approves each phone (To-Do).
P = request.params
op = (P.get('op') or '').strip()
ICP = env['ir.config_parameter'].sudo()
SU = env['crm.lead'].sudo().env
DEV = SU['x_agw_fr_device']
LEAD = SU['crm.lead'].with_context(active_test=False)
MSG = SU['mail.message']
LINE = SU['x_crm_lead_line_fcca4']
PART = SU['res.partner']
CITY = SU['x_agw_city']
now = datetime.datetime.now()
IST = datetime.timedelta(hours=5, minutes=30)
today = (now + IST).date()
out = {'ok': False}

PEOPLE = {
    'sneha': {'name': 'Sneha', 'sources': ['Online by Sneha'], 'labels': {'Online by Sneha': 'Online lead'}, 'stage': 18},
    'kamalpreet': {'name': 'Kamalpreet', 'sources': ['AR REF from Kamalpreet', 'General REF from Kamalpreet'],
                   'labels': {'AR REF from Kamalpreet': 'Architect reference', 'General REF from Kamalpreet': 'General reference'}, 'stage': 6},
}
PRODUCTS = [['glass', 'Glass'], ['tostem', 'TOSTEM windows'], ['kitchen', 'Kitchen & Wardrobe']]
MAP = {'glass': (1, 5, 29), 'tostem': (3, 1, 15), 'kitchen': (2, 6, 15)}   # tag, team, owner
APPROVERS = [int(x) for x in (ICP.get_param('agw.leadsapp.approver_user_ids') or '8').split(',') if x.strip().isdigit()]
NOTIFY = [int(x) for x in (ICP.get_param('agw.leadsapp.notify_user_ids') or '8').split(',') if x.strip().isdigit()]
STALE_DAYS = 7
BOT_PARTNERS = [SU.ref('base.partner_root').id]


def digits(s):
    return ''.join([c for c in (s or '') if c.isdigit()])


def ist(d, fmt='%d-%m-%Y %I:%M %p'):
    return (d + IST).strftime(fmt) if d else ''


def plain(h):
    # strip HTML tags + collapse spaces (no regex in server actions)
    s = (h or '').replace('<br>', '\n').replace('<br/>', '\n').replace('</p>', '\n').replace('</li>', '\n')
    o, inside = [], False
    for ch in s:
        if ch == '<':
            inside = True
        elif ch == '>':
            inside = False
        elif not inside:
            o.append(ch)
    t = ''.join(o).replace('&nbsp;', ' ').replace('&amp;', '&').replace('&lt;', '<').replace('&gt;', '>').replace('&#39;', "'").replace('&quot;', '"')
    lines = [' '.join(x.split()) for x in t.split('\n')]
    return '\n'.join([x for x in lines if x]).strip()


def person_of(dv):
    nm = dv.x_name or ''
    if not nm.startswith('LA:'):
        return ''
    return nm[3:].split('|')[0]


def device():
    tok = (P.get('d') or '').strip()
    return DEV.search([('x_token', '=', tok)], limit=1) if len(tok) >= 30 else DEV


def need_device():
    dv = device()
    if not dv or dv.x_status != 'approved' or dv.x_user_id or person_of(dv) not in PEOPLE:
        raise UserError('NOT_APPROVED')
    try:
        dv.write({'x_last_seen': now})
    except Exception:
        pass
    return dv, PEOPLE[person_of(dv)]


def lead_city(l):
    if l.x_agw_city_id:
        return l.x_agw_city_id.x_name or ''
    return l.x_studio_city or (l.city or '')


def product_of(l):
    tags = l.tag_ids.ids
    if 1 in tags:
        return 'Glass'
    if 3 in tags:
        return 'TOSTEM'
    if 2 in tags:
        return 'Kitchen'
    return ', '.join(l.tag_ids.mapped('name'))


def work_dates(leads):
    # last time anybody worked on each lead (after it was created): staff notes / logged activities / stage moves / remarks
    res = {}
    if not leads:
        return res
    created = dict((l.id, l.create_date) for l in leads)
    for m in MSG.search_read([('model', '=', 'crm.lead'), ('res_id', 'in', leads.ids), ('message_type', 'in', ['comment', 'notification']),
                              ('author_id', 'not in', BOT_PARTNERS)], ['res_id', 'date']):
        c = created.get(m['res_id'])
        if c and m['date'] and m['date'] > c + datetime.timedelta(minutes=10):
            if not res.get(m['res_id']) or m['date'] > res[m['res_id']]:
                res[m['res_id']] = m['date']
    for l in leads:
        t = l.x_studio_compute_latest_remarks_timings
        if t and t > l.create_date + datetime.timedelta(minutes=10) and (not res.get(l.id) or t > res[l.id]):
            res[l.id] = t
    return res


def status_of(l, last):
    if l.stage_id.id == 4:
        return 'won'
    if not l.active or l.stage_id.id == 13:
        return 'lost'
    if not last:
        return 'untouched'
    if last < now - datetime.timedelta(days=STALE_DAYS):
        return 'stale'
    return 'working'


def ser(l, last):
    return {'id': l.id, 'name': l.contact_name or (l.partner_id.name if l.partner_id else '') or l.name or 'Lead',
            'mobile': l.phone or '', 'city': lead_city(l), 'product': product_of(l),
            'stage': 'Lost' if not l.active else (l.stage_id.name or ''), 'who': l.user_id.name or 'Not assigned',
            'status': status_of(l, last), 'last': ist(last, '%d-%m-%Y') if last else '',
            'days': (now - last).days if last else (now - l.create_date).days,
            'added': ist(l.create_date, '%d-%m-%Y'), 'remark': l.x_studio_compute_latest_remarks or '',
            'next': l.activity_date_deadline.strftime('%d-%m-%Y') if l.activity_date_deadline else '',
            'source': l.x_studio_source or '', 'arch': l.x_studio_architect.name if l.x_studio_architect else ''}


def wa_send(act, cname, mobile, cat_label, extra, who):
    # WhatsApp to the lead owner - same template as Sneha's sheet (agw_todo_general; Done / Tomorrow / Next week).
    try:
        tpl = SU['whatsapp.template'].search([('template_name', '=', 'agw_todo_general'), ('status', '=', 'approved')], limit=1)
        if not tpl or not act:
            return
        pt = act.user_id.partner_id
        num = pt.x_wa_mobile or pt.phone or ''
        if len(digits(num)) < 10:
            act.write({'x_wa_state': 'no WhatsApp number'})
            return
        note = (extra + ' | Lead from %s (Leads app). Please call the client and update the lead in Odoo.' % who).strip(' |')
        if len(note) > 300:
            note = note[:297] + '...'
        data = {'wa_template_id': tpl.id, 'res_model': 'res.partner', 'res_ids': str([pt.id]), 'phone': num,
                'free_text_1': ('%s (%s)' % (act.summary, cat_label))[:120], 'free_text_2': ('%s - %s (Lead ID L-%s)' % (cname, mobile, act.res_id))[:100],
                'free_text_3': act.date_deadline.strftime('%d-%m-%Y') if act.date_deadline else '-', 'free_text_4': note}
        before = SU['whatsapp.message'].search([], order='id desc', limit=1).id or 0
        comp = SU['whatsapp.composer'].with_context(active_model='res.partner', active_id=pt.id, active_ids=[pt.id]).create(data)
        comp.action_send_whatsapp_template()
        msg = SU['whatsapp.message'].search([('id', '>', before), ('wa_template_id', '=', tpl.id)], order='id desc', limit=1)
        if msg:
            act.write({'x_wa_msg_id': msg.id, 'x_wa_msg_ids': ',%s,' % msg.id, 'x_wa_sent_on': today, 'x_wa_state': 'sent'})
        else:
            act.write({'x_wa_state': 'send failed'})
    except Exception as e:
        log('Leads app WhatsApp failed: %s' % e, level='warning')


def notify_owner(lead, who, text):
    pids = [SU['res.users'].browse(u).partner_id.id for u in NOTIFY]
    pids = [p for p in pids if p]
    if pids:
        try:
            lead.message_notify(partner_ids=pids, subject='New lead from %s: %s' % (who, lead.contact_name or lead.name),
                                body='<p>%s</p>' % text.replace('&', '&amp;').replace('<', '&lt;').replace('>', '&gt;'),
                                model_description='Lead')
        except Exception as e:
            log('Leads app notify failed: %s' % e, level='warning')


try:
    if op == 'hello':
        out = {'ok': True, 'app': 'AGW Leads', 'people': [[k, v['name']] for k, v in PEOPLE.items()]}

    elif op == 'login':
        # 19 Dec 2026 (Lakshay): simple User ID + password (no Odoo user). Passwords in ICP agw.leadsapp.pw.<user id>.
        tok = (P.get('d') or '').strip()
        if len(tok) < 30:
            raise UserError('Restart the app and try again.')
        who = (P.get('user') or '').strip().lower()
        pw = (P.get('pw') or '').strip()
        real = ICP.get_param('agw.leadsapp.pw.%s' % who) if who in PEOPLE else ''
        if not real or pw != real:
            raise UserError('Wrong User ID or password.')
        ua = (request.httprequest.headers.get('User-Agent') or '')[:200]
        label = 'Android phone' if 'Android' in ua else ('iPhone' if 'iPhone' in ua else ('Windows PC' if 'Windows' in ua else 'Phone'))
        # 19 Dec 2026 (Lakshay): password + phone approval. Approval is done in the owner dashboard (Approvals tab) - no WhatsApp.
        dv = DEV.search([('x_token', '=', tok)], limit=1)
        if dv and dv.x_status == 'revoked':
            raise UserError('This phone is blocked. Ask the office.')
        if not dv:
            dv = DEV.create({'x_name': 'LA:%s|%s' % (who, label), 'x_status': 'requested', 'x_token': tok, 'x_ua': ua, 'x_requested_at': now})
            mid = SU['ir.model'].search([('model', '=', 'x_agw_fr_device')], limit=1).id
            for uid in APPROVERS:
                SU['mail.activity'].create({'res_model_id': mid, 'res_id': dv.id, 'user_id': uid,
                                            'activity_type_id': SU.ref('mail.mail_activity_data_todo').id,
                                            'summary': 'Approve Leads app phone: %s' % PEOPLE[who]['name'],
                                            'note': 'AGW Leads app: %s logged in on %s. Approve it in the owner dashboard (Approvals tab).' % (PEOPLE[who]['name'], label),
                                            'date_deadline': today, 'x_wa_state': 'not sent (rule)'})
        out = {'ok': True, 'status': dv.x_status, 'me': PEOPLE[who]['name']}

    elif op == 'register':
        tok = (P.get('d') or '').strip()
        if len(tok) < 30:
            raise UserError('Restart the app and try again.')
        who = (P.get('who') or '').strip()
        if who not in PEOPLE:
            raise UserError('Choose your name.')
        mob = digits(P.get('mobile'))[-10:]
        if len(mob) != 10:
            raise UserError('Enter your 10-digit mobile number. अपना 10 अंकों का मोबाइल नंबर लिखें।')
        dv = DEV.search([('x_token', '=', tok)], limit=1)
        if dv:
            out = {'ok': True, 'status': dv.x_status, 'me': PEOPLE.get(person_of(dv), {}).get('name', '')}
        else:
            ua = (request.httprequest.headers.get('User-Agent') or '')[:200]
            label = ('Android phone' if 'Android' in ua else ('iPhone' if 'iPhone' in ua else 'Phone')) + ' ' + mob
            dv = DEV.create({'x_name': 'LA:%s|%s' % (who, label), 'x_status': 'requested', 'x_token': tok, 'x_ua': ua, 'x_requested_at': now})
            mid = SU['ir.model'].search([('model', '=', 'x_agw_fr_device')], limit=1).id
            for uid in APPROVERS:
                SU['mail.activity'].create({'res_model_id': mid, 'res_id': dv.id, 'user_id': uid,
                                            'activity_type_id': SU.ref('mail.mail_activity_data_todo').id,
                                            'summary': 'Approve Leads app phone: %s' % PEOPLE[who]['name'],
                                            'note': 'AGW Leads app: %s (mobile %s) wants to use the Leads app on %s. Open this device and set Status = Approved.' % (PEOPLE[who]['name'], mob, label),
                                            'date_deadline': today})
            out = {'ok': True, 'status': 'requested', 'me': PEOPLE[who]['name']}

    elif op == 'status':
        dv = device()
        if not dv:
            out = {'ok': True, 'status': 'none', 'need_register': True}
        else:
            out = {'ok': True, 'status': dv.x_status, 'me': PEOPLE.get(person_of(dv), {}).get('name', '')}

    elif op == 'masters':
        dv, me = need_device()
        cities = CITY.search_read([], ['id', 'x_name'], order='x_name asc')
        archs = []
        if len(me['sources']) > 1:
            seen = {}
            for r in SU['crm.lead'].with_context(active_test=False).search_read([('x_studio_architect', '!=', False)], ['x_studio_architect']):
                seen[r['x_studio_architect'][0]] = r['x_studio_architect'][1]
            archs = sorted([{'id': k, 'name': v} for k, v in seen.items()], key=lambda x: (x['name'] or '').lower())
        out = {'ok': True, 'me': me['name'], 'products': PRODUCTS, 'sources': [[s, me['labels'].get(s, s)] for s in me['sources']],
               'cities': [{'id': c['id'], 'name': c['x_name']} for c in cities], 'architects': archs, 'stale_days': STALE_DAYS}

    elif op == 'leads':
        dv, me = need_device()
        ls = LEAD.search([('x_studio_source', 'in', me['sources']), ('type', '=', 'opportunity'), ('agw_source_id', '=', False)], order='create_date desc', limit=500)
        wd = work_dates(ls)
        rows = [ser(l, wd.get(l.id)) for l in ls]
        cnt = {'all': len(rows), 'working': 0, 'untouched': 0, 'stale': 0, 'won': 0, 'lost': 0}
        for r in rows:
            cnt[r['status']] = cnt.get(r['status'], 0) + 1
        out = {'ok': True, 'me': me['name'], 'leads': rows, 'count': cnt, 'stale_days': STALE_DAYS}

    elif op == 'lead':
        dv, me = need_device()
        l = LEAD.search([('id', '=', int(P.get('lead') or 0)), ('x_studio_source', 'in', me['sources'])], limit=1)
        if not l:
            raise UserError('Lead not found.')
        wd = work_dates(l)
        r = ser(l, wd.get(l.id))
        tl = []
        for m in MSG.search([('model', '=', 'crm.lead'), ('res_id', '=', l.id), ('message_type', 'in', ['comment', 'notification'])], order='date desc', limit=60):
            txt = plain(m.body)
            for tv in m.sudo().tracking_value_ids:
                fname = tv.field_id.field_description or ''
                if tv.field_id.name in ('stage_id', 'user_id', 'active'):
                    ov = tv.old_value_char or ''
                    nv = tv.new_value_char or ''
                    if tv.field_id.name == 'active':
                        fname, ov, nv = 'Status', 'Open' if ov in ('True', '1') else 'Lost', 'Open' if nv in ('True', '1') else 'Lost'
                    txt = (txt + '\n' if txt else '') + '%s: %s → %s' % (fname, ov, nv)
            if m.subtype_id and m.subtype_id.name == 'Activities' and not txt:
                continue
            if not txt or txt.startswith('A new lead has been') or txt.startswith('Auto setup on create'):
                continue
            by = m.author_id.name or ''
            if m.author_id.id in BOT_PARTNERS or by == 'Public user':
                by = 'System'
            tl.append({'at': ist(m.date), 'by': by, 'text': txt[:900]})
        for x in LINE.search([('x_crm_lead_id', '=', l.id)], order='x_studio_remark_timing desc, id desc', limit=30):
            tl.append({'at': ist(x.x_studio_remark_timing) if x.x_studio_remark_timing else '', 'by': 'Remark', 'text': x.x_name or ''})
        tl.sort(key=lambda t: datetime.datetime.strptime(t['at'], '%d-%m-%Y %I:%M %p') if t['at'] else datetime.datetime(2000, 1, 1), reverse=True)
        acts = [{'what': (a.summary or a.activity_type_id.name or ''), 'due': a.date_deadline.strftime('%d-%m-%Y') if a.date_deadline else '', 'who': a.user_id.name or ''}
                for a in l.activity_ids]
        r['timeline'] = tl
        r['planned'] = acts
        out = {'ok': True, 'lead': r}

    elif op == 'new_lead':
        dv, me = need_device()
        who = me['name']
        mob = digits(P.get('mobile'))
        if len(mob) == 12 and mob[:2] == '91':
            mob = mob[2:]
        mob = mob[-10:]
        name = (P.get('name') or '').strip()[:120]
        if len(mob) != 10:
            raise UserError('Enter the client 10-digit mobile number.')
        if not name:
            raise UserError('Type the client name.')
        cat = (P.get('product') or '').strip().lower()
        if cat not in MAP:
            raise UserError('Choose Glass, TOSTEM or Kitchen.')
        tag, team, owner = MAP[cat]
        src = (P.get('source') or '').strip()
        if src not in me['sources']:
            src = me['sources'][0]
        arch = PART
        if src == 'AR REF from Kamalpreet':
            aid = int(P.get('arch_id') or 0) if str(P.get('arch_id') or '').isdigit() else 0
            aname = (P.get('arch') or '').strip()[:120]
            if aid:
                arch = PART.browse(aid).exists()
            if not arch and aname:
                arch = PART.search([('name', '=ilike', aname)], limit=1) or PART.create({'name': aname, 'comment': 'Architect (added from the AGW Leads app by %s)' % who})
            if not arch:
                raise UserError('Type the architect name for an architect reference.')
        city_txt = (P.get('city') or '').strip()[:80]
        city = CITY.search([('x_name', '=ilike', city_txt)], limit=1) if city_txt else CITY
        addr = (P.get('address') or '').strip()[:200]
        rem = (P.get('remarks') or '').strip()[:600]
        req = (P.get('requirement') or '').strip()[:200]
        cat_label = dict(PRODUCTS).get(cat, cat)
        parts = ['Client: %s' % name, 'Mobile: %s' % mob, 'City: %s' % city_txt, 'Address: %s' % addr, 'Product: %s' % cat_label]
        if req:
            parts.append('Requirement: %s' % req)
        if arch:
            parts.append('Architect: %s' % arch.name)
        parts.append('Remarks from %s: %s' % (who, rem))
        parts.append('Source: %s' % src)
        info = ' | '.join(parts)
        info_html = '<p>' + '<br/>'.join([x.replace('&', '&amp;').replace('<', '&lt;').replace('>', '&gt;') for x in parts]) + '</p>'
        dup = SU['crm.lead'].search([('phone_sanitized', 'like', mob), ('tag_ids', 'in', [tag]), ('stage_id', 'not in', [4, 13])], limit=1)
        if dup:
            dup.message_post(body='Enquiry received again from %s (Leads app). No new lead made. %s' % (who, info), subtype_xmlid='mail.mt_note')
            act = dup.activity_schedule(act_type_xmlid='mail.mail_activity_data_call', summary='Enquiry again (by %s) - call client' % who,
                                        note=info, date_deadline=today, user_id=dup.user_id.id or owner)
            wa_send(act, name, mob, cat_label, ' | '.join(parts[2:]), who)
            notify_owner(dup, who, 'Already in Odoo (lead L-%s, %s, %s). %s' % (dup.id, dup.user_id.name or '', dup.stage_id.name or '', info))
            mine = dup.x_studio_source in me['sources']
            out = {'ok': True, 'duplicate': True, 'mine': mine, 'lead_id': dup.id if mine else 0,
                   'msg': 'This client is already in Odoo with %s (%s). A note and a call task were added there.' % (dup.user_id.name or 'the team', dup.stage_id.name or '')}
        else:
            vals = {'name': 'New Lead', 'type': 'opportunity', 'contact_name': name, 'phone': mob,
                    'tag_ids': [(6, 0, [tag])], 'team_id': team, 'user_id': owner, 'stage_id': me['stage'],
                    'x_studio_source': src, 'description': info_html}
            if arch:
                vals['x_studio_architect'] = arch.id
            if city:
                vals['x_agw_city_id'] = city.id
            if addr:
                vals['x_agw_house'] = addr
            lead = SU['crm.lead'].create(vals)
            act = lead.activity_schedule(act_type_xmlid='mail.mail_activity_data_call', summary='Call new lead (by %s)' % who,
                                         note=info, date_deadline=today, user_id=owner)
            wa_send(act, name, mob, cat_label, ' | '.join(parts[2:]), who)
            lead.message_post(body='Lead added by %s in the AGW Leads app. %s' % (who, info), subtype_xmlid='mail.mt_note')
            notify_owner(lead, who, '%s → %s (%s). %s' % (who, lead.user_id.name or '', cat_label, info))
            out = {'ok': True, 'lead_id': lead.id}

    else:
        out = {'ok': False, 'error': 'Unknown request'}
except Exception as ex:
    env.cr.rollback()
    msg = '%s' % ex
    if 'NOT_APPROVED' in msg:
        out = {'ok': False, 'error': 'This phone is not approved yet.', 'code': 'not_approved'}
    else:
        out = {'ok': False, 'error': msg}
response = request.make_json_response(out, headers=[('Access-Control-Allow-Origin', '*'), ('Cache-Control', 'no-store')])
