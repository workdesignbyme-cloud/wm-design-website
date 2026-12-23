'use strict';
const test=require('node:test'),assert=require('node:assert/strict');
const {PGlite}=require('@electric-sql/pglite');
const {createOrgStore,createOrgRouter,validateRecord}=require('../org-storage');
const createRecord=(id,module='tasks')=>({id,module,title:'งานผลิตป้าย',lines:['สถานะ: รอทำ','รายละเอียด: ขนาด 2 × 1 เมตร'],created:'2026-12-23T03:00:00.000Z'});
test('real PostgreSQL schema: eleven modules, independent IDs, dedupe, non-destructive migration',async()=>{
  const engine=new PGlite();const pool={query:(q,p)=>engine.query(q,p||[]),connect:async()=>({query:(q,p)=>engine.query(q,p||[]),release(){}})};
  const store=createOrgStore(pool);
  try{
    assert.deepEqual(await store.list(),[]);
    const mods=['overview','attendance','tasks','projects','calendar','hr','approvals','recruitment','crm','content','handbook'];
    for(const m of mods)assert.equal((await store.add(createRecord('same_id',m))).status,'inserted');
    assert.equal((await store.list()).length,11);
    assert.equal((await store.add(createRecord('same_id'))).status,'duplicate');
    await assert.rejects(store.add({...createRecord('same_id'),title:'ไม่เขียนทับ'}),{status:409});
    assert.equal((await store.list()).find(x=>x.module==='tasks').title,'งานผลิตป้าย');
    assert.deepEqual((await store.import({records:[createRecord('new1'),createRecord('same_id'),{...createRecord('same_id','hr'),title:'ต่างกัน'}]})).results.map(x=>x.status),['inserted','duplicate','conflict']);
    await store.remove({module:'tasks',id:'new1'});
    await store.remove({module:'tasks',id:'new1'});
    assert.equal((await store.import({records:[createRecord('new1')]})).results[0].status,'deleted');
    assert.equal((await store.list()).length,11);
    await assert.rejects(store.add(createRecord('new1')),{status:409});
    await assert.rejects(store.import({records:[createRecord('valid_but_not_inserted'),createRecord('bad','unknown')]}),{status:400});
    assert.equal((await store.list()).some(x=>x.id==='valid_but_not_inserted'),false);
    const deleted=await engine.query("SELECT deleted_at FROM emy_org_records WHERE module='tasks' AND id='new1'");
    assert.ok(deleted.rows[0].deleted_at)
  }finally{await engine.close()}
});
test('invalid inputs and database outage fail closed without leaking connection details',async()=>{
  assert.throws(()=>validateRecord(createRecord('x','invalid')),{status:400});
  assert.throws(()=>validateRecord({...createRecord('x'),id:'x; DROP TABLE users'}),{status:400});
  assert.throws(()=>validateRecord({...createRecord('x'),created:'not-a-date'}),{status:400});
  const off=createOrgRouter(null);
  assert.deepEqual(await off({path:'/api/org/config',method:'GET'}),{status:200,data:{mode:'local'}});
  assert.equal((await off({path:'/api/org/records',method:'GET'})).status,503);
  const unavailable=createOrgRouter({list:async()=>{throw Error('super-secret-connection-details')}});
  const result=await unavailable({path:'/api/org/records',method:'GET'});
  assert.equal(result.status,503);assert.ok(!JSON.stringify(result).includes('super-secret'));
});
