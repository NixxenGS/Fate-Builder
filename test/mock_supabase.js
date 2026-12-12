(()=>{
const K='__mockdb';
const users={'u-gm':{id:'u-gm',email:'gm@x.com',user_metadata:{full_name:'GM Nix'},app_metadata:{provider:'discord'}},
 'u-p1':{id:'u-p1',email:'p1@x.com',user_metadata:{full_name:'Player One'},app_metadata:{provider:'google'}}};
const blank={characters:[],campaigns:[],campaign_members:[],scene_aspects:[],campaign_events:[],gm_state:[],rolls:[],profiles:[{id:'u-gm',display_name:'GM Nix'},{id:'u-p1',display_name:'Player One'}]};
const db=()=>JSON.parse(localStorage.getItem(K)||JSON.stringify(blank));
const put=d=>localStorage.setItem(K,JSON.stringify(d));
const clone=o=>JSON.parse(JSON.stringify(o));
const uuid=()=>crypto.randomUUID();
let session=null;const listeners=[];let subs=[];
window.__login=id=>{session={user:users[id]};sessionStorage.setItem('__u',id);listeners.forEach(f=>f('SIGNED_IN',session))};
const su=sessionStorage.getItem('__u');if(su)session={user:users[su]};
const me=()=>session&&session.user.id;
function emit(table,eventType,row,local){
  const ev={table,eventType,new:row,old:{id:row&&row.id}};
  if(local)deliver(ev);
  localStorage.setItem('__mockev',JSON.stringify({ev,n:Math.random()}));
}
function deliver(ev){subs.forEach(s=>{if(s.table!==ev.table)return;if(s.event!=='*'&&s.event!==ev.eventType)return;
  if(s.filter&&ev.eventType!=='DELETE'){const [c,v]=s.filter.split('=eq.');if(!ev.new||String(ev.new[c])!==v)return}
  setTimeout(()=>s.cb({eventType:ev.eventType,new:ev.new,old:ev.old}),20)})}
addEventListener('storage',e=>{if(e.key==='__mockev'&&e.newValue){deliver(JSON.parse(e.newValue).ev)}});
function keepGm(old,row){if(old&&((old.data||{}).gmrev||0)>((row.data||{}).gmrev||0)){row.data={...row.data,fp:old.data.fp,stress:old.data.stress,cq:old.data.cq,gmrev:old.data.gmrev}}return row}
function qb(table){
  const st={op:'select',f:[],cols:'*',single:false,maybe:false,payload:null,ret:false,ord:[],lim:0};
  const api={select(c){if(st.op==='select')st.cols=c||'*';else st.ret=true;return api},eq(c,v){st.f.push(r=>r[c]===v);return api},in(c,vs){st.f.push(r=>vs.includes(r[c]));return api},
    order(c,o){st.ord.push([c,!(o&&o.ascending===false)]);return api},limit(n){st.lim=n;return api},single(){st.single=true;return api},maybeSingle(){st.maybe=true;return api},
    insert(p){st.op='insert';st.payload=p;return api},update(p){st.op='update';st.payload=p;return api},upsert(p){st.op='upsert';st.payload=p;return api},delete(){st.op='delete';return api},
    then(a,b){return exec().then(a,b)}};
  async function exec(){
    await new Promise(r=>setTimeout(r,15));
    const d=db();let rows=d[table]||(d[table]=[]);const pk=table==='gm_state'?'campaign_id':'id';
    if(st.op==='select'){
      let out=rows.filter(r=>st.f.every(f=>f(r))).map(clone);
      for(const[c,asc]of st.ord.slice().reverse())out.sort((x,y)=>(x[c]>y[c]?1:x[c]<y[c]?-1:0)*(asc?1:-1));
      if(st.lim)out=out.slice(0,st.lim);
      if(table==='campaign_members'&&/campaign:campaigns/.test(st.cols))out=out.map(m=>({...m,campaign:clone(d.campaigns.find(c=>c.id===m.campaign_id)||null)}));
      if(st.single||st.maybe)return{data:out[0]||null,error:st.single&&!out[0]?{message:'none'}:null};
      return{data:out,error:null};
    }
    if(st.op==='insert'){const list=[].concat(st.payload).map(p=>({id:uuid(),created_at:new Date().toISOString(),...clone(p)}));rows.push(...list);put(d);list.forEach(r=>emit(table,'INSERT',r,true));return{data:st.single?list[0]:list,error:null}}
    if(st.op==='upsert'){const list=[].concat(st.payload);for(const p of list){const i=rows.findIndex(r=>r[pk]===p[pk]);let row=clone(p);if(table==='characters')row=keepGm(i>=0?rows[i]:null,row);if(i<0)rows.push(row);else rows[i]=row;put(d);emit(table,i<0?'INSERT':'UPDATE',row,true)}return{data:null,error:null}}
    if(st.op==='update'){const hit=rows.filter(r=>st.f.every(f=>f(r)));hit.forEach(r=>Object.assign(r,clone(st.payload)));put(d);hit.forEach(r=>emit(table,'UPDATE',r,true));return{data:null,error:null}}
    if(st.op==='delete'){const gone=rows.filter(r=>st.f.every(f=>f(r)));d[table]=rows.filter(r=>!gone.includes(r));
      if(table==='campaigns'){const ids=gone.map(c=>c.id);['campaign_members','scene_aspects','campaign_events','gm_state'].forEach(t=>d[t]=d[t].filter(r=>!ids.includes(r.campaign_id)));d.characters.forEach(r=>{if(ids.includes(r.campaign_id))r.campaign_id=null})}
      put(d);gone.forEach(r=>emit(table,'DELETE',r,true));return{data:null,error:null}}
  }
  return api;
}
async function rpc(name,a){
  await new Promise(r=>setTimeout(r,15));const d=db();
  if(name==='create_campaign'){const c={id:uuid(),name:a.p_name,code:'C'+Math.random().toString(36).slice(2,7).toUpperCase(),gm_id:me(),scene_name:''};d.campaigns.push(c);d.campaign_members.push({campaign_id:c.id,user_id:me(),role:'gm'});put(d);return{data:{...c,role:'gm'},error:null}}
  if(name==='join_campaign'){const c=d.campaigns.find(x=>x.code===a.p_code.trim().toUpperCase());if(!c)return{data:null,error:{message:'No campaign uses that code'}};if(!d.campaign_members.some(m=>m.campaign_id===c.id&&m.user_id===me()))d.campaign_members.push({campaign_id:c.id,user_id:me(),role:'player'});put(d);emit('campaign_members','INSERT',{campaign_id:c.id,user_id:me()},true);return{data:{id:c.id,name:c.name,code:c.code},error:null}}
  if(name==='gm_set_play'){const r=d.characters.find(x=>x.id===a.p_char);if(!r)return{data:null,error:{message:'no'}};const c=d.campaigns.find(x=>x.id===r.campaign_id);if(!c||c.gm_id!==me())return{data:null,error:{message:'That character isn\'t in a campaign you run'}};
    const p=a.p_patch,v={};if('fp'in p)v.fp=Math.max(0,p.fp|0);if(p.stress)v.stress=p.stress;if(p.cq)v.cq=p.cq;r.data={...r.data,...clone(v),gmrev:(r.data.gmrev||0)+1};r.updated_at=new Date().toISOString();put(d);emit('characters','UPDATE',r,true);return{data:clone(r.data),error:null}}
  if(name==='leave_campaign'){d.campaign_members=d.campaign_members.filter(m=>!(m.campaign_id===a.p_campaign&&m.user_id===me()));put(d);return{data:null,error:null}}
  return{data:null,error:null};
}
window.supabase={createClient(){return{
  auth:{onAuthStateChange(cb){listeners.push(cb);setTimeout(()=>cb('INITIAL_SESSION',session),10);return{data:{subscription:{unsubscribe(){}}}}},
    signInWithOAuth(o){window.__oauth=o;return Promise.resolve({error:null})},
    signOut(){session=null;sessionStorage.removeItem('__u');listeners.forEach(f=>f('SIGNED_OUT',null));return Promise.resolve({error:null})}},
  from:qb,rpc,
  channel(name){const mine=[];const ch={on(type,o,cb){mine.push({table:o.table,event:o.event,filter:o.filter,cb});return ch},subscribe(cb){subs.push(...mine);ch._m=mine;cb&&setTimeout(()=>cb('SUBSCRIBED'),10);return ch}};return ch},
  removeChannel(ch){subs=subs.filter(s=>!(ch._m||[]).includes(s))}
}}};
})();
