elif (P.get('op') or '') in ('clients', 'pledger'):
    # 19 Dec 2026 (Lakshay): Glass Wholesale view - client list for Sunil / Sandeep / Vidhi, then ledger and bills.
    # Vidhi's clients = Bathinda wholesale group (tags in ICP agw.owner.vidhi_tag_ids) not with Sunil / Sandeep.
    try:
        SUP = env['res.partner'].sudo().with_context(active_test=False)
        LT = ['asset_receivable', 'liability_payable']
        FS = [int(x) for x in (ICP.get_param('agw.fr.user_ids') or '31,32').split(',') if x.strip().isdigit()]
        VT = [int(x) for x in (ICP.get_param('agw.owner.vidhi_tag_ids') or '180').split(',') if x.strip().isdigit()]
        uid = int(P.get('uid') or 0) if str(P.get('uid') or '').isdigit() else 0
        if P.get('op') == 'clients':
            if uid in FS:
                ps = SUP.search(['|', ('agw_salesperson_ids', 'in', [uid]), ('commercial_partner_id.agw_salesperson_ids', 'in', [uid])]).mapped('commercial_partner_id')
            else:
                ps = SUP.search([('category_id', 'in', VT), ('parent_id', '=', False), '!', ('agw_salesperson_ids', 'in', FS)])
            bal = {}
            for p in ps:
                bal[p.id] = 0.0
            last = {}
            if ps:
                for partner, b in env['account.move.line'].sudo()._read_group([('partner_id', 'child_of', ps.ids), ('parent_state', '=', 'posted'), ('account_id.account_type', 'in', LT)], ['partner_id'], ['balance:sum']):
                    c = partner.commercial_partner_id.id
                    if c in bal:
                        bal[c] += b or 0.0
                for partner, d in env['account.move'].sudo()._read_group([('commercial_partner_id', 'in', ps.ids), ('move_type', '=', 'out_invoice'), ('state', '=', 'posted')], ['commercial_partner_id'], ['invoice_date:max']):
                    last[partner.id] = d and d.strftime('%d-%m-%Y') or ''
            rows = []
            for p in ps:
                if abs(bal[p.id]) < 1 and P.get('zero') != '1':
                    continue
                rows.append({'id': p.id, 'name': p.name or '', 'city': p.city or '', 'phone': p.phone or '', 'balance': round(bal[p.id], 2), 'last_bill': last.get(p.id, '')})
            rows.sort(key=lambda r: -r['balance'])
            due = sum([r['balance'] for r in rows if r['balance'] > 0])
            response = request.make_json_response({'ok': True, 'clients': rows, 'n': len(ps), 'due': round(due, 2)}, headers=[('Cache-Control', 'no-store')])
        else:
            p = SUP.browse(int(P.get('partner') or 0)).exists()
            if not p:
                raise UserError('Party not found')
            p = p.commercial_partner_id
            today = (datetime.datetime.now() + datetime.timedelta(hours=5, minutes=30)).date()
            fy = datetime.date(today.year if today.month >= 4 else today.year - 1, 4, 1)
            AML = env['account.move.line'].sudo()
            base = [('partner_id', 'child_of', p.id), ('parent_state', '=', 'posted'), ('account_id.account_type', 'in', LT)]
            op_bal = 0.0
            for g in AML._read_group(base + [('date', '<', fy)], [], ['balance:sum']):
                op_bal = g[0] or 0.0
            run = op_bal
            lines = []
            for l in AML.search(base + [('date', '>=', fy)], order='date, move_id, id'):
                run += l.balance
                mv = l.move_id
                kind = {'out_invoice': 'Bill', 'out_refund': 'Credit note', 'in_invoice': 'Purchase', 'in_refund': 'Debit note'}.get(mv.move_type, 'Receipt' if l.balance < 0 else 'Entry')
                lines.append({'date': l.date.strftime('%d-%m-%Y'), 'kind': kind, 'ref': mv.name or '', 'dr': round(l.debit, 2), 'cr': round(l.credit, 2), 'bal': round(run, 2),
                              'move': mv.id if mv.move_type in ('out_invoice', 'out_refund') else 0, 'note': (l.name or '')[:60] if kind in ('Entry', 'Receipt') else ''})
            response = request.make_json_response({'ok': True, 'party': {'id': p.id, 'name': p.name, 'city': p.city or '', 'phone': p.phone or ''},
                                                   'from': fy.strftime('%d-%m-%Y'), 'opening': round(op_bal, 2), 'lines': lines[-300:], 'closing': round(run, 2)}, headers=[('Cache-Control', 'no-store')])
    except Exception as ex:
        env.cr.rollback()
        response = request.make_json_response({'ok': False, 'error': '%s' % ex})
