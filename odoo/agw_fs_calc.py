# AGW Field Staff Calc (server action, model res.partner). Built 4 Dec 2026 for Lakshay.
# Called with context: agw_uid = field staff user (Sunil 31, Sandeep 32), agw_part = 'target' | 'incentive' | 'both',
# agw_month = 'YYYY-MM' (incentive month, default this month). Returns action = {'agw': {...}}.
#
# TARGET (vehicle rule, Lakshay 4 Dec): every time a vehicle goes, the person's total balance (all clients assigned to him)
# must be lower than it was before the previous vehicle by ICP agw.fs.trip_target (Sunil 30,000, Sandeep 20,000).
# A vehicle day = a day with his bills that carry an e-way bill, or bills of Rs 1 lakh or more.
# "Balance now" = ledger balance minus his receipt-app receipts that are not in the ledger yet (counted at once; a rejected
# receipt drops out by itself).
#
# INCENTIVE (trial from Dec 2026, not shown to them; Lakshay's dashboard only):
#  - recovery: money (bank / cash journals) received from his clients in the month, by age of the bill it clears
#    (oldest bill first, Tally style): <=60 days 0.10%, 61-120 0.30%, >120 1.00%.
#  - item: per sheet on his bills fully paid within 30 days, paid in the month (rates by product, ICP agw.fs.item_rates).
#    Held when his 90+ day dues went up in the month.
#  - cap: recovery <=120 days + item <= ICP agw.fs.cap; recovery >120 days is outside the cap.
#  - quarter bonus (from the trial start, 3-month blocks): 90+ day dues cut 25% / 40% -> ICP agw.fs.bonus25 / bonus40.
ICP = env['ir.config_parameter'].sudo()
SU = env['res.partner'].sudo().env
ctx = env.context
uid_ = int(ctx.get('agw_uid') or 0)
part = ctx.get('agw_part') or 'both'
today = datetime.date.today()
LTYPES = ['asset_receivable', 'liability_payable']


def kv(key, default):
    out = {}
    for pair in (ICP.get_param(key) or default).split(','):
        if ':' in pair:
            a, b = pair.split(':', 1)
            if a.strip().lstrip('-').isdigit():
                out[int(a.strip())] = float(b.strip() or 0)
    return out


def pdate(s, default):
    try:
        return datetime.datetime.strptime((s or '')[:10], '%Y-%m-%d').date()
    except Exception:
        return default


START = pdate(ICP.get_param('agw.fs.start'), datetime.date(2026, 12, 1))
TARGET = kv('agw.fs.trip_target', '31:30000,32:20000')
TRIP_MIN = float(ICP.get_param('agw.fs.trip_min') or 100000)
u = SU['res.users'].with_context(active_test=False).browse(uid_).exists()
data = {'uid': uid_, 'name': u.name if u else ''}


def own_commercial(user):
    dom = ['|', ('agw_salesperson_ids', 'in', [user.id]), ('commercial_partner_id.agw_salesperson_ids', 'in', [user.id])]
    ids = set()
    for p in SU['res.partner'].with_context(active_test=False).search(dom):
        ids.add(p.commercial_partner_id.id)
    return SU['res.partner'].browse(list(ids))


parties = own_commercial(u) if u else SU['res.partner']
AML = SU['account.move.line']
# posted lines + the 31-3-2026 opening entry even while it is in draft (Spectre / Kalra re-import it now and then;
# ICP agw.fs.opening_move_ids, default 4623 "FY 2526 Import")
OPEN_IDS = [int(x) for x in (ICP.get_param('agw.fs.opening_move_ids') or '4623').split(',') if x.strip().isdigit()] or [0]
base = [('partner_id', 'child_of', parties.ids or [0]), ('account_id.account_type', 'in', LTYPES),
        '|', ('parent_state', '=', 'posted'), '&', ('move_id', 'in', OPEN_IDS), ('parent_state', '=', 'draft')]
data['parties'] = len(parties)
pmap0 = {}
for p0 in SU['res.partner'].with_context(active_test=False).search([('id', 'child_of', parties.ids or [0])]):
    pmap0[p0.id] = p0.commercial_partner_id.id


def dues(extra):
    # Lakshay 4 Dec: balance = what his clients owe (debtors receivable) = sum of each client's balance when positive;
    # advances (clients in minus) are not netted off.
    per = {}
    for partner, bal in AML._read_group(base + extra, ['partner_id'], ['balance:sum']):
        if partner:
            c = pmap0.get(partner.id, partner.id)
            per[c] = per.get(c, 0.0) + (bal or 0.0)
    tot = 0.0
    n = 0
    for v in per.values():
        if v > 0.5:
            tot += v
            n += 1
    return tot, n


if u and part in ('target', 'both'):
    # vehicle days: look back 60 days before the trial start so there is always a "previous vehicle"
    look = START - datetime.timedelta(days=60)
    invs = SU['account.move'].search([('invoice_user_id', '=', uid_), ('move_type', '=', 'out_invoice'), ('state', '=', 'posted'),
                                      ('invoice_date', '>=', look)], order='invoice_date asc, id asc')
    days = {}
    for m in invs:
        d = m.invoice_date
        x = days.setdefault(d, {'total': 0.0, 'n': 0, 'eway': False, 'veh': ''})
        x['total'] += m.amount_total
        x['n'] += 1
        try:
            ews = m.l10n_in_ewaybill_ids
            if ews:
                x['eway'] = True
                x['veh'] = x['veh'] or (ews[:1].vehicle_no or '')
        except Exception:
            pass
    trip_days = sorted([d for d in days if days[d]['eway'] or days[d]['total'] >= TRIP_MIN])
    trips = []
    prev_bal = None
    for d in trip_days:
        bal_before = dues([('date', '<', d)])[0]
        row = {'date': d.strftime('%d/%m/%Y'), 'iso': d.strftime('%Y-%m-%d'), 'bills': round(days[d]['total'], 2), 'n': days[d]['n'],
               'vehicle': days[d]['veh'], 'before': round(bal_before, 2)}
        if prev_bal is not None:
            row['drop'] = round(prev_bal - bal_before, 2)
            row['met'] = (prev_bal - bal_before) >= TARGET.get(uid_, 0) - 0.5
        prev_bal = bal_before
        trips.append(row)
    bal_now, owing_n = dues([])
    # receipt-app receipts not in the ledger yet
    REC = SU['x_agw_fr_receipt']
    pend = 0.0
    pend_n = 0
    for r in REC.search([('x_collector_id', '=', uid_), ('x_state', 'in', ['with_collector', 'received', 'bank'])]):
        if r.x_stline_id:
            continue
        if r.x_state == 'bank':
            d0 = (r.x_signed_at or r.create_date).date()
            hit = AML.search(base + [('partner_id', 'child_of', [r.x_partner_id.commercial_partner_id.id]), ('date', '>=', d0),
                                     ('journal_id.type', 'in', ['bank', 'cash']), ('balance', '<=', -(r.x_amount - 1)),
                                     ('balance', '>=', -(r.x_amount + 1))], limit=1)
            if hit:
                continue
        pend += r.x_amount
        pend_n += 1
    tgt = TARGET.get(uid_, 0)
    last = trips[-1] if trips else None
    required = (last['before'] - tgt) if last else None
    now_adj = bal_now - pend
    need = max(0.0, now_adj - required) if required is not None else 0.0
    data['target'] = {'per_trip': tgt, 'balance_ledger': round(bal_now, 2), 'owing_clients': owing_n, 'pending_app': round(pend, 2), 'pending_n': pend_n,
                      'balance_now': round(now_adj, 2), 'last_trip': last, 'required': round(required, 2) if required is not None else None,
                      'need': round(need, 2), 'ok': need <= 0.5,
                      'trips': [t for t in trips if t['iso'] >= START.strftime('%Y-%m-%d')] or trips[-1:]}

if u and part in ('incentive', 'both'):
    mon = ctx.get('agw_month') or today.strftime('%Y-%m')
    ms = pdate(mon + '-01', today.replace(day=1))
    nm = (ms.replace(day=28) + datetime.timedelta(days=4)).replace(day=1)
    me = min(nm - datetime.timedelta(days=1), today)
    # quarter block (3 months from the trial start)
    k = max(0, ((ms.year - START.year) * 12 + ms.month - START.month) // 3)
    qm = START.month - 1 + 3 * k
    qs = datetime.date(START.year + qm // 12, qm % 12 + 1, 1)
    RATES = kv('agw.fs.item_rates', '')
    CAP = kv('agw.fs.cap', '31:18500,32:12500')
    B25 = kv('agw.fs.bonus25', '31:10000,32:7000')
    B40 = kv('agw.fs.bonus40', '31:20000,32:14000')
    rows = AML.search_read(base + [('date', '<=', me)], ['date', 'balance', 'partner_id', 'journal_id', 'move_id'], order='date asc, id asc')
    pmap = {}
    for p in SU['res.partner'].with_context(active_test=False).search([('id', 'child_of', parties.ids or [0])]):
        pmap[p.id] = p.commercial_partner_id.id
    jtype = {}
    for j in SU['account.journal'].search([]):
        jtype[j.id] = j.type
    by = {}
    for l in rows:
        cp = pmap.get(l['partner_id'][0], l['partner_id'][0]) if l['partner_id'] else 0
        by.setdefault(cp, []).append(l)
    money = [0.0, 0.0, 0.0]
    money_total = 0.0
    cleared = {}
    o90 = {'ms': 0.0, 'me': 0.0, 'qs': 0.0}
    for cp, ls in by.items():
        q = []
        pool = 0.0
        snap = {'ms': False, 'qs': False}
        for l in ls:
            d = l['date']
            for key, sd in (('qs', qs), ('ms', ms)):
                if not snap[key] and d >= sd:
                    o90[key] += sum([x[1] for x in q if (sd - x[0]).days > 90])
                    snap[key] = True
            amt = l['balance']
            if amt > 0:
                take = min(pool, amt)
                pool -= take
                rem = amt - take
                if rem <= 0.005:
                    cleared[l['move_id'][0]] = d
                else:
                    q.append([d, rem, l['move_id'][0], amt])
            elif amt < 0:
                c = -amt
                is_money = jtype.get(l['journal_id'][0]) in ('bank', 'cash')
                in_month = ms <= d <= me
                while c > 0.005 and q:
                    x = q[0]
                    t = min(c, x[1])
                    if is_money and in_month:
                        age = (d - x[0]).days
                        money[0 if age <= 60 else (1 if age <= 120 else 2)] += t
                    x[1] -= t
                    c -= t
                    if x[1] <= 0.005:
                        cleared[x[2]] = d
                        q.pop(0)
                if c > 0.005:
                    if is_money and in_month:
                        money[0] += c
                    pool += c
                if is_money and in_month:
                    money_total += -amt
        for key, sd in (('qs', qs), ('ms', ms)):
            if not snap[key]:
                o90[key] += sum([x[1] for x in q if (sd - x[0]).days > 90])
        o90['me'] += sum([x[1] for x in q if (me - x[0]).days > 90])
    rec = [round(money[0] * 0.001), round(money[1] * 0.003), round(money[2] * 0.01)]
    # item incentive: his bills fully paid in the month within 30 days of the bill date
    paid_ids = [mid for mid, cd in cleared.items() if ms <= cd <= me]
    items = []
    item_amt = 0.0
    sheets = 0.0
    if paid_ids:
        for m in SU['account.move'].browse(paid_ids):
            if m.move_type != 'out_invoice' or m.invoice_user_id.id != uid_ or not m.invoice_date:
                continue
            days_ = (cleared[m.id] - m.invoice_date).days
            if days_ > 30:
                continue
            for il in m.invoice_line_ids:
                if il.display_type != 'product' or not il.product_id:
                    continue
                rate = RATES.get(il.product_id.id, 0.0)
                if rate and il.quantity > 0:
                    item_amt += rate * il.quantity
                    sheets += il.quantity
            items.append(m.name)
    held = o90['me'] > o90['ms'] + 1
    item_pay = 0.0 if held else item_amt
    cap = CAP.get(uid_, 0)
    capped = min(rec[0] + rec[1] + item_pay, cap) if cap else rec[0] + rec[1] + item_pay
    total = round(capped + rec[2])
    cut = (o90['qs'] - o90['me']) / o90['qs'] if o90['qs'] > 0 else 0.0
    bonus = B40.get(uid_, 0) if cut >= 0.40 else (B25.get(uid_, 0) if cut >= 0.25 else 0)
    sales = sum(SU['account.move'].search([('invoice_user_id', '=', uid_), ('move_type', 'in', ['out_invoice', 'out_refund']),
                                           ('state', '=', 'posted'), ('invoice_date', '>=', ms), ('invoice_date', '<=', me)]).mapped('amount_untaxed_signed'))
    qn = qs.month - 1 + 3
    qe = datetime.date(qs.year + qn // 12, qn % 12 + 1, 1) - datetime.timedelta(days=1)
    data['incentive'] = {
        'month': ms.strftime('%Y-%m'), 'from': ms.strftime('%d/%m/%Y'), 'to': me.strftime('%d/%m/%Y'),
        'money_total': round(money_total), 'money_by_age': [round(x) for x in money], 'recovery': rec,
        'item_bills': len(items), 'item_sheets': round(sheets), 'item_earned': round(item_amt), 'item_paid': round(item_pay), 'item_held': held,
        'cap': cap, 'capped': round(capped), 'total': total,
        'over90_start': round(o90['ms']), 'over90_now': round(o90['me']), 'sales': round(sales),
        'quarter': {'from': qs.strftime('%d/%m/%Y'), 'to': qe.strftime('%d/%m/%Y'), 'over90_start': round(o90['qs']), 'over90_now': round(o90['me']),
                    'cut_pct': round(cut * 100, 1), 'bonus_if_now': bonus, 'b25': B25.get(uid_, 0), 'b40': B40.get(uid_, 0)},
    }

action = {'type': 'ir.actions.act_window_close', 'agw': data}
