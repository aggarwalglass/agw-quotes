# AGW: the same cheque cannot go to a client twice in the bank unless its return (bounce) is entered (Lakshay 24 Dec 2026).
# Runs when a bank entry is made for / matched to a client. Admins and the system user are not stopped.
if env.uid != 1 and not env.user.has_group('base.group_system'):
    for s in records:
        ref = (s.payment_ref or '').upper()
        if s.amount <= 0 or not s.partner_id or not ('CHQ' in ref or 'CHEQUE' in ref) or s.journal_id.type != 'bank':
            continue
        m = env['ir.actions.server'].sudo().browse(CORE_ID).with_context(agw_partner=s.partner_id.id, agw_chq=s.payment_ref, agw_kind='bank').run().get('agw_msg')
        if m:
            raise UserError(m)
