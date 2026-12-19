        # 19 Dec 2026 (Lakshay): Vidhi as a third box - the Bathinda wholesale group she deals with directly (no vehicle rule)
        VT = [int(x) for x in (ICP.get_param('agw.owner.vidhi_tag_ids') or '180').split(',') if x.strip().isdigit()]
        FS = [int(x) for x in (ICP.get_param('agw.fr.user_ids') or '31,32').split(',') if x.strip().isdigit()]
        vps = env['res.partner'].sudo().with_context(active_test=False).search([('category_id', 'in', VT), ('parent_id', '=', False), '!', ('agw_salesperson_ids', 'in', FS)])
        vbal = {}
        for vp in vps:
            vbal[vp.id] = 0.0
        if vps:
            for partner, b in env['account.move.line'].sudo()._read_group([('partner_id', 'child_of', vps.ids), ('parent_state', '=', 'posted'), ('account_id.account_type', 'in', ['asset_receivable', 'liability_payable'])], ['partner_id'], ['balance:sum']):
                c = partner.commercial_partner_id.id
                if c in vbal:
                    vbal[c] += b or 0.0
        people.append({'uid': int(ICP.get_param('agw.owner.vidhi_uid') or 26), 'short': 'Vidhi', 'name': 'Vidhi', 'vidhi': True, 'parties': len(vps),
                       'balance_now': round(sum([x for x in vbal.values() if x > 0]), 2), 'target': None, 'incentive': None})
