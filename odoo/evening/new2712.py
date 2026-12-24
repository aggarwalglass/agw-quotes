# Pavas 12 Dec 2026: one contact per client. A client must not get a second contact for the Jammu books
# (the "- JAMMU" copies). The contact already on the order is the one the Jammu invoice is raised against.
PUB = 3
SKIP = ['mr', 'mrs', 'ms', 'dr', 'ar', 'shri', 'smt', 'sh', 'messrs']
def nm(s):
    s = (s or '').lower()
    for w in SKIP:
        s = s.replace(w + '.', ' ')
        if s.startswith(w + ' '):
            s = s[len(w) + 1:]
    return ''.join([c for c in s if c.isalnum()])
P = env['res.partner'].sudo()
for r in records:
    if r.x_allow_duplicate or not r.customer_rank or r.parent_id or env.context.get('agw_dup_ok'):
        continue
    n = nm(r.name)
    if len(n) < 6:
        continue
    hit = False
    for o in P.search([('id', '!=', r.id), ('customer_rank', '>', 0), ('parent_id', '=', False)]):
        on = nm(o.name)
        if len(on) < 6:
            continue
        if (on == n and len(n) >= 8) or ((on in n or n in on) and min(len(on), len(n)) >= 10):
            hit = o
            break
    if not hit:
        continue
    if env.uid != PUB:
        raise UserError('A contact for this client already exists: "%s" (id %s).\n\nUse that contact. The same contact works for both sets of books, so the Jammu invoice can be raised on it - please do not make a second copy.\n\nIf this really is a different person, tick "This really is a different client" and save again.' % (hit.name, hit.id))
    r.message_post(body='Possible duplicate of "%s" (id %s). Please check before using this contact.' % (hit.name, hit.id), subtype_xmlid='mail.mt_note')
    # 24 Dec 2026 (Lakshay): to Kalra and Vidhi, who decide Same client / Different client on WhatsApp
    for uid in (23, 26):
        act = r.activity_schedule('mail.mail_activity_data_todo', user_id=uid, summary='Possible duplicate contact: %s' % r.name,
            note='This contact looks like a copy of "%s" (id %s). Reply on the WhatsApp message: Same client (they are merged) or Different client (both stay).' % (hit.name, hit.id))
        act.sudo().write({'x_agw_dup_id': hit.id})
