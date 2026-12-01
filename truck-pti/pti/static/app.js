'use strict';
const $ = (selector) => document.querySelector(selector);
const csrf = $('meta[name="csrf-token"]').content;
let inspections = [], selected = null, components = {}, query = '';
let checklistProfile, checklistLabel;
let statusFilter = 'all';
const drafts = new Map();
const checksInProgress = new Set();
let tireCheckAvailable = false;
const findingNames = {unreviewed:'Awaiting review', no_visible_issue:'No visible issue observed', possible_defect:'Possible visible defect', recapture:'Another photo required'};
const escapeHTML = (value) => String(value ?? '').replace(/[&<>"']/g, (c) => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
let toastTimer;
function notify(message) { $('#toast').textContent=message; $('#toast').hidden=false; clearTimeout(toastTimer); toastTimer=setTimeout(()=>$('#toast').hidden=true,6500); }
async function api(path, options={}) {
  const headers={'X-CSRF-Token':csrf,...options.headers};
  if(options.body && !(options.body instanceof FormData)) headers['Content-Type']='application/json';
  const response=await fetch(path,{...options,headers});
  const data=await response.json();
  if(!response.ok) throw new Error(data.error || 'Request failed. Please try again.');
  return data;
}
async function refresh() {
  inspections=await api('/api/inspections');
  if(selected && !inspections.some(i=>i.id===selected)) selected=null;
  render();
}
function render() {
  $('#total-stat').textContent=inspections.length;
  $('#pending-stat').textContent=inspections.filter(i=>!i.reviewed).length;
  $('#reviewed-stat').textContent=inspections.filter(i=>i.reviewed).length;
  document.querySelectorAll('[data-filter]').forEach(button => {
    button.setAttribute('aria-pressed', String(button.dataset.filter === statusFilter));
  });
  const filtered = inspections.filter(inspection => {
    const matchesStatus = statusFilter === 'all' || Boolean(inspection.reviewed) === (statusFilter === 'reviewed');
    return matchesStatus && inspection.truck_id.toLowerCase().includes(query);
  });
  if (!filtered.some(item => item.id === selected)) selected = filtered[0]?.id ?? null;
  $('#queue-count').textContent = filtered.length;
  $('#inspection-list').innerHTML = filtered.map(item => {
    const active = item.id === selected;
    return `<button type="button" class="submission" aria-pressed="${active}" data-inspection="${item.id}">
      <div class="submission-top"><strong>${escapeHTML(item.truck_id)}</strong>
      <span class="badge ${item.reviewed ? 'green' : 'amber'}">${item.reviewed ? 'Reviewed' : 'To review'}</span></div>
      <small>${escapeHTML(item.inspection_date)} · ${item.photos.length} photos</small></button>`;
  }).join('') || '<p class="queue-empty">No inspections in this view.</p>';
  renderDetail();
}
function renderDetail() {
  const inspection=inspections.find(i=>i.id===selected);
  const panel=$('#review-panel');
  if(!inspection) {
    const hasRecords = inspections.length > 0;
    panel.innerHTML = `<div class="empty-state">
      <div class="empty-art" aria-hidden="true"><i></i><i></i><i></i></div>
      <h2>${hasRecords ? 'No matching inspections' : 'Create your first inspection'}</h2>
      <p>${hasRecords ? 'Show all inspections to return to the queue.' : 'Add a truck and its pre-trip photos to start the review.'}</p>
      <button class="secondary" id="empty-action">${hasRecords ? 'Show all inspections' : '+ New inspection'}</button>
    </div>`;
    $('#empty-action').onclick = hasRecords ? () => { resetFilters(); render(); } : openNew;
    return;
  }
  panel.innerHTML=`<div class="detail-heading"><div class="eyebrow">Pre-trip inspection · ${escapeHTML(inspection.inspection_date)}</div><div class="detail-title"><h2>${escapeHTML(inspection.truck_id)}</h2><span class="badge ${inspection.reviewed?'green':'amber'}">${inspection.reviewed?'Reviewed':'Awaiting review'}</span></div><a class="export" href="/api/inspections/${inspection.id}/export">Export report ↓</a></div>
  <div class="coverage-label">Component coverage <span>Reviewer assigned</span></div><div class="coverage">${Object.entries(components).map(([key,name])=>`<div class="${inspection.missing_components.includes(key)?'missing':'present'}"><span>${inspection.missing_components.includes(key)?'○':'✓'}</span>${escapeHTML(name)}</div>`).join('')}</div><p class="hint">Coverage is based on saved photo assignments.</p>
  ${checklistPanel(inspection)}
  ${alertPanel(inspection)}
  <label class="upload-zone" for="photo-input"><span class="upload-icon">↑</span><strong>Choose driver photos</strong><span>JPEG, PNG or WebP · up to 12 MB each · 30 photos / 39 MB of files per batch</span><input id="photo-input" type="file" multiple accept="image/jpeg,image/png,image/webp"></label>
  <div class="photo-section-heading"><h3>Photo evidence <span>${inspection.photos.length}</span></h3><span>Quality hints need reviewer verification</span></div>
  <div class="photo-grid">${inspection.photos.map(p=>photoCard(p, inspection.view_checklist)).join('') || '<div class="no-photos">Upload a photo set to begin this review.</div>'}</div>
  <form id="report-form" class="report-form"><h3>Reviewer summary</h3><label for="report-notes">Inspection notes</label><textarea id="report-notes" maxlength="5000" rows="3" placeholder="Record observations, missing views, and follow-up actions…">${escapeHTML(inspection.notes)}</textarea><label class="checkbox"><input id="reviewed" type="checkbox" ${inspection.reviewed?'checked':''}> Review completed — findings and missing coverage checked</label><p class="hint">Assign each photo a component and finding before marking the review complete.</p><button class="primary" type="submit">Save review</button></form>`;
  restoreDrafts();
  $('#photo-input').onchange=upload;
  const apply = $('#apply-checklist');
  if (apply) apply.onclick = () => busy(apply, async () => {
    await api(`/api/inspections/${inspection.id}/checklist`, {method:'PUT',body:JSON.stringify({profile:checklistProfile})});
    await refresh();
  });
  panel.querySelectorAll('.request-form').forEach(form => form.onsubmit = saveRequest);
  panel.querySelectorAll('.photo-form [name="view_key"]').forEach(select => {
    select.onchange = () => {
      const selectedView = inspection.view_checklist.items.find(item => item.key === select.value);
      if (selectedView) select.form.elements.component.value = selectedView.component;
      drafts.set(select.form.dataset.photo, Object.fromEntries(new FormData(select.form)));
    };
    select.form.elements.component.onchange = () => {
      const selectedView = inspection.view_checklist.items.find(item => item.key === select.value);
      if (selectedView && selectedView.component !== select.form.elements.component.value) select.value = '';
      drafts.set(select.form.dataset.photo, Object.fromEntries(new FormData(select.form)));
    };
  });
  panel.querySelectorAll('.photo-form').forEach(form=>form.onsubmit=savePhoto);
  $('#report-form').onsubmit=saveReport;
  panel.querySelectorAll('.tire-check-button').forEach(button=>button.onclick=runTireCheck);
  panel.querySelectorAll('.tire-markup').forEach(drawTireOverlay);
}
function checklistPanel(inspection) {
  if (!inspection.view_checklist) {
    return `<details class="checklist"><summary>Vehicle photo checklist</summary>
      <p class="hint">For a two-axle straight truck without a trailer, you can track ten pilot views. The fleet still needs to confirm the list.</p>
      <button type="button" class="secondary" id="apply-checklist">Use draft straight-truck checklist</button></details>`;
  }
  const items = inspection.view_checklist.items;
  const covered = items.filter(item => item.status === 'reviewed_view').length;
  const open = items.filter(item => item.request_status === 'open').length;
  const states = {reviewed_view:'View reviewed', pending_review:'Awaiting finding', retake:'Retake needed', missing:'Missing view'};
  return `<details class="checklist" open><summary>Required views · ${covered}/${items.length} reviewed</summary>
    <p class="hint">${escapeHTML(inspection.view_checklist.label)}. Left and right are from the driver’s seat. Assign the primary view on each photo.</p>
    <p class="hint">${open} open driver ${open===1?'request':'requests'}. Saved instructions are included in the report.</p>
    <ul class="view-list">${items.map(item => {
      const links = item.photo_ids.map(id=>`<a href="#photo-${id}">${escapeHTML(inspection.photos.find(p=>p.id===id).original_name)}</a>`).join(' · ');
      const request = item.status==='reviewed_view'
        ? (item.instruction ? `<p class="hint">Request satisfied · ${escapeHTML(item.instruction)}</p>` : '')
        : `<details class="request-detail"><summary>${item.instruction?'Edit driver request':'Record driver request'}</summary>
          <form class="request-form" data-view="${item.key}" data-inspection="${inspection.id}"><label>Instruction<textarea name="instruction" maxlength="500" rows="2" required>${escapeHTML(item.instruction || item.guide)}</textarea></label>
          <button class="secondary" type="submit">Save request</button>${item.instruction?'<button class="secondary" type="submit" value="cancel" formnovalidate>Cancel request</button>':''}</form></details>`;
      return `<li><strong>${escapeHTML(item.label)}</strong><span class="view-state">${states[item.status]}${item.request_status === 'open' ? ' · Request recorded' : ''}</span>${links?`<p class="hint">${links}</p>`:''}${request}</li>`;
    }).join('')}</ul></details>`;
}
function alertPanel(inspection) {
  if (!inspection.tire_alerts?.length) return '';
  return `<section class="alert-list"><h3>Possible tire damage</h3>${inspection.tire_alerts.map(alert=>{
    const photo = inspection.photos.find(p=>p.id===alert.photo_id);
    return `<a href="#photo-${photo.id}">${escapeHTML(photo.original_name)} · Tire ${alert.areas.length===1?'area':'areas'} ${alert.areas.join(', ')}</a>`;
  }).join('')}</section>`;
}
async function saveRequest(event) {
  event.preventDefault();
  const form = event.currentTarget;
  const cancel = event.submitter?.value === 'cancel';
  await busy(event.submitter, async () => {
    const instruction = cancel ? '' : form.elements.instruction.value.trim();
    if (!cancel && !instruction) throw new Error('Enter a retake instruction.');
    await api(`/api/inspections/${form.dataset.inspection}/requests/${form.dataset.view}`, {method:'PUT', body:JSON.stringify({instruction})});
    drafts.delete(form.dataset.inspection + '/' + form.dataset.view);
    await refresh();
    notify(cancel ? 'Driver request canceled.' : 'Driver request saved to the inspection report.');
  });
}
function photoCard(p, checklist) {
  const markup = p.tire_check?.tires.length
    ? `<canvas class="tire-markup" data-photo-id="${p.id}" role="img" aria-label="Photo with numbered tire areas"></canvas>`
    : `<img src="${p.url}" alt="${escapeHTML(p.original_name)}" loading="lazy">`;
  return `<article class="photo-card" id="photo-${p.id}"><div class="evidence"><a class="photo-preview" href="${p.url}" target="_blank" rel="noopener">${markup}<span>Open original ↗</span></a>
    <div class="evidence-caption"><div class="photo-name">${escapeHTML(p.original_name)}</div>
    <div class="quality-flags">${p.quality.flags.map(flag => `<span class="quality-flag">${escapeHTML(flag)}</span>`).join('')}</div></div>
    ${tireCheckPanel(p)}</div><div class="photo-card-body"><h4>Reviewer finding</h4><form class="photo-form" data-photo="${p.id}"><label>Component<select name="component"><option value="">Choose component…</option>${Object.entries(components).map(([key,name])=>`<option value="${key}" ${p.component===key?'selected':''}>${escapeHTML(name)}</option>`).join('')}</select></label>${checklist ? `<label>Primary checklist view<select name="view_key"><option value="">Unknown or additional view</option>${checklist.items.map(item=>`<option value="${item.key}" ${p.view_key===item.key?'selected':''}>${escapeHTML(item.label)}</option>`).join('')}</select></label>` : ''}<label>Finding<select name="finding">${Object.entries(findingNames).map(([key,name])=>`<option value="${key}" ${p.finding===key?'selected':''}>${name}</option>`).join('')}</select></label><label>Photo notes<textarea name="notes" maxlength="2000" rows="2" placeholder="Describe the visible evidence…">${escapeHTML(p.notes)}</textarea></label><button class="secondary" type="submit">Save photo findings</button></form></div></article>`;
}
function openNew() {
  $('#new-form').reset();
  const d=new Date(); d.setMinutes(d.getMinutes()-d.getTimezoneOffset());
  $('#new-form').elements.inspection_date.value=d.toISOString().slice(0,10);
  $('#new-dialog').showModal();
}
async function busy(button, action) {
  if(button) button.disabled=true;
  try { await action(); } catch(error) { notify(error.message); }
  finally { if(button) button.disabled=false; }
}
async function upload(event) {
  const files=[...event.target.files]; if(!files.length)return;
  if(files.length>30 || files.reduce((n,f)=>n+f.size,0)>39*1024*1024) { notify('Use at most 30 photos and 39 MB of files per batch.'); event.target.value='';return; }
  const data=new FormData(); files.forEach(f=>data.append('photos',f));
  const targetId=selected;
  event.target.disabled=true;
  notify('Uploading and checking photos…');
  try {
    const result=await api(`/api/inspections/${targetId}/photos`,{method:'POST',body:data});
    await refresh();
    const details=result.rejected.map(r=>`${r.name}: ${r.reason}`).join(' ');
    notify(`${result.added} photos added. ${result.duplicates.length} duplicates skipped. ${result.rejected.length} rejected. ${details}`);
  } catch(error){notify(error.message);event.target.disabled=false;event.target.value='';}
}
async function savePhoto(event) {
  event.preventDefault(); const form=event.currentTarget;
  await busy(form.querySelector('button'),async()=>{
    await api(`/api/photos/${form.dataset.photo}`,{method:'PATCH',body:JSON.stringify(Object.fromEntries(new FormData(form)))});
    drafts.delete(form.dataset.photo);
    await refresh();notify('Photo findings saved.');
  });
}
async function saveReport(event) {
  event.preventDefault();
  await busy(event.currentTarget.querySelector('button'),async()=>{
    await api(`/api/inspections/${selected}`,{method:'PATCH',body:JSON.stringify({notes:$('#report-notes').value,reviewed:$('#reviewed').checked})});
    drafts.delete(selected);
    await refresh();notify('Review saved.');
  });
}
function resetFilters() {
  query = '';
  statusFilter = 'all';
  $('#search').value = '';
}
document.querySelector('.filters').onclick = event => {
  const button = event.target.closest('[data-filter]');
  if (button) {
    statusFilter = button.dataset.filter;
    render();
  }
};
$('#new-button').onclick=openNew;
$('#cancel-new').onclick=()=>$('#new-dialog').close();
$('#new-form').onsubmit=async(event)=>{
  event.preventDefault();const form=event.currentTarget;
  await busy(form.querySelector('[type=submit]'),async()=>{
    const result=await api('/api/inspections',{method:'POST',body:JSON.stringify(Object.fromEntries(new FormData(form)))});
    resetFilters();selected=result.id;$('#new-dialog').close();await refresh();notify('Inspection created. Add the driver’s photos.');
  });
};
$('#inspection-list').onclick=(event)=>{
  const button=event.target.closest('[data-inspection]');if(button){selected=button.dataset.inspection;render();}
};
$('#search').oninput=event=>{query=event.target.value.trim().toLowerCase();render();};
function restoreDrafts() {
  document.querySelectorAll('.photo-form').forEach(form=>{
    const draft=drafts.get(form.dataset.photo);
    if(draft) Object.entries(draft).forEach(([key,value])=>form.elements[key].value=value);
  });
  document.querySelectorAll('.request-form').forEach(form=>{
    const draft=drafts.get(form.dataset.inspection + '/' + form.dataset.view);
    if(draft !== undefined) {
      form.elements.instruction.value=draft;
      form.closest('details').open=true;
    }
  });
  const draft=drafts.get(selected);
  if(draft){$('#report-notes').value=draft.notes;$('#reviewed').checked=draft.reviewed;}
}
document.addEventListener('input',event=>{
  const form=event.target.closest('.photo-form');
  if(form) drafts.set(form.dataset.photo,Object.fromEntries(new FormData(form)));
  const requestForm=event.target.closest('.request-form');
  if(requestForm) drafts.set(requestForm.dataset.inspection+'/'+requestForm.dataset.view,requestForm.elements.instruction.value);
  if(event.target.closest('#report-form')) drafts.set(selected,{notes:$('#report-notes').value,reviewed:$('#reviewed').checked});
});
window.addEventListener('beforeunload',event=>{if(drafts.size){event.preventDefault();event.returnValue='';}});
function tireCheckPanel(photo) {
  const check = photo.tire_check;
  if (!check) {
    if (!tireCheckAvailable) return '';
    const running = checksInProgress.has(photo.id);
    return `<div class="tire-check"><button class="secondary tire-check-button" type="button"
      data-photo-id="${photo.id}" ${running ? 'disabled' : ''}>${running ? 'Checking photo…' : 'Run experimental tire check'}</button></div>`;
  }
  const labels = {possible_damage:'Possible visible damage', review_required:'Below alert threshold · review required', insufficient:'Photo insufficient'};
  const items = check.tires.map((tire, index) => `<li><strong>Area ${index + 1} · ${labels[tire.status]}</strong>
    <span>${tire.score === null ? escapeHTML(tire.reason || 'Request a clearer photo.') : `Pilot score ${tire.score.toFixed(2)}`}</span></li>`).join('');
  return `<section class="tire-check" aria-label="Experimental tire check">
    <h4>Experimental tire check</h4>
    ${items ? `<ol>${items}</ol>`
      : '<p>No tire area detected. Check the original photo and request a close-up if needed.</p>'}
    <p>Record your own finding. Photos show only the visible tire surfaces.</p>
  </section>`;
}

function drawTireOverlay(canvas) {
  const photo = inspections.find(item => item.id === selected)?.photos.find(item => item.id === canvas.dataset.photoId);
  if (!photo?.tire_check) return;
  const image = new Image();
  image.onload = () => {
    const scale = Math.min(1, 720 / Math.max(image.width, image.height));
    canvas.width = Math.round(image.width * scale);
    canvas.height = Math.round(image.height * scale);
    const context = canvas.getContext('2d');
    context.drawImage(image, 0, 0, canvas.width, canvas.height);
    context.lineWidth = 3;
    context.font = 'bold 16px system-ui';
    photo.tire_check.tires.forEach((tire, index) => {
      const [x1, y1, x2, y2] = tire.box;
      const x = x1 * canvas.width, y = y1 * canvas.height;
      const color = tire.status === 'possible_damage' ? '#ffc84c' : '#9be4ff';
      context.strokeStyle = color;
      context.strokeRect(x, y, (x2-x1)*canvas.width, (y2-y1)*canvas.height);
      context.fillStyle = color;
      context.fillRect(x, y, 28, 22);
      context.fillStyle = '#152a35';
      context.fillText(String(index + 1), x + 5, y + 17);
    });
  };
  image.src = photo.url;
}

async function runTireCheck(event) {
  const id = event.currentTarget.dataset.photoId;
  if (checksInProgress.has(id)) return;
  checksInProgress.add(id);
  renderDetail();
  try {
    await api(`/api/photos/${id}/tire-check`, {method:'POST'});
    await refresh();
    notify('Tire check saved. Record the reviewer’s finding.');
  } catch (error) {
    notify(error.message);
  } finally {
    checksInProgress.delete(id);
    renderDetail();
  }
}

(async () => {
  try {
    const config = await api('/api/config');
    components = config.components;
    checklistProfile = config.checklist_profile;
    checklistLabel = config.checklist_label;
    if (checklistProfile) $('#new-profile').add(new Option(checklistLabel, checklistProfile));
    tireCheckAvailable = config.tire_check_available;
    await refresh();
  } catch (error) {
    notify(error.message);
  }
})();

