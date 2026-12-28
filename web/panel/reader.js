/* Reads an L&T etaCON M power-factor controller display from a photo (runs on the phone, no internet or AI service).
   readMeter(rgba, w, h) -> {found, cos, wpf, alarm, conf, wpfLabel}
   1. find the lit blue/purple screen, 2. straighten it to 600x420, 3. fit 7-segment digits at the display's fixed places. */
(function(root){
const W=600,H=420;
const SEG={a:[[1,-52],[7,-52],[13,-52]],f:[[-14,-34],[-15,-28],[-17,-20]],b:[[26,-34],[25,-28],[23,-20]],g:[[-7,0],[0,0],[7,0]],
  e:[[-21,20],[-23,27],[-24,34]],c:[[21,20],[19,27],[18,34]],d:[[-10,53],[-3,53],[4,53]]};
const HOLES=[[5,-26],[-2,27]];
const D={0:'abcdef',1:'bc',2:'abged',3:'abgcd',4:'fgbc',5:'afgcd',6:'afgedc',7:'abc',8:'abcdefg',9:'abcdfg',A:'abcefg'};
const MAIN={cx:[127,194,260],cy:200,s:1}, SUB={cx:[88,133,178],cy:361,s:.645};

function findScreen(px,w,h){
  const n=w*h, m=new Uint8Array(n);
  const ex=new Float32Array(n), hist=[];
  for(let i=0;i<n;i++){const r=px[4*i],g=px[4*i+1],b=px[4*i+2];ex[i]=b-(r+g)/2;if(i%37===0)hist.push(ex[i]);}
  hist.sort((a,b)=>a-b);const med=hist[hist.length>>1], hi=hist[Math.floor(hist.length*.97)];
  const thr=Math.max(med+14, med+(hi-med)*.35);
  for(let i=0;i<n;i++)m[i]=(ex[i]>thr&&px[4*i+2]>90)?1:0;
  // biggest connected blob with a screen-like shape
  const lab=new Int32Array(n), st=new Int32Array(n);let best=null,L=0;
  for(let i=0;i<n;i++){if(!m[i]||lab[i])continue;L++;let sp=0,c=0;st[sp++]=i;lab[i]=L;
    let x0=w,x1=0,y0=h,y1=0;const ext=[1e9,-1e9,-1e9,1e9],pt=[0,0,0,0];
    while(sp){const p=st[--sp];c++;const x=p%w,y=(p/w)|0;
      if(x<x0)x0=x;if(x>x1)x1=x;if(y<y0)y0=y;if(y>y1)y1=y;
      const s=x+y,d=x-y;
      if(s<ext[0]){ext[0]=s;pt[0]=p;}if(d>ext[1]){ext[1]=d;pt[1]=p;}if(s>ext[2]){ext[2]=s;pt[2]=p;}if(d<ext[3]){ext[3]=d;pt[3]=p;}
      if(x>0&&m[p-1]&&!lab[p-1]){lab[p-1]=L;st[sp++]=p-1;}if(x<w-1&&m[p+1]&&!lab[p+1]){lab[p+1]=L;st[sp++]=p+1;}
      if(y>0&&m[p-w]&&!lab[p-w]){lab[p-w]=L;st[sp++]=p-w;}if(y<h-1&&m[p+w]&&!lab[p+w]){lab[p+w]=L;st[sp++]=p+w;}}
    const bw=x1-x0+1,bh=y1-y0+1,ar=bw/bh;
    if(c>n*.006&&ar>1.05&&ar<2.3&&c/(bw*bh)>.5&&(!best||c>best.c))best={c,pt:pt.map(p=>[p%w,(p/w)|0])};}
  return best&&best.pt;
}
function homography(q){ // unit rect (W,H) -> quad
  const [[x0,y0],[x1,y1],[x2,y2],[x3,y3]]=q;
  const dx1=x1-x2,dx2=x3-x2,dx3=x0-x1+x2-x3,dy1=y1-y2,dy2=y3-y2,dy3=y0-y1+y2-y3;
  const den=dx1*dy2-dx2*dy1,g=(dx3*dy2-dx2*dy3)/den,k=(dx1*dy3-dx3*dy1)/den;
  return [x1-x0+g*x1,x3-x0+k*x3,x0,y1-y0+g*y1,y3-y0+k*y3,y0,g,k];
}
function straighten(px,w,h,q){
  const m=homography(q),out=new Float32Array(W*H);
  for(let y=0;y<H;y++)for(let x=0;x<W;x++){const u=x/(W-1),v=y/(H-1),z=m[6]*u+m[7]*v+1;
    let X=(m[0]*u+m[1]*v+m[2])/z,Y=(m[3]*u+m[4]*v+m[5])/z;
    X=Math.min(w-1.001,Math.max(0,X));Y=Math.min(h-1.001,Math.max(0,Y));
    const a=X|0,b=Y|0,fx=X-a,fy=Y-b,i=4*(b*w+a);
    const G=j=>(px[j]+px[j+1])/2;
    out[y*W+x]=(G(i)*(1-fx)+G(i+4)*fx)*(1-fy)+(G(i+4*w)*(1-fx)+G(i+4*w+4)*fx)*fy;}
  return out;
}
function integral(g){const I=new Float64Array((W+1)*(H+1));for(let y=0;y<H;y++){let s=0;for(let x=0;x<W;x++){s+=g[y*W+x];I[(y+1)*(W+1)+x+1]=I[y*(W+1)+x+1]+s;}}return I;}
function box(I,x0,y0,x1,y1){x0=Math.max(0,Math.round(x0));y0=Math.max(0,Math.round(y0));x1=Math.min(W,Math.round(x1));y1=Math.min(H,Math.round(y1));
  if(x1<=x0||y1<=y0)return 255;const k=W+1;return (I[y1*k+x1]-I[y0*k+x1]-I[y1*k+x0]+I[y0*k+x0])/((x1-x0)*(y1-y0));}
function pct(a,p){const b=Float32Array.from(a).sort();return b[Math.floor((b.length-1)*p)];}

function fit(g,I,G,first,range){
  const reg=[];for(let y=G.cy-60*G.s;y<G.cy+60*G.s;y+=2)for(let x=G.cx[0]-34*G.s;x<G.cx[2]+36*G.s;x+=2)reg.push(g[Math.round(y)*W+Math.round(x)]);
  const lo=pct(reg,.04),hi=pct(reg,.75);if(hi-lo<18)return null;
  const r=Math.max(1.5,3.2*G.s);
  const dark=(x,y)=>{const v=box(I,x-r,y-r,x+r+1,y+r+1);return Math.max(0,Math.min(1,(hi-v)/(hi-lo)))-.42;};
  let best=null;
  for(const sc of [.92,.96,1,1.04,1.08])for(let dy=-range;dy<=range;dy+=3)for(let dx=-range;dx<=range;dx+=3){
    const x0=(G.cx[1]);let tot=0;const dg=[];let conf=9;
    for(let i=0;i<3;i++){
      const cx=x0+(G.cx[i]-x0)*sc+dx,cy=G.cy+dy,s=G.s*sc,v={};
      for(const k in SEG){let t=0;for(const p of SEG[k])t+=dark(cx+p[0]*s,cy+p[1]*s);v[k]=t/3;}
      let ho=0;for(const p of HOLES)ho-=dark(cx+p[0]*s,cy+p[1]*s);
      const allow=i===0?first:'0123456789';let b1=-9,b2=-9,bd='';
      for(const d of allow){let t=0;for(const k in SEG)t+=D[d].includes(k)?v[k]:-v[k];if(t>b1){b2=b1;b1=t;bd=d;}else if(t>b2)b2=t;}
      tot+=b1+ho;dg.push(bd);conf=Math.min(conf,b1-b2);
    }
    if(!best||tot>best.tot)best={tot,txt:dg.join(''),conf};
  }
  return best;
}
// Is the lower line really the "WPF" screen? The meter also shows IND, kVAr, volts etc. there.
// Compares the lettering with a real WPF photo, letter by letter; 1 = identical. On 10 real photos (Dec 2026): WPF 0.76-0.92, other screens up to 0.55.
const NX=50,NY=28,WPF_T="77777777777787777777777666777678888888887667776778777777777777777777777776556755678888888765677657887787767777777766777777654576556778888876556775678877776467777776467777754566766674788888556677777888777752677777752677777436777777537888873478888888887777316777777416777772377777773278888714888888888877772167777773167777613777777723788887158888888888777712777777621777776147777777237888861588888898887776127777777227777761577787761488888516888888988877761377777771377777515777877615888885278888888888777514777777614778875267777775258888842788888888887775267777776257788753677777653788888547788887888877764777777765678777655568765558888886666888767888777667777777767777776545777556788888866568876678897775567777776477778754567876678888888456788767888977733666777743777777347788777888888872588888888899777227557657227778761478888888888888616888888889997761353675471277788615888888888888885078888888899977613326753613777875168888888888888841788888888999776031477534047888851688888888888888328888888889997750326776330577888427888888888888882388888888899977404577775416778784378888888888888724888888898999774367777765367778845888888888888887468888888988997756777777766777887678888888888888877888888899889977777777777777778877888888888888888888888899999999777777777777777788888888888888888888888899999999997777777777888778888888888888888888889888999999999977777777888888788888888888888888889899889999999999",LETTERS=[[0,17],[17,34],[34,50]],WPF_MIN=.66;
function label(I){
  let best=-1;const o=new Float32Array(NX*NY);
  for(let dy=-12;dy<=12;dy+=2)for(let dx=-14;dx<=14;dx+=2){
    for(let j=0;j<NY;j++)for(let i=0;i<NX;i++){const x=258+i*3+dx,y=318+j*3+dy;o[j*NX+i]=box(I,x-1,y-1,x+3,y+3);}
    let worst=1;
    for(const [p,q] of LETTERS){const n=(q-p)*NY;let sa=0,sb=0,u=0,v=0,w=0;
      for(let j=0;j<NY;j++)for(let i=p;i<q;i++){sa+=o[j*NX+i];sb+=+WPF_T[j*NX+i];}sa/=n;sb/=n;
      for(let j=0;j<NY;j++)for(let i=p;i<q;i++){const a=o[j*NX+i]-sa,b=WPF_T[j*NX+i]-sb;u+=a*b;v+=a*a;w+=b*b;}
      worst=Math.min(worst,u/Math.sqrt(v*w+1e-6));if(worst<best)break;}
    best=Math.max(best,worst);}
  return best;
}
const val=t=>t[0]==='1'?1:parseInt(t.slice(1),10)/100;
function readMeter(px,w,h){
  const q=findScreen(px,w,h);if(!q)return {found:false};
  const g=straighten(px,w,h,q),I=integral(g);
  const m=fit(g,I,MAIN,'01',15),s=fit(g,I,SUB,'01A',12);
  const out={found:true,quad:q,cos:null,wpf:null,alarm:null,conf:0,confSub:0,wpfLabel:label(I),raw:[m,s]};
  const ok=(f,min)=>f&&f.conf>=min&&f.tot>=4.2;
  if(ok(m,.45)&&(m.txt[0]==='0'||m.txt==='100')){out.cos=val(m.txt);out.conf=m.conf;}
  if(ok(s,.4)){if(s.txt[0]==='A')out.alarm=s.txt;else if(out.wpfLabel>=WPF_MIN&&(s.txt[0]==='0'||s.txt==='100')){out.wpf=val(s.txt);out.confSub=s.conf;}}
  out.isWpf=out.wpfLabel>=WPF_MIN;
  return out;
}
root.readMeter=readMeter;if(typeof module!=='undefined')module.exports={readMeter};
})(typeof self!=='undefined'?self:globalThis);
