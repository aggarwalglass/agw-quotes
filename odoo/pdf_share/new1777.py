# 24 Dec 2026 (Lakshay): the button opens a small window: send the PDF from the company number, or share the PDF file from
# the user's own WhatsApp. Screens opened before the update (no agw_pdf in the context) still get the old link message below.
if env.context.get('agw_pdf'):
    pt = record.commercial_partner_id
    info = env['ir.actions.server'].sudo().browse(CORE_ID).with_context(agw_kind='ledger', agw_id=pt.id, agw_do='info').run()['params']
    dt = (datetime.datetime.now() + datetime.timedelta(hours=5, minutes=30)).strftime('%d-%m-%Y')
    nm = (pt.name or '').replace('/', '-')
    action = {'type': 'ir.actions.client', 'tag': 'agw_pdf_share', 'params': {
        'kind': 'ledger', 'rid': pt.id, 'ui_action': UI_ID, 'title': 'Ledger', 'party': pt.name, 'info': info, 'link_action': 1777,
        'send_label': 'Send PDF to client', 'send_note': 'Ledger with ageing, from the company WhatsApp number.',
        'files': [{'label': 'Share PDF', 'url': '/report/pdf/agw_party_ledger.report_partner_statement/%s' % pt.id, 'name': 'Ledger - %s - %s.pdf' % (nm, dt)},
                  {'label': 'Share PDF with items', 'url': '/report/pdf/agw_party_ledger.report_partner_statement_detailed/%s' % pt.id, 'name': 'Ledger Detailed - %s - %s.pdf' % (nm, dt)}]}}
else:
    partner = record.commercial_partner_id
    pdf = env['ir.actions.report']._render_qweb_pdf('agw_party_ledger.report_partner_statement', [partner.id])[0]
    today = datetime.date.today()
    fname = 'Ledger - %s - %s.pdf' % (partner.name, today.strftime('%d-%m-%Y'))
    att = env['ir.attachment'].sudo().create({'name': fname, 'raw': pdf, 'mimetype': 'application/pdf', 'res_model': 'res.partner', 'res_id': partner.id})
    token = att.generate_access_token()[0]
    base = env['ir.config_parameter'].sudo().get_param('web.base.url').rstrip('/')
    pdf_url = '%s/web/content/%s?access_token=%s' % (base, att.id, token)
    pdf2 = env['ir.actions.report']._render_qweb_pdf('agw_party_ledger.report_partner_statement_detailed', [partner.id])[0]
    att2 = env['ir.attachment'].sudo().create({'name': 'Ledger Detailed - %s - %s.pdf' % (partner.name, today.strftime('%d-%m-%Y')), 'raw': pdf2, 'mimetype': 'application/pdf', 'res_model': 'res.partner', 'res_id': partner.id})
    pdf2_url = '%s/web/content/%s?access_token=%s' % (base, att2.id, att2.generate_access_token()[0])
    bal = partner.x_ledger_balance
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
    text = 'Dear %s,\nYour account statement from Aggarwal Glass Works as on %s.\nBalance: Rs. %s %s\nStatement (PDF): %s\nDetailed with items (PDF): %s' % (partner.name, today.strftime('%d/%m/%Y'), amt, 'payable by you' if bal >= 0 else 'payable by us to you', pdf_url, pdf2_url)
    digits = ''.join([c for c in (partner.phone_sanitized or partner.phone or '') if c.isdigit()])
    if len(digits) > 12:
        digits = digits[:12] if digits.startswith('91') else digits[:10]
    if len(digits) == 10:
        digits = '91' + digits
    if len(digits) < 11:
        digits = ''
    quoted = text.replace('%', '%25').replace('&', '%26').replace('#', '%23').replace('+', '%2B').replace('?', '%3F').replace('=', '%3D').replace('\n', '%0A').replace(' ', '%20')
    url = ('https://wa.me/%s?text=%s' % (digits, quoted)) if digits else ('https://wa.me/?text=%s' % quoted)
    partner.sudo().message_post(body='Ledger statement shared on WhatsApp by %s.' % env.user.name)
    action = {'type': 'ir.actions.act_url', 'url': url, 'target': 'self'}
