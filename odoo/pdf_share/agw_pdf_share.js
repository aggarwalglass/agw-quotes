/** @odoo-module ignore **/
/* AGW 24 Dec 2026: Party Ledger "WhatsApp" buttons send the PDF itself (company number, or the phone's share screen), not a link. */
odoo.define('@agw/pdf_share', ['@odoo/owl', '@web/core/user', '@web/core/registry', '@web/core/dialog/dialog', '@web/core/network/rpc'], function (require) {
  'use strict';
  const { Component, useState, xml, onMounted } = require('@odoo/owl');
  const { user } = require('@web/core/user');
  const { registry } = require('@web/core/registry');
  const { Dialog } = require('@web/core/dialog/dialog');
  const { rpc } = require('@web/core/network/rpc');
  user.updateContext({ agw_pdf: 1 });
  const errText = e => (e && e.data && e.data.message) || (e && e.message) || 'Something went wrong. Please try again.';

  class AgwPdfShare extends Component {
    static components = { Dialog };
    static props = ['*'];
    static template = xml`
      <Dialog title="props.p.title" size="'md'" footer="false">
        <div class="fw-bold fs-4" t-esc="props.p.party"/>
        <div t-if="s.err" class="alert alert-danger mt-2 mb-0" t-esc="s.err"/>
        <div t-if="s.done" class="alert alert-success mt-2 mb-0" t-esc="s.done"/>
        <div t-if="props.p.info" class="mt-3">
          <button class="btn btn-success btn-lg w-100" t-att-disabled="s.busy or s.done or props.p.info.why" t-on-click="send">
            <i t-attf-class="fa #{s.busy ? 'fa-spinner fa-spin' : 'fa-whatsapp'} me-2"/><t t-esc="s.busy ? 'Sending…' : props.p.send_label"/>
          </button>
          <div t-if="props.p.info.why" class="small text-danger mt-1" t-esc="props.p.info.why"/>
          <div t-else="" class="small text-muted mt-1"><t t-esc="props.p.send_note"/> Goes to <b t-esc="props.p.info.phone"/>.</div>
          <div t-if="props.p.info.last and !s.done" class="small text-muted">Last sent: <t t-esc="props.p.info.last"/></div>
        </div>
        <hr/>
        <div t-foreach="s.files" t-as="f" t-key="f_index" class="mb-2">
          <button class="btn btn-primary btn-lg w-100" t-att-disabled="!f.ready and !f.fail" t-on-click="() => this.share(f_index)">
            <i t-attf-class="fa #{f.ready ? 'fa-share-square-o' : (f.fail ? 'fa-refresh' : 'fa-spinner fa-spin')} me-2"/>
            <t t-esc="f.ready ? (canShare ? f.label : f.label.replace('Share', 'Download')) : (f.fail ? 'Try again: ' + f.label : 'Preparing ' + f.label.replace('Share ', '') + '…')"/>
          </button>
        </div>
        <div class="small text-muted"><t t-if="canShare">Opens your phone's share screen: choose WhatsApp, then the client.</t><t t-else="">This device cannot share files directly, so the PDF is downloaded. Attach it in WhatsApp.</t></div>
        <div class="mt-3 text-center">
          <a t-if="canShare and s.files[0].ready" href="#" class="me-4" t-on-click.prevent="() => this.download(0)">Download PDF</a>
          <a t-if="props.p.link_action or props.p.wa_link" href="#" t-on-click.prevent="link">Send as a link</a>
        </div>
      </Dialog>`;
    setup() {
      this.blobs = [];
      let ok = false;
      try { ok = !!(navigator.canShare && navigator.canShare({ files: [new File(['x'], 'x.pdf', { type: 'application/pdf' })] })); } catch (e) { ok = false; }
      this.canShare = ok;
      this.s = useState({ busy: false, err: '', done: '', files: this.props.p.files.map(f => ({ label: f.label, ready: false, fail: false })) });
      onMounted(async () => { for (let i = 0; i < this.s.files.length; i++) await this.load(i); });
    }
    /* the PDF is fetched before the tap: iPhones open the share screen only straight from a tap */
    async load(i) {
      const f = this.s.files[i];
      f.fail = false;
      try {
        const r = await fetch(this.props.p.files[i].url, { credentials: 'same-origin' });
        const b = await r.blob();
        if (!r.ok || !/pdf/.test(b.type)) throw new Error('PDF');
        this.blobs[i] = new File([b], this.props.p.files[i].name, { type: 'application/pdf' });
        f.ready = true;
      } catch (e) { f.fail = true; this.s.err = 'The PDF could not be made. Please try again.'; }
    }
    run(what) {
      const p = this.props.p;
      return rpc('/web/action/run', { action_id: p.ui_action, context: { ...user.context, agw_kind: p.kind, agw_id: p.rid, agw_do: what } });
    }
    async send() {
      if (this.s.busy || this.s.done) return;
      this.s.busy = true; this.s.err = '';
      try { const r = await this.run('send'); this.s.done = r.params.msg; } catch (e) { this.s.err = errText(e); }
      this.s.busy = false;
    }
    async share(i) {
      if (!this.s.files[i].ready) { this.s.err = ''; return this.load(i); }
      if (!this.canShare) return this.download(i);
      try { await navigator.share({ files: [this.blobs[i]] }); }
      catch (e) { if (e && e.name !== 'AbortError') this.download(i); return; }
      if (this.props.p.info) this.run('shared').catch(() => {});
    }
    download(i) {
      const u = URL.createObjectURL(this.blobs[i]), a = document.createElement('a');
      a.href = u; a.download = this.blobs[i].name; document.body.appendChild(a); a.click(); a.remove();
      setTimeout(() => URL.revokeObjectURL(u), 60000);
    }
    async link() {
      const p = this.props.p;
      if (p.wa_link) { window.location = p.wa_link; return; }
      try {
        const r = await rpc('/web/action/run', { action_id: p.link_action, context: { ...user.context, agw_pdf: 0, active_model: 'res.partner', active_id: p.rid, active_ids: [p.rid], agw_party: p.rid, agw_mode: /Payable/.test(p.title) ? 'pay' : 'rec' } });
        window.location = r.url;
      } catch (e) { this.s.err = errText(e); }
    }
  }
  registry.category('actions').add('agw_pdf_share', (env, action) => { env.services.dialog.add(AgwPdfShare, { p: action.params }); });
  return {};
});
