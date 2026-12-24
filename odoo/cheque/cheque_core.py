# AGW cheque check - core (24 Dec 2026, Lakshay). A cheque can be entered again only after its bank return (bounce) is entered.
# context: agw_partner (id), agw_chq (text), agw_kind 'bank' (after the bank entry is saved) | 'receipt' (before a new receipt), agw_skip_receipt
def nums(s, split):
    out = []
    run = ''
    for ch in (s or '') + ' ':
        if ch.isdigit():
            run += ch
            continue
        if len(run) >= 3:
            # two cheque numbers typed together in a receipt: 000130000131
            parts = [run[:6], run[6:]] if split and len(run) == 12 else [run]
            for x in parts:
                x = x.lstrip('0')
                if x and len(x) <= 7:
                    out.append(x)
        run = ''
    return out


cp = env['res.partner'].sudo().browse(int(env.context.get('agw_partner') or 0)).exists().commercial_partner_id
kind = env.context.get('agw_kind') or 'receipt'
mine = list(dict.fromkeys(nums(env.context.get('agw_chq'), kind == 'receipt')))
msg = ''
if cp and mine:
    since = datetime.date.today() - datetime.timedelta(days=180)
    ST = env['account.bank.statement.line'].sudo()
    base = [('date', '>=', since), '|', ('payment_ref', 'ilike', 'chq'), ('payment_ref', 'ilike', 'cheque')]
    dep_all = ST.search([('partner_id', 'child_of', cp.id), ('amount', '>', 0)] + base, order='date asc, id asc')
    ret_all = ST.search([('amount', '<', 0), '|', ('partner_id', '=', False), ('partner_id', 'child_of', cp.id)] + base)
    recs = env['x_agw_fr_receipt'].sudo().search([('x_mode', '=', 'cheque'), ('x_state', '!=', 'cancelled'), ('x_partner_id', 'child_of', cp.id),
        ('create_date', '>=', since), ('id', '!=', int(env.context.get('agw_skip_receipt') or 0))], order='id asc') if kind == 'receipt' else env['x_agw_fr_receipt']
    for n in mine:
        dep = [s for s in dep_all if n in nums(s.payment_ref, False)]
        amts = [round(s.amount, 2) for s in dep]
        # a return without a client yet counts only when the amount is the same (another client's cheque can have the same number)
        ret = [s for s in ret_all if n in nums(s.payment_ref, False) and (s.partner_id or round(-s.amount, 2) in amts)]
        if kind == 'bank':
            if len(dep) - len(ret) > 1:
                first = dep[-2]
                msg = ('Cheque no. %s of %s is already in the bank: %s, Rs %.2f, dated %s. If it bounced, first enter the bank return (CHQ DEP RET) with this cheque number, '
                       'then enter the new deposit. If it did not bounce, this is a double entry.' % (n, cp.name, first.move_id.name, first.amount, first.date.strftime('%d-%m-%Y')))
        else:
            old = [r for r in recs if n in nums(r.x_cheque_no, True)]
            if (old or dep) and (len(ret) < max(len(dep), 1) or len(ret) < len(old)):
                where = ('receipt %s of %s' % (old[-1].x_name, (old[-1].x_signed_at or old[-1].create_date).strftime('%d-%m-%Y'))) if old else ('the bank (%s, %s)' % (dep[-1].move_id.name, dep[-1].date.strftime('%d-%m-%Y')))
                msg = ('Cheque no. %s of %s is already entered: %s. If it bounced, the office must first enter the bank return; then a new receipt can be made. '
                       'यह चेक पहले से दर्ज है। बाउंस हुआ है तो पहले ऑफिस रिटर्न की एंट्री करे, फिर नई रसीद बनेगी।' % (n, cp.name, where))
        if msg:
            break
action = {'type': 'ir.actions.act_window_close', 'agw_msg': msg}
