'use strict';
const test=require('node:test'),assert=require('node:assert/strict'),vm=require('node:vm');
const {spawn}=require('node:child_process');
const {mkdtemp,rm}=require('node:fs/promises');
const {tmpdir}=require('node:os');
const path=require('node:path'),net=require('node:net');
async function start({shared=false,dbdir}={}){
  const port=await new Promise((res,rej)=>{const x=net.createServer();x.once('error',rej);x.listen(0,'127.0.0.1',()=>{const p=x.address().port;x.close(()=>res(p))})});
  const cwd=path.join(__dirname,'..');
  const args=shared?['--require',path.join(__dirname,'pglite-pool.cjs'),'server.js']:['server.js'];
  const child=spawn(process.execPath,args,{cwd,env:{...process.env,DATABASE_URL:shared?'postgresql://fake:fake@localhost/test':'',DASHBOARD_PASSWORD:'test-password-only-123456',PORT:String(port),VAPID_PUBLIC_KEY:'',VAPID_PRIVATE_KEY:'',LINE_CHANNEL_SECRET:'',WM_RELAY_SECRET:'',TEST_PGLITE_DIR:dbdir||'memory://'},stdio:['ignore','pipe','pipe']});
  await new Promise((res,rej)=>{let logs='';const t=setTimeout(()=>{child.kill();rej(Error('Server timeout '+logs))},12000);child.stdout.on('data',b=>{logs+=b;if(logs.includes('Command Center on')){clearTimeout(t);res()}});child.stderr.on('data',b=>logs+=b);child.once('exit',code=>{clearTimeout(t);rej(Error('Exited '+code+' '+logs))})});
  return {origin:'http://127.0.0.1:'+port,close:async()=>{child.kill();await new Promise(r=>child.once('exit',r))}}
}
async function login(origin){
  const r=await fetch(origin+'/api/login',{method:'POST',headers:{'content-type':'application/json'},body:JSON.stringify({password:'test-password-only-123456'})});assert.equal(r.status,200);return r.headers.get('set-cookie').split(';')[0]
}
async function request(origin,cookie,endpoint,body,originHeader){
 const headers={'content-type':'application/json'};if(cookie)headers.cookie=cookie;if(originHeader)headers.origin=originHeader;
 const r=await fetch(origin+endpoint,{method:body===undefined?'GET':'POST',headers,body:body===undefined?undefined:JSON.stringify(body)});
 return {status:r.status,data:await r.json()}
}
test('existing server remains functional without database; rendered JavaScript parses and routes stay protected',async()=>{
  const server=await start();try{
    const h=await (await fetch(server.origin+'/')).text(),js=[...h.matchAll(/<script>([\s\S]*?)<\/script>/g)];
    assert.equal(js.length,1);assert.doesNotThrow(()=>new vm.Script(js[0][1]));
    assert.match(h,/orgStorageStatus/);assert.match(h,/load\(\)/);
    assert.equal((await request(server.origin,null,'/api/org/config')).status,401);
    const cookie=await login(server.origin);
    assert.deepEqual((await request(server.origin,cookie,'/api/org/config')).data,{mode:'local'});
    assert.equal((await request(server.origin,cookie,'/api/org/records')).status,503);
    assert.equal((await request(server.origin,cookie,'/api/state')).status,200);
    assert.equal((await request(server.origin,cookie,'/api/push/config')).status,200);
    assert.equal((await request(server.origin,cookie,'/api/org/delete',{module:'tasks',id:'x'},'https://evil.test')).status,403)
  }finally{await server.close()}
});
test('two authenticated HTTP clients see same records; import idempotence, deletion, persistence across server restart',async()=>{
 const dir=await mkdtemp(path.join(tmpdir(),'emy-pg-test-'));
 let server=await start({shared:true,dbdir:dir});
 const record={module:'tasks',id:'stable-record-1',title:'งานทดสอบ',lines:['ผู้รับผิดชอบ: ทดสอบ'],created:'2026-12-23T03:00:00.000Z'};
 try{
  let a=await login(server.origin),b=await login(server.origin);
  assert.equal((await request(server.origin,null,'/api/org/records')).status,401);
  assert.deepEqual((await request(server.origin,a,'/api/org/config')).data,{mode:'shared'});
  assert.equal((await request(server.origin,a,'/api/org/records',record)).data.status,'inserted');
  assert.deepEqual((await request(server.origin,b,'/api/org/records')).data.records,[record]);
  assert.equal((await request(server.origin,a,'/api/org/records',record)).data.status,'duplicate');
  const second={...record,id:'stable-record-2'};
  assert.equal((await request(server.origin,b,'/api/org/import',{records:[record,second]})).data.results[1].status,'inserted');
  assert.equal((await request(server.origin,b,'/api/org/delete',{module:'tasks',id:second.id})).status,200);
  assert.equal((await request(server.origin,a,'/api/org/import',{records:[second]})).data.results[0].status,'deleted');
  assert.deepEqual((await request(server.origin,a,'/api/org/records')).data.records,[record]);
  await server.close();server=null;
  server=await start({shared:true,dbdir:dir});a=await login(server.origin);
  assert.deepEqual((await request(server.origin,a,'/api/org/records')).data.records,[record]);
 }finally{if(server)await server.close();await rm(dir,{recursive:true,force:true})}
});
