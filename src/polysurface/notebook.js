'use strict';
const data = JSON.parse(document.getElementById('payload').textContent);
const research = data.research;
const snapshots = research.observations;
const example = 'KXBTC-26NOV1817-B64625';
const el = id => document.getElementById(id);
const put = (id, value) => { el(id).textContent = value; };
const money = x => x.toLocaleString('en-US', {style:'currency', currency:'USD'});
const cents = x => (100*x).toFixed(2)+'¢';
const strike = k => Number(k).toLocaleString('en-US', {maximumFractionDigits:2});
const utc = iso => iso.slice(0,16).replace('T',' ');
function row(id, values) {
  const tr = el(id).insertRow();
  for (const value of values) {
    const td = tr.insertCell();
    if (value instanceof Node) td.append(value); else td.textContent=value;
  }
  return tr;
}
function option(parent, value, label) { parent.add(new Option(label,value)); }

const sections = [...document.querySelectorAll('main section')];
const buttons = sections.map(s => {
  const b = document.createElement('button');
  b.textContent=s.dataset.title; b.onclick=()=>show(s.id); b.setAttribute('aria-controls',s.id);
  document.querySelector('nav').append(b); return b;
});
function show(id) {
  for (const [i,s] of sections.entries()) {
    s.hidden=s.id!==id; buttons[i].setAttribute('aria-pressed',String(!s.hidden));
  }
  if (id==='replay') renderTrade();
}
el('print').onclick=()=>window.print();

let tradeObs=0, selected, included=[true,true,true], changedPrice=null, revealed=false;
function loadTrade(obs, r, n) {
  tradeObs=obs; selected=r; el('direction').value=r.direction; el('lot').value=n;
  included=[true,true,true]; changedPrice=null; revealed=false; show('replay');
}
function resetCase() {
  loadTrade(0,snapshots[0].rows.find(r=>r.bracket===example && r.direction==='sell lower'),100);
}
function tradeLegs() {
  const sellLower=el('direction').value==='sell lower';
  return ['lower','bracket','upper'].map((role,i)=>{
    const ticker=selected[role], m=snapshots[tradeObs].tickets[ticker];
    const sell=i===0 ? sellLower : !sellLower;
    const side=sell?'bid':'ask';
    const orig=Math.round(Number(m['yes_'+side+'_dollars'])*100);
    return {role,ticker,m,sell,orig,price:i===1 && changedPrice!==null?changedPrice:orig,
            depth:Number(m['yes_'+side+'_size_fp']||0),label: ['Lower threshold','Bracket','Upper threshold'][i]};
  });
}
// Cash and payouts stay in integer cents. The source contracts use a whole-cent price ladder.
function bookPnL(legs,n,all,mask=included) {
  let cash=0, fees=0;
  const payout=[0,0,0];
  const bits=[[0,1,1],[0,1,0],[0,0,1]];
  legs.forEach((leg,i)=>{
    const active=leg.orig>0 && leg.orig<100;
    const fill=all?n:(active && mask[i]?Math.min(n,Math.floor(leg.depth)):0);
    const sign=leg.sell?-1:1;
    const fee=Math.ceil(7*fill*leg.price*(100-leg.price)/10000);
    fees+=fee; cash-=sign*fill*leg.price+fee;
    bits[i].forEach((bit,j)=>{ payout[j]+=sign*100*bit*fill; });
  });
  return {fees,cash,payout,total:payout.map(x=>x+cash)};
}
function drawPayoff(selectedPnL, planned, boundaries) {
  const canvas=el('payoff'), rect=canvas.getBoundingClientRect();
  if (!rect.width) return;
  const ratio=window.devicePixelRatio||1, w=rect.width, h=rect.height;
  canvas.width=Math.round(w*ratio);canvas.height=Math.round(h*ratio);
  const c=canvas.getContext('2d'); c.scale(ratio,ratio);
  const values=[...selectedPnL,...(planned||[]),0].map(x=>x/100);
  const min=Math.min(...values),max=Math.max(...values), margin=Math.max(.025,(max-min)*.17);
  const y=v=>12+(max+margin-v)/(max-min+2*margin)*(h-44);
  const l=56,r=w-5, col=(r-l)/3;
  c.font='12px monospace';c.textBaseline='middle';c.fillStyle='#d0e4d9';
  c.strokeStyle='#567b6b';c.setLineDash([2,3]);c.beginPath();c.moveTo(l,y(0));c.lineTo(r,y(0));c.stroke();
  for(const val of new Set([min,max])) c.fillText(money(val),0,y(val));
  for(let j=1;j<3;j++){c.beginPath();c.moveTo(l+j*col,8);c.lineTo(l+j*col,h-25);c.stroke();}
  function line(arr,color,dash,weight){
    c.beginPath();c.strokeStyle=color;c.lineWidth=weight;c.setLineDash(dash);
    arr.forEach((val,j)=>{const yy=y(val/100);if(j===0)c.moveTo(l,yy);else c.lineTo(l+j*col,yy);c.lineTo(l+(j+1)*col,yy);});
    c.stroke();
  }
  line(selectedPnL,'#a8ebc7',[],4);
  if(planned) line(planned,'#eed196',[5,5],1.8);
  c.setLineDash([]);c.textAlign='center';c.fillStyle='#d8e7de';
  boundaries.forEach((v,i)=>c.fillText('$'+strike(v),l+(i+1)*col,h-11));
}
function renderTrade() {
  if (!selected) return;
  const n=Number(el('lot').value),legs=tradeLegs(), bracket=legs[1];
  const calc=bookPnL(legs,n,false);
  const planned=legs.every(l=>l.orig>0 && l.orig<100)?bookPnL(legs,n,true):null;
  const lo=Number(bracket.m.lo),hi=Number(bracket.m.hi);
  put('trade-date',utc(snapshots[tradeObs].timestamp)+' UTC');
  el('legs').replaceChildren();
  legs.forEach((leg,i)=>{
    const box=document.createElement('input');box.type='checkbox';box.checked=included[i];box.setAttribute('aria-label','Include '+leg.label);
    box.onchange=()=>{included[i]=box.checked;renderTrade();el('legs').querySelectorAll('input')[i].focus();};
    const name=document.createElement('span');name.append((leg.sell?'Sell ':'Buy ')+leg.label);
    const detail=document.createElement('div');detail.className='ticker';detail.textContent=leg.ticker;name.append(detail);
    const active=leg.orig>0 && leg.orig<100;
    row('legs',[box,name,active?leg.price+'¢':'—',leg.depth,active && included[i]?Math.min(n,Math.floor(leg.depth)):0]);
  });
  el('price').disabled=bracket.orig<=0 || bracket.orig>=100;
  el('price').value=bracket.price;put('price-val',el('price').disabled?'—':bracket.price+'¢');
  put('miss',included[1]?'Miss the bracket':'Restore bracket fill');
  put('quote-note',(changedPrice===null?'Archived quotes.':'Counterfactual bracket price. Archived side was '+bracket.orig+'¢.')+' Fees on selected fills: '+money(calc.fees/100)+'.');
  put('worst',money(Math.min(...calc.total)/100)+' worst case');
  el('states').replaceChildren();
  const labels=['Below $'+strike(lo),'$'+strike(lo)+' to $'+strike(hi-.01),'$'+strike(hi)+' or above'];
  calc.total.forEach((total,j)=>row('states',[labels[j],money(calc.payout[j]/100),money(calc.cash/100),money(total/100)]));
  const bracketFilled=bracket.depth>=1 && bracket.orig>0 && bracket.orig<100 && included[1];
  const comparison=bracketFilled ? bookPnL(legs,n,false,[included[0],false,included[2]]) : planned;
  put('comparator',bracketFilled?'If bracket misses':'All three requested');
  drawPayoff(calc.total,comparison?.total,[lo,hi]);
  const fix=research.resolutions.fixes[bracket.m.close];
  el('reveal').disabled=fix===undefined;
  put('reveal',revealed?'Hide official outcome':'Reveal official outcome');
  put('outcome',fix===undefined?'No finalized result in this archive for this close.':
    (revealed?'BRTI fixed at $'+strike(fix)+'. Selected fills would settle at '+money(calc.total[fix<lo?0:(fix<hi?1:2)]/100)+'.':''));
}
el('miss').onclick=()=>{included[1]=!included[1];renderTrade();};
el('reveal').onclick=()=>{revealed=!revealed;renderTrade();};
el('lot').onchange=renderTrade;
el('direction').onchange=()=>{changedPrice=null;renderTrade();};
el('price').oninput=()=>{changedPrice=Number(el('price').value);renderTrade();};
el('reset').onclick=resetCase;
window.addEventListener('resize',()=>{if(!el('replay').hidden)renderTrade();});

let page=0;
snapshots.forEach((s,i)=>option(el('obs'),i,utc(s.timestamp)+' UTC'));
function showMass() {
  const snap=snapshots[Number(el('obs').value)],book=snap.books[Number(el('witness').value)];
  el('mass').replaceChildren();
  if(!book)return;
  const cert=book.certificates.find(c=>c.contracts_per_leg===Number(el('size').value) && !c.fees_included);
  for(const p of cert.state_prices||[]) row('mass',[p.from_inclusive,p.to_exclusive,(100*p.mass_usd/cert.contracts_per_leg).toFixed(2)+'%']);
  if (!cert.coherent) row('mass',['Conflicting cycle',cert.cycle.map(e=>e.leg).join(' → '),money(cert.guaranteed_cash_usd)]);
}
function showOffer() {
  const n=Number(el('size').value),price=Number(el('offer').value);
  const proof=research.offer_scenarios.find(s=>s.contracts_per_leg===n && s.ask_cents===price);
  put('offer-label',price+'¢');
  put('offer-proof',proof.coherent?'A consistent state-price distribution exists at '+n+' per leg.':
    'At '+n+' per leg the solver found a package with minimum terminal P&L of '+money(proof.guaranteed_cash_usd)+' if all legs fill.');
  el('offer-legs').replaceChildren();
  for(const e of proof.cycle||[]) row('offer-legs',[e.leg,money(e.cost_usd)]);
  el('offer-legs').closest('table').hidden=proof.coherent;
}
el('offer').oninput=showOffer;
function showQuotes() {
  const idx=Number(el('obs').value),s=snapshots[idx],n=Number(el('size').value),filter=el('filter').value.trim().toUpperCase();
  const counts=s.summary.find(x=>x.contracts_per_leg===n);
  put('n-match',counts.matched_directions);put('n-size',counts.within_displayed_size);put('n-pos',counts.positive_after_fees);
  const mid=s.midpoints.find(v=>v.size===n);
  put('midpoint-note',mid.comparable+' sized directions also had two-sided quotes on every leg. Of those, '+mid.at_mid+' looked profitable at midpoints, '+mid.at_touch+' survived crossing the spread and '+mid.after_fees+' stayed positive after fees.');
  const rows=s.rows.filter(r=>r.size===n && [r.bracket,r.lower,r.upper].some(t=>t.includes(filter)));
  rows.sort((a,b)=>(b.quote?.net_usd??-Infinity)-(a.quote?.net_usd??-Infinity));
  const pages=Math.max(1,Math.ceil(rows.length/8));page=Math.min(Math.max(0,page),pages-1);
  el('quotes').replaceChildren();
  for(const r of rows.slice(8*page,8*page+8)) {
    const open=document.createElement('button');open.className='plain';open.textContent='Replay';
    open.setAttribute('aria-label','Replay '+r.bracket+' '+r.direction);
    open.onclick=()=>{loadTrade(idx,r,n);el('replay').scrollIntoView({block:'start'});};
    row('quotes',[r.bracket,r.direction,r.quote?money(r.quote.fees_usd):'—',r.quote?money(r.quote.net_usd):'—',open]);
  }
  put('count',rows.length?'Page '+(page+1)+' of '+pages+' · '+rows.length+' directions':'No matching tickers');
  el('prev').disabled=page===0;el('next').disabled=page>=pages-1;
  const prev=el('witness').value;
  el('books').replaceChildren();el('witness').replaceChildren();
  s.books.forEach((book,i)=>{
    const cs=book.certificates.filter(c=>c.contracts_per_leg===n);
    option(el('witness'),i,utc(book.close));
    row('books',[utc(book.close),book.contracts,cs[0].quoted_sides,...cs.map(c=>c.coherent?'Consistent':'Price conflict')]);
  });
  if(prev && Number(prev)<s.books.length)el('witness').value=prev;
  showMass();showOffer();
}
el('prev').onclick=()=>{page--;showQuotes();};el('next').onclick=()=>{page++;showQuotes();};
for(const [id,event] of [['obs','onchange'],['size','onchange'],['filter','oninput']]) el(id)[event]=()=>{page=0;showQuotes();};
el('witness').onchange=showMass;

const c=data.case;
put('case-id',c?c.ticker:'No matched contract.');
if(c) {
  el('case-body').hidden=false;
  for(const [name,v] of [['Bid',c.venue_bid],['Ask',c.venue_ask],['Calendar probability blend',c.naive_cal_bl_fair],['Variance-clock SVI parameter blend',c.bl_fair],['Buy break-even · 1 contract',c.venue_ask+c.buy_fee_bps/10000],['Buy break-even · 100 in one fill',c.buy_break_even_100]])row('model',[name,cents(v)]);
  put('hedge','The nearest quoted Deribit vertical spans $'+strike(c.pin_width_usd)+' and settles '+c.clock_gap_hours+' hours apart. Its indicative fee-adjusted bid / ask is '+cents(c.exec_cs_bid)+' / '+cents(c.exec_cs_ask)+'. Its terminal payoff rises gradually across the strikes.');
}
for(const v of research.held_out_bracket) if(v)row('band',[v.size,cents(v.bid_equivalent),cents(v.ask_equivalent)]);
const hedgeBand=research.held_out_bracket.find(v=>v && v.size===100);
if(hedgeBand) for(const [label,path] of [['Lower',hedgeBand.lower_path],['Upper',hedgeBand.upper_path]]) {
  for(const edge of path) row('path',[label,edge.leg,money(edge.cost_usd)]);
}
if(data.slices.length)put('fit-status','Optimizer: '+data.slices[0].optimizer_message+'. '+(data.slices[0].optimizer_converged?'':'Values shown use the last iterate.'));
for(const s of data.slices)row('slices',[s.expiry_code,s.num_strikes,(100*s.atm_iv).toFixed(1)+'%',s.rmse_iv_bps.toFixed(1)]);
for(const r of data.scenarios)row('stress',[r.shock_spec,money(r.unhedged_pnl),money(r.hedged_pnl)]);
const lob=data.lob;
put('bench',(lob.msgs_per_sec/1e6).toFixed(1)+'M synthetic messages/s on '+lob.platform+' · median of five 5M-message replays · '+lob.sizeof_order_node+'-byte nodes.');
for(const op of ['add','modify','cancel','match'])row('lat',[op,lob[op+'_p50_ns'].toFixed(1),lob[op+'_p99_ns'].toFixed(1)]);
for(const s of snapshots){
  const r=s.summary.find(c=>c.contracts_per_leg===100);
  row('brief-table',[utc(s.timestamp),r.matched_directions,r.within_displayed_size,r.positive_after_fees]);
}
const comparisons=snapshots.map(s=>s.midpoints.find(v=>v.size===100));
const sum=k=>comparisons.reduce((n,v)=>n+v[k],0);
put('brief-mid','Among '+sum('comparable')+' sized directions with valid two-sided quotes on every leg, '+sum('at_mid')+' showed positive midpoint edges and '+sum('at_touch')+' retained an edge after crossing the quoted spread.');
const checked=Object.values(research.resolutions.checked).reduce((a,b)=>a+b,0);
put('brief-res',checked+' matched payoffs were subsequently checked against official results at two BTC fixings, with '+research.resolutions.mismatches.length+' mismatches. The worked trade fixed at $'+strike(research.resolutions.case_fix)+'.');
showQuotes();resetCase();
