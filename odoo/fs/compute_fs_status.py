# compute of account.move.x_fs_status / x_fs_need (4 Dec 2026, Lakshay): on draft customer invoices of Sunil's or
# Sandeep's clients, show whether the area's vehicle target is met (billing blocked from ICP agw.fs.block_from).
ICP = env['ir.config_parameter'].sudo()
def fmtr(x):
    v = int(round(x or 0))
    s = '%d' % abs(v)
    if len(s) > 3:
        head, tail = s[:-3], s[-3:]
        parts = []
        while len(head) > 2:
            parts.insert(0, head[-2:])
            head = head[:-2]
        if head:
            parts.insert(0, head)
        s = ','.join(parts) + ',' + tail
    return ('-' if v < 0 else '') + s
aid = int(ICP.get_param('agw.fs.calc_action_id') or 0)
uids = [int(x) for x in (ICP.get_param('agw.fr.user_ids') or '31,32').split(',') if x.strip().isdigit()]
P = env['res.partner'].sudo().with_context(active_test=False)
for rec in self:
    txt = False
    need = False
    if rec.move_type == 'out_invoice' and rec.state == 'draft' and rec.partner_id and aid:
        cp = rec.partner_id.commercial_partner_id
        for u in uids:
            if not P.search_count([('id', '=', cp.id), ('agw_salesperson_ids', 'in', [u])]):
                continue
            res = env['ir.actions.server'].sudo().browse(aid).with_context(agw_uid=u, agw_part='check', agw_date=str(rec.invoice_date or datetime.date.today()), agw_exclude=[rec._origin.id or 0]).run()
            a = (res or {}).get('agw') or {}
            c = a.get('check') or {}
            who = (a.get('name') or '').split(' ')[0].title()
            if rec.x_fs_bill_ok:
                txt = '%s area: bill approved by the owner.' % who
            elif c.get('ok'):
                txt = '%s area: collection target met%s - bill can be made.' % (who, ' (same vehicle as today)' if c.get('same_day') else '')
            else:
                need = True
                amt = fmtr(c.get('need') or 0)
                txt = '%s area: Rs %s more must be collected before this bill (balance must come down by Rs %s from the last vehicle %s). %s' % (
                    who, amt, fmtr(c.get('per_trip') or 0), (c.get('last') or {}).get('date', ''),
                    'Blocked - the owner must approve.' if c.get('blocking') else 'From %s this bill will be blocked unless the owner approves.' % c.get('block_from'))
            break
    rec['x_fs_status'] = txt
    rec['x_fs_need'] = need
