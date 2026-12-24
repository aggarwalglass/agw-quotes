mode = env.context.get('agw_mode') or 'rec'
if mode == 'pay' and not env.user.has_group('agw_party_ledger.group_payable'):
    mode = 'rec'
P = env['res.partner']
ids = env.context.get('active_ids') if env.context.get('active_model') == 'res.partner' else []
if ids:
    docs = P.browse(ids)
else:
    dom = [('parent_id','=',False),('x_party_group','=','debtor'),'|',('x_age_total','>=',1),('x_age_total','<=',-1)] if mode == 'rec' else [('parent_id','=',False),('x_party_group','=','creditor'),'|',('x_pay_total','>=',1),('x_pay_total','<=',-1)]
    ad = env.context.get('active_domain')
    if ad:
        dom = dom + list(ad)
    docs = P.search(dom)
pdf = env['ir.actions.report']._render_qweb_pdf(1858 if mode == 'rec' else 1870, docs.ids)[0]
today = datetime.date.today()
att = env['ir.attachment'].sudo().create({'name': ('Ageing Summary - %s.pdf' if mode == 'rec' else 'Payable Ageing Summary - %s.pdf') % today.strftime('%d-%m-%Y'), 'raw': pdf, 'mimetype': 'application/pdf'})
base = env['ir.config_parameter'].sudo().get_param('web.base.url').rstrip('/')
url_pdf = '%s/web/content/%s?access_token=%s' % (base, att.id, att.generate_access_token()[0])
text = ('Ageing summary' if mode == 'rec' else 'Payable ageing summary') + ' (%s parties) as on %s: %s' % (len(docs), today.strftime('%d/%m/%Y'), url_pdf)
quoted = text.replace('%', '%25').replace('&', '%26').replace('#', '%23').replace('+', '%2B').replace('?', '%3F').replace('=', '%3D').replace(' ', '%20')
action = {'type': 'ir.actions.act_url', 'url': 'https://wa.me/?text=%s' % quoted, 'target': 'self'}
# 24 Dec 2026 (Lakshay): share the PDF file itself instead of a link
if env.context.get('agw_pdf'):
    action = {'type': 'ir.actions.client', 'tag': 'agw_pdf_share', 'params': {
        'kind': 'summary', 'rid': 0, 'title': 'Ageing summary' if mode == 'rec' else 'Payable ageing summary', 'party': '%s parties' % len(docs), 'info': False,
        'wa_link': 'https://wa.me/?text=%s' % quoted,
        'files': [{'label': 'Share PDF', 'url': url_pdf.replace(base, ''), 'name': att.name}]}}