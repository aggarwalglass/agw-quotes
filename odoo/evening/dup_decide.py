# AGW duplicate contacts - decision (sudo only). context: agw_act, agw_uid, agw_choice same | diff
if not env.su:
    raise UserError('Not allowed.')
P = env['res.partner'].sudo()
a = env['mail.activity'].sudo().browse(int(env.context.get('agw_act') or 0)).exists()
ch = env.context.get('agw_choice')
if a and ch in ('same', 'diff'):
    r = P.browse(a.res_id).exists()
    o = a.x_agw_dup_id
    by = env['res.users'].sudo().browse(int(env.context.get('agw_uid') or 1)).name
    al = env['mail.activity'].sudo().search([('res_model', '=', 'res.partner'), ('res_id', '=', a.res_id), ('summary', '=like', 'Possible duplicate contact%')])
    if not r or not o or r.id == o.id:
        al.unlink()
    elif ch == 'diff':
        r.write({'x_allow_duplicate': True})
        r.message_post(body='%s checked: this is a different client from "%s" (id %s). Both contacts stay.' % (by, o.name, o.id), subtype_xmlid='mail.mt_note')
        al.unlink()
    elif (r.vat or '') and (o.vat or '') and r.vat != o.vat:
        al.write({'note': '%s said same client, but the two contacts have different GST numbers (%s and %s), so they were not merged. Correct the GST number, or keep both.' % (by, r.vat, o.vat)})
        r.message_post(body='Not merged with "%s": different GST numbers.' % o.name, subtype_xmlid='mail.mt_note')
    else:
        keep, gone = (o, r) if o.id < r.id else (r, o)
        so = env['sale.order'].sudo().search([('partner_id', '=', gone.id)])
        mv = env['account.move'].sudo().search([('partner_id', '=', gone.id)])
        ld = env['crm.lead'].sudo().with_context(active_test=False).search([('partner_id', '=', gone.id)])
        txt = 'Merged by %s: contact "%s" (id %s, %s, %s) is now part of this contact. Moved: orders %s; entries %s; leads %s.' % (by, gone.name, gone.id, gone.phone or 'no number', gone.city or '-', ', '.join(so.mapped('name')) or '-', ', '.join([x for x in mv.mapped('name') if x]) or '-', ', '.join([str(i) for i in ld.ids]) or '-')
        al.unlink()
        env['base.partner.merge.automatic.wizard'].sudo()._merge([keep.id, gone.id], keep, extra_checks=False)
        keep.message_post(body=txt, subtype_xmlid='mail.mt_note')
