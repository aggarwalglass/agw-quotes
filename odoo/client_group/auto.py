# AGW: a confirmed order of Vijay / Jagjit / Aman puts a client without a group into that salesman's Sundry Debtors group (Lakshay 24 Dec 2026).
for so in records.sudo():
    if so.state == 'sale' and so.user_id.id in (22, 28, 29) and so.company_id.id == 1:
        env['ir.actions.server'].sudo().browse(CORE_ID).with_context(agw_partner=so.partner_id.id, agw_user=so.user_id.id, agw_tag=False, agw_by='Automatic, from order %s of %s.' % (so.name, so.user_id.name)).run()
