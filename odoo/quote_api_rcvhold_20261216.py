### LOCK (replaces go_rcv_lock in action 2161)
def go_glass_line(il):
    # 16 Dec 2026: a client invoice line is glass if its product category, product name or description says GLASS
    if il.display_type != 'product':
        return False
    txt = ' '.join([il.product_id.categ_id.complete_name or '', il.product_id.name or '', il.name or '']).upper()
    return 'GLASS' in txt

def go_rcv_lock(g):
    # Lakshay 16 Dec 2026: a glass receipt can be corrected from the Quote Maker until a client invoice with glass
    # (a glass line) is made on the glass order's sales order. Other client invoices (advance, frames, fittings) do not lock it.
    so = g.x_sale_order_id or (g.x_lot_id.x_sale_order_id if g.x_lot_id else False)
    if not so:
        return ''
    for inv in so.sudo().invoice_ids:
        if inv.move_type == 'out_invoice' and inv.state != 'cancel':
            for il in inv.invoice_line_ids:
                if go_glass_line(il):
                    return 'The client glass invoice %s for %s is already made, so this receipt can no longer be changed in the app. Ask the office to correct it in Odoo.' % ((inv.name if inv.name and inv.name != '/' else 'draft'), so.name)
    return ''

def go_billed(g):
    # pieces billed by the vendor on this glass order: bill lines on the order's purchase order (in pieces);
    # a bill linked to the glass order without purchase lines counts as covering every piece ordered
    pol = g.x_po_id.order_line.ids if g.x_po_id else []
    bills = SU['account.move'].search([('move_type', 'in', ('in_invoice', 'in_refund')), ('state', '!=', 'cancel'), '|', ('x_glass_order_id', '=', g.id), ('invoice_line_ids.purchase_line_id', 'in', pol or [0])])
    billed = 0
    for b in bills:
        q = 0
        linked = False
        for bl in b.invoice_line_ids:
            if bl.purchase_line_id and bl.purchase_line_id.id in pol:
                q += bl.quantity or 0
                linked = True
        if not linked:
            q = g.x_pcs or 0
        billed += (-q) if b.move_type == 'in_refund' else q
    return billed, bills

### HOLD (replaces the "billed" block in act editrcv)
                billed, bills = go_billed(g)
                if billed > (g.x_pcs_ok or 0):
                    # Lakshay 16 Dec 2026: such a vendor bill is held - reset to draft if posted, and it cannot be posted
                    # until the pieces received good cover it (automation "AGW glass bill: held after a receipt correction")
                    held = []
                    for b in bills:
                        if b.move_type != 'in_invoice':
                            continue
                        was = b.state
                        nm = b.name if b.name and b.name != '/' else ('draft bill %s' % b.id)
                        if b.state == 'posted':
                            try:
                                b.button_draft()
                            except Exception as e:
                                held.append('%s (could not be reset to draft: %s - accounts to do it)' % (nm, str(e)[:120]))
                                b.write({'x_rcv_hold': True})
                                continue
                        b.write({'x_rcv_hold': True})
                        b.message_post(body='On hold: the glass receipt of %s was corrected by %s. The vendor has billed %s pieces but only %s are received good. This bill cannot be posted until the pieces received good cover it.%s' % (g.x_name or '', guser.name, billed, g.x_pcs_ok or 0, ' It was posted and has been reset to draft.' if was == 'posted' else ''), subtype_xmlid='mail.mt_note')
                        held.append('%s (%s)' % (nm, 'reset to draft' if was == 'posted' else 'draft'))
                    msg += ' The vendor has billed %s pieces but only %s are received good, so the bill is on hold and cannot be posted until they match: %s.' % (billed, g.x_pcs_ok or 0, ', '.join(held))

### GUARD (new server action on account.move, automation on state -> posted with x_rcv_hold)
# 16 Dec 2026 (Lakshay): a vendor glass bill held after a glass receipt correction cannot be posted until the pieces
# received good on its glass order cover the pieces billed. Once they do, posting goes through and the hold is released.
for b in records:
    if not b.x_rcv_hold or b.state != 'posted':
        continue
    g = b.x_glass_order_id
    if not g:
        pos = b.invoice_line_ids.mapped('purchase_line_id.order_id')
        g = env['x_agw_glass_order'].sudo().with_context(active_test=False).search([('x_po_id', 'in', pos.ids or [0])], limit=1)
    if not g:
        b.write({'x_rcv_hold': False})
        continue
    pol = g.x_po_id.order_line.ids if g.x_po_id else []
    bills = env['account.move'].sudo().search([('move_type', 'in', ('in_invoice', 'in_refund')), ('state', '!=', 'cancel'), '|', ('x_glass_order_id', '=', g.id), ('invoice_line_ids.purchase_line_id', 'in', pol or [0])])
    billed = 0
    for x in bills:
        q = 0
        linked = False
        for bl in x.invoice_line_ids:
            if bl.purchase_line_id and bl.purchase_line_id.id in pol:
                q += bl.quantity or 0
                linked = True
        if not linked:
            q = g.x_pcs or 0
        billed += (-q) if x.move_type == 'in_refund' else q
    if billed > (g.x_pcs_ok or 0):
        raise UserError('This glass bill is on hold: the glass receipt of %s was corrected and only %s pieces are received good, but %s pieces are billed. It can be posted once the pieces received good cover the bill (or after a credit note / correction of the bill).' % (g.x_name or '', g.x_pcs_ok or 0, billed))
    b.write({'x_rcv_hold': False})
    b.message_post(body='Hold released: %s pieces received good on %s now cover the %s pieces billed.' % (g.x_pcs_ok or 0, g.x_name or '', billed), subtype_xmlid='mail.mt_note')
