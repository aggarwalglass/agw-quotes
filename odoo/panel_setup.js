/* One-time setup of the Panel Reading app in Odoo (run in a tab signed in as admin; NOT run yet as of 22 Dec 2026).
   Creating the model reloads Odoo and can take over a minute: call step1() without waiting, then check ir.model.
   step2(code) takes the text of odoo/agw_panel_api.py. Each step looks for existing records first. */
const rpc=async(m,f,a=[],k={})=>{const r=await fetch('/web/dataset/call_kw',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({jsonrpc:'2.0',method:'call',params:{model:m,method:f,args:a,kwargs:k}})}).then(r=>r.json());if(r.error)throw new Error(r.error.data?.message||r.error.message);return r.result};
const MODEL='x_agw_panel_reading';
async function step1(){
  if((await rpc('ir.model','search',[[['model','=',MODEL]]])).length)return 'exists';
  const F=(name,d,ttype,x={})=>[0,0,{name,field_description:d,ttype,state:'manual',...x}];
  const sel=[['both_on','Both machines ON'],['one_on','One machine ON'],['both_off','Both machines OFF']].map(([value,name],sequence)=>[0,0,{value,name,sequence}]);
  return rpc('ir.model','create',[[{name:'AGW Panel Reading',model:MODEL,state:'manual',order:'x_at desc, id desc',is_mail_thread:true,is_mail_activity:true,field_id:[
    F('x_name','Reading','char'),F('x_ref','App reference','char',{index:true}),F('x_at','Date & time','datetime',{index:true}),F('x_state','Machines','selection',{selection_ids:sel}),
    F('x_cos','Power factor (cos φ)','float'),F('x_wpf','Weekly power factor (WPF)','float'),F('x_has_wpf','WPF shown','boolean'),F('x_alarm','Meter alarm','char'),
    F('x_low','Below limit','boolean'),F('x_changed','Changed by hand','boolean'),F('x_read','App read from photo','char'),F('x_by','Taken by','char'),
    F('x_photo','Photo','binary'),F('x_photo_url','Photo link','char'),F('x_alert','Warning status','char')]}]]);
}
async function step2(code){
  const one=async(m,dom,vals)=>(await rpc(m,'search',[dom],{limit:1}))[0]||(await rpc(m,'create',[[vals]]))[0];
  const mid=(await rpc('ir.model','search',[[['model','=',MODEL]]]))[0];
  await one('ir.model.access',[['model_id','=',mid]],{name:'panel_reading_admin',model_id:mid,group_id:4,perm_read:true,perm_write:true,perm_create:true,perm_unlink:true});
  for(const [k,v] of [['agw.pr.min_pf','0.95'],['agw.pr.partner_ids','26363'],['agw.pr.alert_partner_ids','2688'],['agw.pr.approver_user_ids','8']])
    await one('ir.config_parameter',[['key','=',k]],{key:k,value:v});
  const api=await one('ir.actions.server',[['website_path','=','agw-panel-api']],{name:'AGW Panel Reading App API',model_id:1524,state:'code',code,website_path:'agw-panel-api',website_published:true});
  await one('ir.ui.view',[['model','=',MODEL],['type','=','list']],{name:'agw.panel.list',model:MODEL,type:'list',arch:'<list decoration-danger="x_low" create="0"><field name="x_at"/><field name="x_state"/><field name="x_cos"/><field name="x_wpf"/><field name="x_alarm"/><field name="x_low" column_invisible="1"/><field name="x_changed"/><field name="x_by"/><field name="x_alert"/></list>'});
  await one('ir.ui.view',[['model','=',MODEL],['type','=','form']],{name:'agw.panel.form',model:MODEL,type:'form',arch:'<form create="0"><sheet><group><group><field name="x_at"/><field name="x_state"/><field name="x_cos"/><field name="x_wpf"/><field name="x_has_wpf"/><field name="x_alarm"/></group><group><field name="x_low"/><field name="x_read"/><field name="x_changed"/><field name="x_by"/><field name="x_alert"/></group></group><field name="x_photo" widget="image"/></sheet><chatter/></form>'});
  const act=await one('ir.actions.act_window',[['res_model','=',MODEL]],{name:'ATG Panel Readings',res_model:MODEL,view_mode:'list,form'});
  const menu=await one('ir.ui.menu',[['name','=','ATG Panel Readings']],{name:'ATG Panel Readings',parent_id:1193,sequence:70,action:'ir.actions.act_window,'+act});
  return {mid,api,act,menu};
}
