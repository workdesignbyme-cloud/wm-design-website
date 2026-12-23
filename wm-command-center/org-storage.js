'use strict';

// Organization records are intentionally independent of LINE relay events and
// existing Sheets, Billing and ExpenseBot data. No destructive migration.
const MODULES=new Set(['overview','attendance','tasks','projects','calendar','hr','approvals','recruitment','crm','content','handbook']);
const MAX_RECORDS=5000, MAX_IMPORT=100;
class StorageError extends Error{
  constructor(status,message){super(message);this.status=status}
}
function validateRecord(value){
  if(!value||typeof value!=='object'||Array.isArray(value))throw new StorageError(400,'ข้อมูลรายการไม่ถูกต้อง');
  const {module,id,title,lines,created}=value;
  if(!MODULES.has(module)||typeof id!=='string'||!/^[A-Za-z0-9_-]{1,120}$/.test(id)||
     typeof title!=='string'||!title.trim()||title.length>1000||
     !Array.isArray(lines)||!lines.length||lines.length>20||lines.some(x=>typeof x!=='string'||x.length>3000)||
     typeof created!=='string'||!Number.isFinite(Date.parse(created))){
    throw new StorageError(400,'ข้อมูลรายการไม่ครบหรือมีรูปแบบไม่ถูกต้อง');
  }
  return {module,id,title,lines,created:new Date(created).toISOString()}
}
function validateKey(body){
  if(!body||!MODULES.has(body.module)||typeof body.id!=='string'||!/^[A-Za-z0-9_-]{1,120}$/.test(body.id)){
    throw new StorageError(400,'ไม่พบเลขรายการที่ถูกต้อง')
  }
  return {module:body.module,id:body.id}
}
function fromRow(row){
  return {module:row.module,id:row.id,title:row.payload.title,lines:row.payload.lines,created:new Date(row.created_at).toISOString()}
}
function sameRecord(row,record){
  return row&&row.payload.title===record.title&&JSON.stringify(row.payload.lines)===JSON.stringify(record.lines)&&new Date(row.created_at).toISOString()===record.created;
}
function createOrgStore(pool){
  let ready;
  async function ensure(){
    if(!ready){
      ready=(async()=>{
        await pool.query(`CREATE TABLE IF NOT EXISTS emy_org_records (
          module text NOT NULL,
          id text NOT NULL,
          payload jsonb NOT NULL,
          created_at timestamptz NOT NULL,
          deleted_at timestamptz,
          PRIMARY KEY(module,id)
        )`);
        await pool.query('CREATE INDEX IF NOT EXISTS emy_org_records_active_idx ON emy_org_records (module,created_at) WHERE deleted_at IS NULL');
      })().catch(error=>{ready=undefined;throw error});
    }
    return ready
  }
  async function insert(db,record){
    const result=await db.query(
      'INSERT INTO emy_org_records(module,id,payload,created_at) VALUES ($1,$2,$3::jsonb,$4::timestamptz) ON CONFLICT(module,id) DO NOTHING RETURNING module,id,payload,created_at',
      [record.module,record.id,JSON.stringify({title:record.title,lines:record.lines}),record.created]
    );
    if(result.rows.length)return {status:'inserted',record:fromRow(result.rows[0])};
    const found=await db.query('SELECT module,id,payload,created_at,deleted_at FROM emy_org_records WHERE module=$1 AND id=$2',[record.module,record.id]);
    const row=found.rows[0];
    // A tombstone prevents stale browser migration from recreating deleted records.
    if(row?.deleted_at)return {status:'deleted'};
    if(sameRecord(row,record))return {status:'duplicate',record:fromRow(row)};
    return {status:'conflict'}
  }
  return {
    async list(){
      await ensure();
      const rs=await pool.query('SELECT module,id,payload,created_at FROM emy_org_records WHERE deleted_at IS NULL ORDER BY created_at,id LIMIT $1',[MAX_RECORDS+1]);
      if(rs.rows.length>MAX_RECORDS)throw new StorageError(409,'มีข้อมูลมากกว่าที่หน้าจอรองรับ กรุณาติดต่อผู้ดูแลก่อนแก้ไข');
      return rs.rows.map(fromRow)
    },
    async add(body){
      const record=validateRecord(body);await ensure();
      const result=await insert(pool,record);
      if(result.status==='conflict'||result.status==='deleted')throw new StorageError(409,'เลขรายการนี้มีอยู่แล้วหรือลบไปแล้ว กรุณาโหลดข้อมูลใหม่');
      return result
    },
    async remove(body){
      const {module,id}=validateKey(body);await ensure();
      // Soft deletion makes retries safe and preserves a recovery trail.
      await pool.query('UPDATE emy_org_records SET deleted_at=COALESCE(deleted_at,NOW()) WHERE module=$1 AND id=$2',[module,id]);
      return {ok:true}
    },
    async import(body){
      if(!body||!Array.isArray(body.records)||!body.records.length||body.records.length>MAX_IMPORT)throw new StorageError(400,'ส่งรายการนำเข้าได้ครั้งละ 1–100 รายการ');
      const records=body.records.map(validateRecord);await ensure();
      const db=await pool.connect();
      try{
        await db.query('BEGIN');
        const results=[];
        for(const record of records){const item=await insert(db,record);results.push({module:record.module,id:record.id,status:item.status})}
        await db.query('COMMIT');
        return {results}
      }catch(error){await db.query('ROLLBACK').catch(()=>{});throw error}
      finally{db.release()}
    }
  }
}
function configuredStore(env=process.env){
  const url=String(env.DATABASE_URL||'').trim();
  if(!url)return null;
  // Never report connection details or credentials in the UI/logs.
  const {Pool}=require('pg');
  return createOrgStore(new Pool({connectionString:url,max:3,connectionTimeoutMillis:7000,idleTimeoutMillis:10000,statement_timeout:12000,query_timeout:15000}))
}
function createOrgRouter(store){
  return async function route({path,method,read}){
    if(path==='/api/org/config'&&method==='GET')return {status:200,data:{mode:store?'shared':'local'}};
    if(!store)return {status:503,data:{error:'ยังไม่ได้ตั้งค่าฐานข้อมูลกลาง'}};
    try{
      if(path==='/api/org/records'&&method==='GET')return {status:200,data:{records:await store.list()}};
      if(path==='/api/org/records'&&method==='POST')return {status:200,data:await store.add(await read())};
      if(path==='/api/org/delete'&&method==='POST')return {status:200,data:await store.remove(await read())};
      if(path==='/api/org/import'&&method==='POST')return {status:200,data:await store.import(await read())};
      return {status:404,data:{error:'ไม่พบคำสั่ง'}};
    }catch(error){
      if(error instanceof StorageError)return {status:error.status,data:{error:error.message}};
      // Do not log a raw PostgreSQL error; detail can contain customer data.
      console.warn('Shared organization storage temporarily unavailable');
      return {status:503,data:{error:'ติดต่อฐานข้อมูลกลางไม่ได้ ข้อมูลเดิมยังคงอยู่ กรุณาลองใหม่'}};
    }
  }
}
module.exports={createOrgStore,configuredStore,createOrgRouter,validateRecord,StorageError,MAX_IMPORT};
