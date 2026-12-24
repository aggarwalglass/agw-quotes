# 24 Dec 2026 (Lakshay): PDF window instead of a link (see "Share Ledger on WhatsApp").
if env.context.get('agw_pdf'):
    md = env.context.get('agw_mode') or 'rec'
    pt = (env['res.partner'].browse(env.context.get('agw_party')) if env.context.get('agw_party') else record).commercial_partner_id
    info = env['ir.actions.server'].sudo().browse(CORE_ID).with_context(agw_kind='ledger', agw_id=pt.id, agw_do='info').run()['params']
    if md != 'rec':
        info['why'] = 'Payable ageing is not sent from the company number. Use Share PDF.'
    dt = (datetime.datetime.now() + datetime.timedelta(hours=5, minutes=30)).strftime('%d-%m-%Y')
    action = {'type': 'ir.actions.client', 'tag': 'agw_pdf_share', 'params': {
        'kind': 'ledger', 'rid': pt.id, 'ui_action': UI_ID, 'title': 'Ageing' if md == 'rec' else 'Payable ageing', 'party': pt.name, 'info': info, 'link_action': 1853,
        'send_label': 'Send PDF to client', 'send_note': 'Ledger with ageing, from the company WhatsApp number.',
        'files': [{'label': 'Share ageing PDF', 'url': '/report/pdf/agw_party_ledger.%s/%s' % ('report_partner_ageing' if md == 'rec' else 'report_partner_ageing_payable', pt.id), 'name': '%s - %s - %s.pdf' % ('Ageing' if md == 'rec' else 'Payable Ageing', (pt.name or '').replace('/', '-'), dt)}]}}
else:
    mode = env.context.get('agw_mode') or 'rec'
    partner = (env['res.partner'].browse(env.context.get('agw_party')) if env.context.get('agw_party') else record).commercial_partner_id
    pdf = env['ir.actions.report']._render_qweb_pdf('agw_party_ledger.report_partner_ageing' if mode == 'rec' else 'agw_party_ledger.report_partner_ageing_payable', [partner.id])[0]
    today = datetime.date.today()
    fname = ('Ageing - %s - %s.pdf' if mode == 'rec' else 'Payable Ageing - %s - %s.pdf') % (partner.name, today.strftime('%d-%m-%Y'))
    att = env['ir.attachment'].sudo().create({'name': fname, 'raw': pdf, 'mimetype': 'application/pdf', 'res_model': 'res.partner', 'res_id': partner.id})
    token = att.generate_access_token()[0]
    base = env['ir.config_parameter'].sudo().get_param('web.base.url').rstrip('/')
    pdf_url = '%s/web/content/%s?access_token=%s' % (base, att.id, token)
    bal = partner.x_age_total if mode == 'rec' else partner.x_pay_total
    s = '%.2f' % abs(bal)
    ip, dp = s.split('.')
    if len(ip) > 3:
        head = ip[:-3]
        parts = []
        while len(head) > 2:
            parts.insert(0, head[-2:])
            head = head[:-2]
        if head:
            parts.insert(0, head)
        ip = ','.join(parts) + ',' + ip[-3:]
    amt = '%s.%s' % (ip, dp)
    if mode == 'rec':
        text = 'Dear %s,\nYour pending bills (ageing) from Aggarwal Glass Works as on %s.\nTotal due: Rs. %s %s\nAgeing statement (PDF): %s' % (partner.name, today.strftime('%d/%m/%Y'), amt, 'payable by you' if bal >= 0 else 'advance with us', pdf_url)
    else:
        text = 'Dear %s,\nBills pending for payment by Aggarwal Glass Works as on %s.\nTotal: Rs. %s %s\nPayable ageing (PDF): %s' % (partner.name, today.strftime('%d/%m/%Y'), amt, 'payable by us' if bal >= 0 else 'advance paid to you', pdf_url)
    digits = ''.join([c for c in (partner.phone_sanitized or partner.phone or '') if c.isdigit()])
    if len(digits) > 12:
        digits = digits[:12] if digits.startswith('91') else digits[:10]
    if len(digits) == 10:
        digits = '91' + digits
    if len(digits) < 11:
        digits = ''
    quoted = text.replace('%', '%25').replace('&', '%26').replace('#', '%23').replace('+', '%2B').replace('?', '%3F').replace('=', '%3D').replace('\n', '%0A').replace(' ', '%20')
    url = ('https://wa.me/%s?text=%s' % (digits, quoted)) if digits else ('https://wa.me/?text=%s' % quoted)
    partner.sudo().message_post(body='Ageing statement shared on WhatsApp by %s.' % env.user.name)
    action = {'type': 'ir.actions.act_url', 'url': url, 'target': 'self'}
