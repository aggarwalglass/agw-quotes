# Automation on posting customer invoices (4 Dec 2026, Lakshay): from ICP agw.fs.block_from, a bill for a client in
# Sunil's or Sandeep's area (whatever salesman name is on the bill) is refused while that area's collection target
# is not met, unless the owner approved the bill (x_fs_bill_ok). Same-day bills of an allowed vehicle pass.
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
try:
    bf = datetime.datetime.strptime((ICP.get_param('agw.fs.block_from') or '2026-12-10')[:10], '%Y-%m-%d').date()
except Exception:
    bf = datetime.date(2026, 12, 10)
today = datetime.date.today()
P = env['res.partner'].sudo().with_context(active_test=False)
if aid and today >= bf:
    for m in records:
        if m.move_type != 'out_invoice' or m.x_fs_bill_ok:
            continue
        cp = m.commercial_partner_id
        for u in uids:
            if not P.search_count([('id', '=', cp.id), ('agw_salesperson_ids', 'in', [u])]):
                continue
            res = env['ir.actions.server'].sudo().browse(aid).with_context(agw_uid=u, agw_part='check', agw_date=str(m.invoice_date or today), agw_exclude=[m.id]).run()
            a = (res or {}).get('agw') or {}
            c = a.get('check') or {}
            if not c.get('ok'):
                who = (a.get('name') or '').split(' ')[0].title()
                raise UserError('Bill stopped: %s is in %s\'s area and Rs %s more must be collected there first (balance must come down by Rs %s since the last vehicle on %s).\n\nAsk the owner to approve: open this draft bill and click "Ask owner to approve".' % (
                    cp.name, who, fmtr(c.get('need') or 0), fmtr(c.get('per_trip') or 0), (c.get('last') or {}).get('date', '')))
