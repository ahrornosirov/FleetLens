'use strict';
const $ = selector => document.querySelector(selector);
const photo = $('main').dataset.photo;
const form = $('#form');
const queue = $('#queue');
const viewer = $('#viewer');
const image = new Image();
let record, marking = false, damageRegion = null, start = null, dirty = false;

function paint() {
  viewer.width = image.naturalWidth;
  viewer.height = image.naturalHeight;
  const ctx = viewer.getContext('2d');
  ctx.drawImage(image,0,0);
  ctx.lineWidth = Math.max(2,viewer.width / 320);
  ctx.font = 'bold ' + Math.max(18,viewer.width / 38) + 'px system-ui';
  record.regions.forEach((r,i) => {
    const [x,y,x2,y2] = r.box;
    ctx.strokeStyle = '#60e4ff';
    ctx.strokeRect(x,y,x2-x,y2-y);
    ctx.fillStyle = '#142a45';
    const size = Math.max(24,viewer.width/27);
    ctx.fillRect(x,y,size*1.4,size);
    ctx.fillStyle = 'white';ctx.fillText(String(i+1),x+3,y+size*.8);
    ctx.strokeStyle = '#ffc244';
    for (const {box:[left,top,right,bottom]} of r.damage_boxes || []) {
      ctx.strokeRect(left,top,right-left,bottom-top);
    }
  });
  if (start) {
    ctx.fillStyle='#ffc244';ctx.beginPath();ctx.arc(...start,Math.max(5,viewer.width/120),0,Math.PI*2);ctx.fill();
  }
}
function renderRegions() {
  const list = $('#regions');
  list.replaceChildren();
  if (!record.regions.length) list.textContent='No suggested crops. Mark any tires visible in the original.';
  record.regions.forEach((r,i) => {
    const node=$('#region-template').content.firstElementChild.cloneNode(true);
    node.querySelector('h3').textContent='Region '+(i+1);
    const crop=node.querySelector('canvas'),[x,y,x2,y2]=r.box;
    crop.width=Math.min(440,x2-x);crop.height=Math.max(1,Math.round(crop.width*(y2-y)/(x2-x)));
    crop.getContext('2d').drawImage(image,x,y,x2-x,y2-y,0,0,crop.width,crop.height);
    const markDamage = node.querySelector('.mark-damage');
    for (const el of node.querySelectorAll('[name]')) {
      el.value=r[el.name] || '';
      el.oninput=()=>{
        if (el.name === 'label' && el.value !== 'visible_defect' && r.damage_boxes?.length) {
          el.value = r.label;
          $('#status').textContent = 'Remove the damage boxes before changing the condition.';
          return;
        }
        r[el.name]=el.value;
        markDamage.hidden=r.label!=='visible_defect';
        dirty=true;
      };
    }
    markDamage.hidden=r.label!=='visible_defect';
    markDamage.onclick=()=>{
      if (marking) endMark();
      marking=true;
      damageRegion=r;
      $('#add').textContent='Cancel marking';
      $('#mark-help').textContent='Select opposite corners of the cut or crack inside tire region '+(i+1)+'.';
      viewer.scrollIntoView({block:'nearest'});
    };
    (r.damage_boxes || []).forEach((damage, index)=>{
      const line=document.createElement('div');
      const label=document.createElement('label');
      label.textContent='Damage box '+(index+1)+' event ID, if known';
      const event=document.createElement('input');
      event.maxLength=100;
      event.value=damage.defect_event_id || '';
      event.oninput=()=>{damage.defect_event_id=event.value;dirty=true};
      const remove=document.createElement('button');
      remove.type='button';remove.textContent='Remove damage box '+(index+1);
      remove.onclick=()=>{endMark();r.damage_boxes.splice(index,1);dirty=true;renderRegions();paint()};
      label.append(event);line.append(label,remove);
      node.querySelector('.damage-boxes').append(line);
    });
    if (r.id.startsWith('manual-')) {
      const remove=node.querySelector('.remove');remove.hidden=false;
      remove.onclick=()=>{endMark();record.regions.splice(i,1);dirty=true;renderRegions();paint()};
    }
    list.append(node);
  });
}
function endMark() {
  marking=false;damageRegion=null;start=null;$('#add').textContent='Mark another tire';$('#mark-help').textContent='';paint();
}
$('#add').onclick=()=>{
  if (!record || !image.naturalWidth) return;
  if (marking) return endMark();
  marking=true;$('#add').textContent='Cancel marking';
  $('#mark-help').textContent='Select two opposite corners of the tire on the original photo.';
};
viewer.onclick=e=>{
  if (!marking) return;
  const rect=viewer.getBoundingClientRect();
  const pt=[Math.round((e.clientX-rect.left)*viewer.width/rect.width),Math.round((e.clientY-rect.top)*viewer.height/rect.height)];
  if (!start) {start=pt;paint();return}
  const box=[Math.min(start[0],pt[0]),Math.min(start[1],pt[1]),Math.max(start[0],pt[0]),Math.max(start[1],pt[1])];
  if (box[2]<=box[0] || box[3]<=box[1]) return;
  if (damageRegion) {
    const [left,top,right,bottom]=damageRegion.box;
    if (box[0]<left || box[1]<top || box[2]>right || box[3]>bottom) {
      start=null;
      $('#mark-help').textContent='Keep both corners inside the tire region. Select both corners again.';
      paint();
      return;
    }
    (damageRegion.damage_boxes ??= []).push({box,defect_event_id:''});
  } else {
    record.regions.push({id:'manual-'+crypto.randomUUID(),box,label:'pending'});
  }
  dirty=true;endMark();renderRegions();
};
form.oninput=()=>{dirty=true};
window.addEventListener('beforeunload',e=>{if(dirty){e.preventDefault();e.returnValue=''}});
queue.onchange=()=>{
  if (dirty && !confirm('Leave this photo and discard unsaved edits?')) {queue.value=photo;return}
  dirty=false;location.href='?photo='+encodeURIComponent(queue.value);
};
form.onsubmit=async e=>{
  e.preventDefault();
  if(marking){$('#status').textContent='Finish or cancel the region before saving.';return}
  const advance=e.submitter?.id==='next';
  for(const key of ['truck_id','trailer_id','inspection_id','reviewer','outcome']) record[key]=form.elements[key].value;
  if (advance && record.outcome==='pending') {$('#status').textContent='Choose the original photo outcome to continue, or save a draft.';return}
  $('#fields').disabled=true;
  try {
    const res=await fetch('review/'+photo,{method:'POST',headers:{'Content-Type':'application/json','X-CSRF-Token':$('meta[name=csrf]').content},body:JSON.stringify(record)});
    if (!res.ok) throw Error(new DOMParser().parseFromString(await res.text(),'text/html').querySelector('p')?.textContent || 'Save failed.');
    dirty=false;record.version=(await res.json()).version;
    $('#status').textContent='Saved.';
    if (advance) location.href='./'; else location.href='?photo='+encodeURIComponent(photo);
  } catch(err){$('#status').textContent=err.message;$('#fields').disabled=false}
};
(async()=>{
  try{
    const res=await fetch('review/'+photo);
    if(!res.ok) throw Error('Could not load saved findings.');
    record=await res.json();image.src='image/'+photo;await image.decode();
    for(const key of ['truck_id','trailer_id','inspection_id','reviewer','outcome']) form.elements[key].value=record[key];
    renderRegions();paint();$('#fields').disabled=false;
  }catch(err){$('#status').textContent=err.message}
})();
