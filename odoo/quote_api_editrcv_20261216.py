### FUNC (insert before "out = {'ok': False}")
def go_rcv_lock(g):
    # Lakshay 16 Dec 2026: a glass receipt can be corrected from the Quote Maker until the client invoice of its order is made
    so = g.x_sale_order_id or (g.x_lot_id.x_sale_order_id if g.x_lot_id else False)
    if not so:
        return ''
    for inv in so.sudo().invoice_ids:
        if inv.move_type == 'out_invoice' and inv.state != 'cancel':
            return 'The client invoice %s for %s is already made, so this receipt can no longer be changed in the app. Ask the office to correct it in Odoo.' % ((inv.name if inv.name and inv.name != '/' else 'draft'), so.name)
    return ''

### LIST (insert before "            lot = g.x_lot_id\n            rows.append({'id': g.id,")
            rsm = {}
            for rl in g.x_receipt_ids.mapped('x_line_ids'):
                if rl.x_qty_defective and rl.x_defect_reason:
                    rsm[rl.x_line_id.id] = rl.x_defect_reason
            lk = go_rcv_lock(g) if g.x_receipt_ids else ''

### EDIT (insert before "            elif act not in ('hold', 'release', 'cancel', 'revise', 'move', 'confirm_pi'):")
            elif act == 'editrcv':
                # Lakshay 16 Dec 2026: the glass team corrects a saved receipt (good / defective per piece) whenever needed,
                # until the client invoice of the order is made. A correction sends no WhatsApp; a note goes on the glass order.
                if not (guser.has_group('agw_tostem.group_order_processing') or guser.has_group('agw_tostem.group_tostem_admin') or guser.has_group('agw_tostem.group_glass_order') or guser.has_group('base.group_system')):
                    raise UserError('Glass receipts are corrected by the glass team.')
                lockr = go_rcv_lock(g)
                if lockr:
                    raise UserError(lockr)
                if g.x_state in ('draft', 'cancel') or not g.x_receipt_ids:
                    raise UserError('This glass order has no receipt to correct.')
                raw = ';'.join([P.get(k) or '' for k in ('rows', 'rowsb', 'rowsc', 'rowsd')])
                todo = {}
                for part in raw.split(';'):
                    bits = part.strip().split(':')
                    if len(bits) < 3 or not bits[0].isdigit() or not bits[1].isdigit() or not bits[2].isdigit():
                        continue
                    rs = bits[3] if len(bits) > 3 and bits[3] in ('broken', 'wrong_size', 'defect', 'other') else ''
                    todo[int(bits[0])] = (int(bits[1]), int(bits[2]), rs)
                if not todo:
                    raise UserError('Nothing to correct')
                RL = SU['x_agw_glass_receipt_line']
                newest = g.x_receipt_ids.sorted(lambda r: (r.x_date, r.id))[-1:]
                touched = []
                changes = []
                for l in g.x_line_ids:
                    if l.id not in todo:
                        continue
                    T, B, rs = todo[l.id]
                    if T > (l.x_qty or 0):
                        raise UserError('%s %sx%s: %s good is more than the %s ordered.' % (l.x_window or '', l.x_width or 0, l.x_height or 0, T, l.x_qty or 0))
                    rls = RL.search([('x_line_id', '=', l.id), ('x_receipt_id.x_order_id', '=', g.id)], order='id desc')
                    curT = sum(rls.mapped('x_qty_ok'))
                    curB = sum(rls.mapped('x_qty_defective'))
                    oldrs = ''
                    for rl in rls:
                        if rl.x_qty_defective and rl.x_defect_reason and not oldrs:
                            oldrs = rl.x_defect_reason
                    if T == curT and B == curB and (not B or not rs or rs == oldrs):
                        continue
                    if B and not (rs or oldrs):
                        raise UserError('%s %sx%s: give the defect for the defective pieces.' % (l.x_window or '', l.x_width or 0, l.x_height or 0))
                    if not rls:
                        rls = RL.create({'x_receipt_id': newest.id, 'x_line_id': l.id, 'x_qty_ok': 0, 'x_qty_defective': 0})
                    d = T - curT
                    for rl in rls:
                        if d == 0:
                            break
                        if d > 0:
                            rl.write({'x_qty_ok': (rl.x_qty_ok or 0) + d})
                            d = 0
                        else:
                            tk = min(rl.x_qty_ok or 0, -d)
                            if tk:
                                rl.write({'x_qty_ok': (rl.x_qty_ok or 0) - tk})
                                d += tk
                    d = B - curB
                    for rl in rls:
                        if d == 0:
                            break
                        if d > 0:
                            rl.write({'x_qty_defective': (rl.x_qty_defective or 0) + d})
                            d = 0
                        else:
                            tk = min(rl.x_qty_defective or 0, -d)
                            if tk:
                                rl.write({'x_qty_defective': (rl.x_qty_defective or 0) - tk})
                                d += tk
                    for rl in rls:
                        if rl.x_qty_defective:
                            rl.write({'x_defect_reason': rs or rl.x_defect_reason or oldrs})
                        elif rl.x_defect_reason:
                            rl.write({'x_defect_reason': False})
                        if rl.x_receipt_id.id not in touched:
                            touched.append(rl.x_receipt_id.id)
                    REASON = {'broken': 'broken', 'wrong_size': 'wrong size', 'defect': 'defect in glass', 'other': 'other'}
                    changes.append('%s %sx%s: good %s to %s, defective %s to %s%s' % (l.x_window or '', l.x_width or 0, l.x_height or 0, curT, T, curB, B, (' (' + REASON.get(rs or oldrs, '') + ')') if B else ''))
                if not changes:
                    raise UserError('Nothing changed')
                RC = SU['x_agw_glass_receipt'].with_context(agw_rcv_edit=True)
                for rc in RC.browse(touched):
                    for rl in rc.x_line_ids:
                        if not rl.x_qty_ok and not rl.x_qty_defective:
                            rl.unlink()
                    if not rc.x_line_ids:
                        rc.unlink()
                    else:
                        why = []
                        fr = False
                        for rl in rc.x_line_ids:
                            if rl.x_qty_defective:
                                why.append('%s %sx%s: %s %s' % (rl.x_line_id.x_window or '', rl.x_line_id.x_width or 0, rl.x_line_id.x_height or 0, rl.x_qty_defective, rl.x_defect_reason or ''))
                                fr = fr or rl.x_defect_reason
                        rc.write({'x_pcs_ok': sum(rc.x_line_ids.mapped('x_qty_ok')), 'x_pcs_defective': sum(rc.x_line_ids.mapped('x_qty_defective')),
                                  'x_defect_reason': fr, 'x_note': '; '.join(why)[:250]})
                g = SU['x_agw_glass_order'].with_context(active_test=False).browse(g.id)
                msg = 'Glass receipt corrected by %s in the Quote Maker: %s.' % (guser.name, '; '.join(changes))
                billed = 0
                for pl in (g.x_po_id.order_line if g.x_po_id else []):
                    billed = max(billed, pl.qty_invoiced or 0)
                if billed > (g.x_pcs_ok or 0):
                    msg += ' Note: the vendor bill already covers %s pieces, more than the %s now received good - accounts to check the bill.' % (billed, g.x_pcs_ok or 0)
                lot = g.x_lot_id
                if lot and lot.x_glass_recd_date:
                    allo = SU['x_agw_glass_order'].search([('x_lot_id', '=', lot.id), ('x_state', 'not in', ('draft', 'cancel'))])
                    need = 0
                    good = 0
                    for ao in allo:
                        if not ao.x_rework_of_id:
                            need += ao.x_pcs or 0
                            good += ao.x_pcs_ok or 0
                    if good < need:
                        lot.write({'x_glass_recd_date': False})
                        lot.message_post(body='Glass Recd. On Date cleared: a glass receipt of %s was corrected and %s piece(s) are pending again.' % (g.x_name or '', need - good), subtype_xmlid='mail.mt_note')
                g.message_post(body=msg, subtype_xmlid='mail.mt_note')
                out = {'ok': True, 'state': g.x_state, 'good': g.x_pcs_ok or 0, 'bad': g.x_pcs_defective or 0, 'pending': g.x_pcs_pending or 0}
