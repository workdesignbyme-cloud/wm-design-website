/* Organization workspace. This file is embedded as an inline script, immediately after orgModules. */
const moduleStore='emy_org_modules_v1';
let activeModule=null,orgMode='checking',orgBusy=false,orgRows=[],orgPending=null,orgLocalError=false,orgMessage='';
function readLocalModules(){
  try{
    const raw=localStorage.getItem(moduleStore);
    const data=JSON.parse(raw||'{}');
    if(!data||typeof data!=='object'||Array.isArray(data))throw Error('Invalid local storage');
    orgLocalError=false;
    return data;
  }catch{orgLocalError=true;return {}}
}
function writeLocalModules(data){
  if(orgLocalError)throw Error('อ่านข้อมูลเดิมในอุปกรณ์ไม่ได้ ระบบจะไม่เขียนทับ');
  localStorage.setItem(moduleStore,JSON.stringify(data));
}
function localRecords(){
  const data=readLocalModules(),records=[];
  for(const m of orgModules){
    if(Array.isArray(data[m.id]))for(const item of data[m.id])records.push({...item,module:m.id});
  }
  return records
}
function orgRecords(module){
  const records=orgMode==='local'?localRecords():orgRows;
  return records.filter(x=>x.module===module)
}
function orgWritable(){return !orgBusy&&(orgMode==='shared'||(orgMode==='local'&&!orgLocalError))}
function renderOrgStatus(){
  const local=localRecords();
  const label={checking:'กำลังตรวจสอบฐานข้อมูล...',local:'โหมดอุปกรณ์นี้เท่านั้น · ยังไม่ซิงก์กับทีม',shared:'เชื่อมต่อฐานข้อมูลกลางแล้ว · ทุกคนที่ใช้รหัสเข้าสู่ระบบนี้เห็นชุดข้อมูลเดียวกัน','shared-error':'ติดต่อฐานข้อมูลกลางไม่ได้ · ห้ามบันทึกหรือแก้ไขจนกว่าจะเชื่อมต่อได้',error:'ตรวจสอบการเชื่อมต่อไม่ได้ · ห้ามแก้ไขข้อมูลเดิม'};
  $('orgStorageStatus').textContent=(label[orgMode]||label.error)+(orgMessage?' · '+orgMessage:'')+(orgLocalError?' · ไม่สามารถอ่านข้อมูลเดิมของเครื่องนี้ได้':'');
  $('orgRefresh').disabled=orgBusy;
  $('orgImport').hidden=!(orgMode==='shared'&&!orgLocalError&&local.length);
  $('orgImport').disabled=orgBusy;
  $('orgImport').textContent='นำข้อมูลเดิมจากเครื่องนี้เข้า ('+local.length+')';
  $('orgBackup').hidden=!(local.length||orgLocalError);
  const save=$('moduleForm').querySelector('button[type=submit]');
  if(save)save.disabled=!orgWritable();
  for(const del of $('moduleRecords').querySelectorAll('button'))del.disabled=!orgWritable()
}
function moduleCount(id){
  return orgMode==='checking'||orgMode==='error'||orgMode==='shared-error'?'—':orgRecords(id).length
}
function syncModuleSelection(){
  for(const b of $('moduleGrid').children){
    const selected=b.dataset.module===activeModule;
    b.classList.toggle('active',selected);
    b.setAttribute('aria-expanded',String(selected))
  }
  const m=orgModules.find(x=>x.id===activeModule);
  $('moduleInfo').textContent=m?m.desc+' · '+moduleCount(m.id)+' รายการ':''
}
function renderModuleGrid(){
  const grid=$('moduleGrid');
  if(!grid.children.length)for(const m of orgModules){
    const b=document.createElement('button');b.type='button';b.className='module-card';
    b.dataset.module=m.id;
    b.setAttribute('aria-label',m.name);b.setAttribute('aria-controls','moduleWorkspace');b.title=m.name;
    const icon=document.createElement('span');icon.className='mi';icon.textContent=m.icon;icon.setAttribute('aria-hidden','true');
    b.append(icon);b.addEventListener('click',()=>openModule(m.id));grid.append(b)
  }
  syncModuleSelection()
}
function renderModuleRecords(){
  const box=$('moduleRecords'),module=activeModule,items=orgRecords(module);box.replaceChildren();
  if(!items.length){
    const empty=document.createElement('div');empty.className='module-empty';
    empty.textContent=orgMode==='checking'?'กำลังตรวจสอบข้อมูล':orgMode==='error'||orgMode==='shared-error'?'ยังอ่านข้อมูลปัจจุบันไม่ได้':'ยังไม่มีรายการที่บันทึก';
    box.append(empty);renderOrgStatus();return
  }
  for(const item of [...items].reverse()){
    const card=document.createElement('div'),content=document.createElement('div');card.className='module-record';
    const title=document.createElement('b');title.textContent=item.title||'รายการ';
    const p=document.createElement('p');p.textContent=(Array.isArray(item.lines)?item.lines:[]).join(' · ')+'\nบันทึกเมื่อ '+new Date(item.created).toLocaleString('th-TH');
    content.append(title,p);
    const del=document.createElement('button');del.type='button';del.textContent='ลบ';del.disabled=!orgWritable();
    del.addEventListener('click',()=>removeOrgRecord(module,item.id));card.append(content,del);box.append(card)
  }
  renderOrgStatus()
}
function openModule(id){
  const m=orgModules.find(x=>x.id===id);if(!m)return;
  if(activeModule===id){$('moduleWorkspace').scrollIntoView({block:'nearest',behavior:'auto'});return}
  activeModule=id;orgPending=null;$('moduleTitle').textContent=m.icon+' '+m.name;$('moduleWorkspace').classList.add('open');syncModuleSelection();
  const form=$('moduleForm');form.replaceChildren();
  for(const [name,type,opts] of m.fields){
    const lab=document.createElement('label');lab.textContent=name;let el;
    if(type==='textarea')el=document.createElement('textarea');
    else if(type==='select'){el=document.createElement('select');for(const val of opts.split(',')){const o=document.createElement('option');o.value=val;o.textContent=val;el.append(o)}}
    else{el=document.createElement('input');el.type=type}
    el.name=name;el.maxLength=type==='textarea'?2800:950;
    if(type==='textarea'||name==='รายละเอียด'||name==='หมายเหตุ'||name==='บันทึก'||name.includes('Caption')||name.includes('เนื้อหา'))lab.classList.add('wide');
    lab.append(el);form.append(lab)
  }
  const save=document.createElement('button');save.type='submit';save.textContent='＋ บันทึกรายการ';form.append(save);renderModuleRecords();
  // A compact icon opens the selected module directly below the grid.
  $('moduleWorkspace').scrollIntoView({block:'nearest',behavior:'auto'})
}
function rerenderOrg(){
  renderModuleGrid();
  if(activeModule)renderModuleRecords();
  renderOrgStatus()
}
async function fetchOrgRows(){
  const result=await api('/api/org/records');
  if(!Array.isArray(result.records))throw Error('ข้อมูลตอบกลับไม่ถูกต้อง');
  orgRows=result.records;orgMode='shared'
}
async function refreshOrg(showMessage=false){
  if(orgBusy)return;
  orgBusy=true;renderOrgStatus();
  try{
    const config=await api('/api/org/config');
    if(config.mode==='shared'){
      orgMode='shared';await fetchOrgRows();
      orgMessage=showMessage?'อัปเดตข้อมูลล่าสุดแล้ว':''
    }else if(config.mode==='local'){
      orgMode='local';orgMessage='';
      readLocalModules()
    }else throw Error('Unknown storage mode')
  }catch(error){
    orgMode=orgMode==='shared'||orgMode==='shared-error'?'shared-error':'error';
    orgMessage='ให้กดตรวจสอบอีกครั้ง'
  }finally{orgBusy=false;rerenderOrg()}
}
function newRecordId(){return globalThis.crypto?.randomUUID?.()||String(Date.now())+'_'+Math.random().toString(36).slice(2)}
function mergeRemoteRecord(record){
  orgRows=orgRows.filter(x=>x.module!==record.module||x.id!==record.id);
  orgRows.push(record)
}
$('moduleForm').addEventListener('submit',async e=>{
  e.preventDefault();if(!activeModule||!orgWritable())return;
  const module=activeModule,m=orgModules.find(x=>x.id===module),form=e.currentTarget,fd=new FormData(form);
  const vals=m.fields.map(([name])=>[name,String(fd.get(name)||'').trim()]).filter(x=>x[1]);
  if(!vals.length){alert('กรุณากรอกข้อมูลอย่างน้อยหนึ่งช่อง');return}
  const draft={module,title:vals[0][1],lines:vals.map(([k,v])=>k+': '+v)};
  const key=JSON.stringify(draft);
  if(!orgPending||orgPending.key!==key)orgPending={key,record:{...draft,id:newRecordId(),created:new Date().toISOString()}};
  const record=orgPending.record;
  orgBusy=true;renderOrgStatus();
  try{
    if(orgMode==='shared'){
      const response=await api('/api/org/records','POST',record);
      if(!response.record)throw Error('ยังไม่ได้รับผลยืนยันการบันทึก');
      mergeRemoteRecord(response.record)
    }else{
      const data=readLocalModules();
      data[module]=Array.isArray(data[module])?data[module]:[];
      const {module:_module,...local}=record;
      if(!data[module].some(x=>x.id===record.id))data[module].push(local);
      writeLocalModules(data)
    }
    orgPending=null;
    if(activeModule===module)form.reset();
    orgMessage='บันทึกสำเร็จ'
  }catch(error){
    // Keep the form and request id so an uncertain network retry cannot duplicate a record.
    orgMessage=error.message||'ยังไม่ได้ยืนยันการบันทึก กรุณาลองอีกครั้ง';
    alert(orgMessage)
  }finally{orgBusy=false;rerenderOrg()}
});
async function removeOrgRecord(module,id){
  if(!orgWritable()||!confirm('ยืนยันลบรายการนี้?'))return;
  orgBusy=true;renderOrgStatus();
  try{
    if(orgMode==='shared'){
      await api('/api/org/delete','POST',{module,id});
      orgRows=orgRows.filter(x=>x.module!==module||x.id!==id)
    }else{
      const data=readLocalModules();data[module]=(data[module]||[]).filter(x=>x.id!==id);writeLocalModules(data)
    }
    orgMessage='ลบรายการแล้ว'
  }catch(error){orgMessage=error.message||'ลบไม่สำเร็จ กรุณาโหลดข้อมูลใหม่';alert(orgMessage)}
  finally{orgBusy=false;rerenderOrg()}
}
$('moduleClose').addEventListener('click',()=>{
  const previous=activeModule;
  $('moduleWorkspace').classList.remove('open');activeModule=null;orgPending=null;syncModuleSelection();
  const button=[...$('moduleGrid').children].find(b=>b.dataset.module===previous);
  if(button)button.focus({preventScroll:true})
});
$('orgRefresh').addEventListener('click',()=>refreshOrg(true));
$('orgBackup').addEventListener('click',()=>{
  try{
    const raw=localStorage.getItem(moduleStore)||'{}';
    const url=URL.createObjectURL(new Blob([raw],{type:'application/json'}));
    const a=document.createElement('a');a.href=url;a.download='emy-local-backup-'+new Date().toISOString().slice(0,10)+'.json';a.click();setTimeout(()=>URL.revokeObjectURL(url),1000)
  }catch{alert('ไม่สามารถดาวน์โหลดสำรองข้อมูลได้')}
});
$('orgImport').addEventListener('click',async()=>{
  if(orgMode!=='shared'||orgBusy)return;
  const records=localRecords();
  if(!records.length||orgLocalError)return;
  if(!confirm('นำ '+records.length+' รายการจากอุปกรณ์นี้ไปเก็บในฐานข้อมูลกลาง? ผู้ที่ใช้รหัสเข้าสู่ระบบเดียวกันจะอ่านข้อมูลเหล่านี้ได้ ข้อมูลเดิมในเครื่องจะไม่ถูกลบ และรายการเดิมจะไม่ถูกเขียนทับ'))return;
  orgBusy=true;renderOrgStatus();
  let added=0,duplicates=0,conflicts=0;
  try{
    // Respect the existing 64 KiB JSON body limit; UTF-8 Thai text uses multiple bytes.
    const chunks=[];let chunk=[];
    for(const record of records){
      const candidate=[...chunk,record];
      if(chunk.length&&(candidate.length>100||new TextEncoder().encode(JSON.stringify({records:candidate})).length>48000)){
        chunks.push(chunk);chunk=[]
      }
      if(new TextEncoder().encode(JSON.stringify({records:[record]})).length>48000)throw Error('มีรายการเดิมขนาดใหญ่เกินกว่าจะนำเข้าได้ ข้อมูลเดิมยังคงอยู่');
      chunk.push(record)
    }
    if(chunk.length)chunks.push(chunk);
    for(const batch of chunks){
      const result=await api('/api/org/import','POST',{records:batch});
      for(const entry of result.results||[]){
        if(entry.status==='inserted')added++;
        else if(entry.status==='duplicate')duplicates++;
        else conflicts++
      }
    }
    await fetchOrgRows();
    orgMessage='นำเข้า '+added+' รายการ · มีอยู่แล้ว '+duplicates+' · ข้ามรายการชนกัน/เคยลบ '+conflicts+' · สำรองเดิมยังอยู่ในเครื่อง';
    alert(orgMessage)
  }catch(error){
    orgMessage='นำเข้าสำเร็จบางส่วน '+added+' รายการ · '+(error.message||'ตรวจสอบระบบแล้วลองใหม่')+' · ข้อมูลเดิมไม่ถูกลบ';
    alert(orgMessage);try{await fetchOrgRows()}catch{}
  }finally{orgBusy=false;rerenderOrg()}
});
renderModuleGrid();renderOrgStatus();
// Poll only after login and while visible; the explicit refresh button is available too.
setInterval(()=>{if(!document.hidden&&!$('dash').classList.contains('hide')&&orgMode==='shared')refreshOrg(false)},30000);
