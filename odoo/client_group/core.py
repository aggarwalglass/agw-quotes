# AGW client group (Sundry Debtors) - core. 24 Dec 2026, Lakshay. Group = partner tag "1004xx ..." + receivable account with the same code.
# context: agw_partner; agw_tag = group to set (from the "Change client group" window), or agw_user = salesman (automatic on a confirmed order); agw_by
if not env.su:
    raise UserError('Not allowed.')
MAP = {22: 179, 28: 176, 29: 199}  # Vijay, Jagjit, Aman
INTERNAL = ['PAYTM BILL', 'SMALL RC', 'BIG RC', 'TOUGHENED ORDER', 'TRIPLICATE', 'STAFF', 'SALARY', 'IMPREST', 'SLP APPLIANCES', 'AGGARWAL TOUGHENED', 'AGGARWAL GLASS WORKS']
p = env['res.partner'].with_company(1).browse(int(env.context.get('agw_partner') or 0)).exists().commercial_partner_id
res = ''
if p:
    CAT = env['res.partner.category']
    groups = CAT.search([('name', '=like', '1004%')])
    have = p.category_id.filtered(lambda c: c.id in groups.ids)
    new = CAT
    if env.context.get('agw_tag'):
        new = CAT.browse(int(env.context.get('agw_tag')))
        if new.id not in groups.ids:
            raise UserError('Pick one of the Sundry Debtors groups.')
    elif int(env.context.get('agw_user') or 0) in MAP and not [k for k in INTERNAL if k in (p.name or '').upper()]:
        # a client already in a group stays there; only the missing half (tag or account) is filled
        code = p.property_account_receivable_id.code or ''
        if not have and code.startswith('1004') and code != '100400':
            new = groups.filtered(lambda c: c.name[:6] == code)[:1]
        elif not have:
            new = CAT.browse(MAP[int(env.context.get('agw_user'))])
        elif len(have) == 1:
            new = have
        if p.property_account_receivable_id.code != '100400' and have:
            new = CAT
    if new:
        acc = env['account.account'].with_company(1).search([('code', '=', new.name[:6]), ('account_type', '=', 'asset_receivable')], limit=1)
        if not acc:
            raise UserError('No receivable account with code %s.' % new.name[:6])
        old = ', '.join(have.mapped('name')) or 'no group'
        oldacc = p.property_account_receivable_id.code
        if have != new or oldacc != acc.code:
            p.write({'category_id': [(3, c.id) for c in have if c.id != new.id] + [(4, new.id)], 'property_account_receivable_id': acc.id})
            p.message_post(body='Client group: %s (account %s), was %s (account %s). %s' % (new.name, acc.code, old, oldacc, env.context.get('agw_by') or ''), subtype_xmlid='mail.mt_note')
            res = '%s -> %s' % (p.name, new.name)
action = {'type': 'ir.actions.act_window_close', 'agw_res': res}
