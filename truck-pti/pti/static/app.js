'use strict';
const $ = (selector) => document.querySelector(selector);
const csrf = $('meta[name="csrf-token"]').content;
let inspections = [], selected = new URLSearchParams(location.search).get('inspection'), components = {}, query = '';
let checklistProfile, checklistLabel, coreComponents;
let statusFilter = 'all';
const drafts = new Map();
const checksInProgress = new Set();
let tireCheckAvailable = false, bodyCheckAvailable = false, tireV2 = false;
const findingNames = {unreviewed:'Awaiting review', no_visible_issue:'No visible issue observed', possible_defect:'Possible visible defect', recapture:'Another photo required', unassessable:'Unable to assess this component'};
const escapeHTML = (value) => String(value ?? '').replace(/[&<>"']/g, (c) => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
let toastTimer, analysisTimer, autoAnalyze=false, visionEnabled=false, refreshVersion=0;
function notify(message) { $('#toast').textContent=message; $('#toast').hidden=false; clearTimeout(toastTimer); toastTimer=setTimeout(()=>$('#toast').hidden=true,6500); }
async function api(path, options={}) {
  const headers={'X-CSRF-Token':csrf,...options.headers};
  if(options.body && !(options.body instanceof FormData)) headers['Content-Type']='application/json';
  const response=await fetch(path,{...options,headers});
  const data=await response.json();
  if(!response.ok) throw new Error(data.error || 'Request failed. Please try again.');
  return data;
}
async function refresh({background=false}={}) {
  const version = ++refreshVersion;
  clearTimeout(analysisTimer);
  const latest = await api('/api/inspections', {cache:'no-store'});
  if (version !== refreshVersion) return;
  if (autoAnalyze) {
    const processing = latest.some(item => item.photos.some(photo => photo.auto_state === 'queued' || photo.vision_state === 'queued'));
    analysisTimer = setTimeout(pollAnalysis, processing ? 1700 : 5000);
  }
  if (background && (editingReview() || JSON.stringify(latest) === JSON.stringify(inspections))) return;
  inspections = latest;
  if (selected && !inspections.some(item => item.id === selected)) selected = null;
  render();
}
function editingReview() {
  return document.activeElement?.closest('.photo-form,.request-form,#report-form') ||
    document.querySelector('dialog[open]') || checksInProgress.size;
}
async function pollAnalysis() {
  if (document.hidden || editingReview()) {
    analysisTimer=setTimeout(pollAnalysis,1700); return;
  }
  try { await refresh({background:true}); } catch { analysisTimer=setTimeout(pollAnalysis,3500); }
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
    const processing = item.photos.some(photo => photo.auto_state === 'queued' || photo.vision_state === 'queued');
    const status = item.reviewed ? 'Reviewed' : processing ? 'Analyzing' : 'To review';
    return `<button type="button" class="submission" aria-pressed="${active}" data-inspection="${item.id}">
      <div class="submission-top"><strong>${escapeHTML(item.truck_id)}</strong>
      <span class="badge ${item.reviewed ? 'green' : 'amber'}">${status}</span></div>
      <small>${escapeHTML(item.inspection_date)} · ${item.photos.length} ${item.photos.length === 1 ? 'photo' : 'photos'}</small></button>`;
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
  const suggested = new Set(inspection.photos.filter(p=>p.auto_state && p.auto_state!=='reviewer').map(p=>p.component));
  const confirmed = new Set(inspection.photos.filter(p=>!p.auto_state || p.auto_state==='reviewer').map(p=>p.component));
  const waiting=inspection.photos.filter(p=>p.auto_state==='queued' || p.vision_state==='queued').length;
  const receipt=autoAnalyze ? `<div class="auto-receipt"><strong>${waiting ? 'Analyzing photos · '+(inspection.photos.length-waiting)+' of '+inspection.photos.length+' processed' : 'Driver submission'}</strong>
    <a href="/driver/${inspection.id}">Open driver receipt</a></div>` : '';
  const offerVision = visionEnabled && inspection.photos.some(p=>!p.vision_state || p.vision_state==='unavailable');
  const expanded = [...panel.querySelectorAll('details[open] form.photo-form')].map(f=>f.dataset.photo);
  panel.innerHTML=`<div class="detail-heading"><div class="eyebrow">Pre-trip inspection · ${escapeHTML(inspection.inspection_date)}</div><div class="detail-title"><h2>${escapeHTML(inspection.truck_id)}</h2><span class="badge ${inspection.reviewed?'green':'amber'}">${inspection.reviewed?'Reviewed':'Awaiting review'}</span></div><a class="export" href="/api/inspections/${inspection.id}/export">Export report ↓</a></div>
  ${receipt}
  ${offerVision ? '<button class="secondary vision-run" type="button" id="analyze-views">Add visual observations</button>' : ''}
  <div class="coverage-label">Component coverage</div><div class="coverage">${Object.entries(components)
    .filter(([key])=>coreComponents.includes(key) || suggested.has(key) || confirmed.has(key))
    .map(([key,name])=>`<div class="${confirmed.has(key)?'present':suggested.has(key)?'suggested':'missing'}"><span>${confirmed.has(key)?'✓':suggested.has(key)?'AI':'○'}</span>${escapeHTML(name)}</div>`).join('')}</div>
    <p class="hint">${autoAnalyze ? 'AI marks a suggested component. ' : ''}Checkmarks show reviewer assignments only. Vehicle condition still needs review.</p>
  ${maintenancePanel(inspection)}
  ${checklistPanel(inspection)}
  <label class="upload-zone" for="photo-input"><span class="upload-icon">↑</span><strong>Choose driver photos</strong><span>JPEG, PNG or WebP · up to 12 MB each · 30 photos / 39 MB of files per batch</span><input id="photo-input" type="file" multiple accept="image/jpeg,image/png,image/webp"></label>
  <div class="photo-section-heading"><h3>Photo evidence <span>${inspection.photos.length}</span></h3><span>Quality hints need reviewer verification</span></div>
  <div class="photo-grid">${inspection.photos.map(p=>photoCard(p, inspection.view_checklist)).join('') || '<div class="no-photos">Upload a photo set to begin this review.</div>'}</div>
  <form id="report-form" class="report-form"><h3>Reviewer summary</h3><label for="report-notes">Inspection notes</label><textarea id="report-notes" maxlength="5000" rows="3" placeholder="Record observations, missing views, and follow-up actions…">${escapeHTML(inspection.notes)}</textarea><label class="checkbox"><input id="reviewed" type="checkbox" ${inspection.reviewed?'checked':''}> Review completed — findings and missing coverage checked</label><p class="hint">Assign each photo a component and finding before marking the review complete.</p><button class="primary" type="submit">Save review</button></form>`;
  restoreDrafts();
  panel.querySelectorAll('.photo-form').forEach(form=>{
    if (expanded.includes(form.dataset.photo) || drafts.has(form.dataset.photo)) form.closest('details').open=true;
  });
  $('#photo-input').onchange=upload;
  const analyzeViews = $('#analyze-views');
  if (analyzeViews) analyzeViews.onclick = () => busy(analyzeViews, async () => {
    await api('/api/inspections/'+inspection.id+'/vision-check',{method:'POST'});
    await refresh();
  });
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
  panel.querySelectorAll('.model-check-button').forEach(button=>button.onclick=runPhotoCheck);
  panel.querySelectorAll('.photo-markup').forEach(drawPhotoOverlay);
  panel.querySelectorAll('[data-region]').forEach(button=>button.onclick=inspectRegion);
}
function checklistPanel(inspection) {
  if (!inspection.view_checklist) {
    return `<details class="checklist" id="required-views"><summary>Vehicle photo checklist</summary>
      <p class="hint">For a two-axle straight truck without a trailer, you can track specific photo views. The fleet still needs to confirm the list.</p>
      <button type="button" class="secondary" id="apply-checklist">Use draft straight-truck checklist</button></details>`;
  }
  const items = inspection.view_checklist.items;
  const covered = items.filter(item => item.status === 'reviewed_view').length;
  const open = items.filter(item => item.request_status === 'open').length;
  const states = {reviewed_view:'View reviewed', pending_review:'Awaiting finding', retake:'Retake needed', missing:'Missing view'};
  return `<details class="checklist" id="required-views" open><summary>Required views · ${covered}/${items.length} reviewed</summary>
    <p class="hint">${escapeHTML(inspection.view_checklist.label)}. Left and right are from the driver’s seat. Assign the primary view on each photo.</p>
    ${inspection.view_checklist.profile !== checklistProfile ? '<button type="button" id="apply-checklist" class="secondary">Add windshield view</button>' : ''}
    <p class="hint">${open} open driver ${open===1?'request':'requests'}. Saved instructions are included in the report.</p>
    <ul class="view-list">${items.map(item => {
      const links = item.photo_ids.map(id=>`<a href="#photo-${id}">${escapeHTML(inspection.photos.find(p=>p.id===id).original_name)}</a>`).join(' · ');
      const request = item.status==='reviewed_view'
        ? (item.instruction ? `<p class="hint">Request satisfied · ${escapeHTML(item.instruction)}</p>` : '')
        : `<details class="request-detail"><summary>${item.instruction?'Edit driver request':'Record driver request'}</summary>
          <form class="request-form" data-view="${item.key}" data-inspection="${inspection.id}"><label>Instruction<textarea name="instruction" maxlength="500" rows="2" required>${escapeHTML(item.instruction || item.guide)}</textarea></label>
          <button class="secondary" type="submit">Save request</button>${item.instruction?'<button class="secondary" type="submit" value="cancel" formnovalidate>Cancel request</button>':''}</form></details>`;
      return `<li id="view-${item.key}"><strong>${escapeHTML(item.label)}</strong><span class="view-state">${states[item.status]}${item.request_status === 'open' ? ' · Request recorded' : ''}</span>${links?`<p class="hint">${links}</p>`:''}${request}</li>`;
    }).join('')}</ul></details>`;
}
function maintenancePanel(inspection) {
  if (!inspection.photos.length && !inspection.view_checklist) return '';
  const report = inspection.maintenance_report;
  const display = {manual_review:'Manual review', candidate_found:'Model suggestions to review',
    no_model_alert:'No model alert', insufficient_for_model:'Insufficient image for tire check',
    not_run:'Check not run', awaiting_analysis:'Analysis queued', unclear_view:'Unclear view · manual review',
    screening_unavailable:'Automatic check unavailable', retake_suggested:'Clearer photo suggested'};
  const concerns = report.evidence.filter(row=>row.incomplete_tire_check || row.model_cues.length || row.reviewer_finding==='possible_defect');
  const requests = report.follow_ups.filter(task=>task.kind !== 'missing_view');
  const missing = report.follow_ups.length - requests.length;
  return `<section class="maintenance" aria-labelledby="maintenance-title">
    <h3 id="maintenance-title">Maintenance report</h3>
    <p class="hint">Model alerts require review. The app cannot clear a truck for service.</p>
    <dl class="maintenance-counts">
      <div><dt>Reviewer concerns</dt><dd>${report.concerns}</dd></div>
      <div><dt>Photos with model cues</dt><dd>${report.model_cue_photos}</dd></div>
      <div><dt>Incomplete tire checks</dt><dd>${report.insufficient_photos || 0}</dd></div>
      <div><dt>Open follow-ups</dt><dd>${report.follow_ups.length}</dd></div>
    </dl>
    ${concerns.length ? `<h4>Concerns and model suggestions</h4><ul class="maintenance-list">${concerns.map(row=>`<li>
      <a href="#photo-${row.photo_id}">${escapeHTML(row.view || row.component)} · ${escapeHTML(row.filename)}</a>
      <span>${findingNames[row.reviewer_finding]}${row.model_cues.length ? ' · '+row.model_cues.map(c=>escapeHTML(c.label)).join(', ') : ''}</span>
      ${row.incomplete_tire_check ? '<span>Incomplete tire coverage. Review the original or request a close-up.</span>' : ''}
      <span>${escapeHTML(row.suggested_action)}</span>${row.reviewer_notes ? `<span>${escapeHTML(row.reviewer_notes)}</span>` : ''}</li>`).join('')}</ul>` : ''}
    ${requests.length ? `<details class="maintenance-details" open><summary>Open retakes and requests</summary><ul class="maintenance-list">${requests.map(task=>`<li>
      <a href="${task.view_key ? '#view-'+task.view_key : '#photo-'+task.photo_ids[0]}">${escapeHTML(task.label)}</a>
      <span>${escapeHTML(task.instruction)}</span></li>`).join('')}</ul></details>` : ''}
    ${missing ? `<p class="hint"><a href="#required-views">Review ${missing} missing ${missing===1?'view':'views'}</a></p>` : ''}
    ${report.evidence.length ? `<details class="maintenance-details"><summary>Evidence by photo</summary><ul class="maintenance-list">
      ${report.evidence.map(row=>`<li><a href="#photo-${row.photo_id}">${escapeHTML(row.filename)}</a>
        <span>${escapeHTML(row.view || row.component)} · ${findingNames[row.reviewer_finding]} · ${display[row.model_status]}</span></li>`).join('')}
      </ul></details>` : ''}
  </section>`;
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
  const states = {queued:'Waiting for analysis', uncertain:'Unclear view · manual review needed',
    manual:'Manual inspection needed', unavailable:'Automatic check unavailable · review manually',
    analyzed:'Automatic check complete', retake:'Poor visibility · request a clearer view', reviewer:'Saved by reviewer'};
  const summary = p.auto_state ? `<div class="auto-suggestion"><strong>${escapeHTML(components[p.component] || 'Photo review')}</strong>
    <span>${escapeHTML(states[p.auto_state])}</span></div>` : '';
  const observation = p.vision_observation;
  const visionNote = observation?.summary ? `<section class="vision-note"><h4>AI inspector (${escapeHTML(observation.model)})</h4>
    <p><strong>${escapeHTML(observation.component_label)}</strong> · ${escapeHTML(observation.summary)}</p>
    ${observation.visible_defects.length ? '<ul>'+observation.visible_defects.map(d=>'<li>'+escapeHTML(d.what)+(d.where?' — '+escapeHTML(d.where):'')+'</li>').join('')+'</ul>' : '<p class="hint">No clear defect described by the AI.</p>'}
    <p class="hint">${escapeHTML(observation.photo_quality_label)} · AI notes are unverified; confirm on the photo.</p>
    </section>` : p.vision_state==='queued' ? '<p class="hint">Photo observation queued</p>' :
    p.vision_state==='unavailable' ? '<p class="hint">Photo observation unavailable</p>' : '';
  const manual = !['tires_wheels','body_panels'].includes(p.component);
  const body = p.component === 'body_panels';
  const markup = !manual && (body ? p.body_check?.detections.length :
    p.tire_check?.tires.length && !p.tire_check.region_source)
    ? `<canvas class="photo-markup" data-photo-id="${p.id}" role="img" aria-label="Photo with numbered model boxes"></canvas>`
    : `<img src="${p.url}" alt="${escapeHTML(p.original_name)}" loading="lazy">`;
  return `<article class="photo-card" id="photo-${p.id}"><div class="evidence"><a class="photo-preview" href="${p.url}" target="_blank" rel="noopener">${markup}<span>Open original ↗</span></a>
    <div class="evidence-caption"><div class="photo-name">${escapeHTML(p.original_name)}</div>
    <div class="quality-flags">${p.quality.flags.map(flag => `<span class="quality-flag">${escapeHTML(flag)}</span>`).join('')}</div></div>
    ${manual && p.auto_state ? '' : manual ? '<p class="hint">'+(p.component ? 'Manual review only. Record what the photo shows.' : 'Save a component to see the available checks.')+'</p>' : body ? bodyCheckPanel(p) : tireCheckPanel(p)}</div><div class="photo-card-body">${summary}${visionNote}<details class="review-edit" ${p.auto_state ? '' : 'open'}><summary>${p.auto_state ? 'Review or correct' : 'Reviewer finding'}</summary><form class="photo-form" data-photo="${p.id}"><label>Component<select name="component"><option value="">Choose component…</option>${Object.entries(components).map(([key,name])=>`<option value="${key}" ${p.component===key?'selected':''}>${escapeHTML(name)}</option>`).join('')}</select></label>${checklist ? `<label>Primary checklist view<select name="view_key"><option value="">Unknown or additional view</option>${checklist.items.map(item=>`<option value="${item.key}" ${p.view_key===item.key?'selected':''}>${escapeHTML(item.label)}</option>`).join('')}</select></label>` : ''}<label>Finding<select name="finding">${Object.entries(findingNames).map(([key,name])=>`<option value="${key}" ${p.finding===key?'selected':''}>${name}</option>`).join('')}</select></label><label>Photo notes<textarea name="notes" maxlength="2000" rows="2" placeholder="Describe the visible evidence…">${escapeHTML(p.notes)}</textarea></label><button class="secondary" type="submit">Save photo findings</button></form></details></div></article>`;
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
function modelButton(photo, model, label) {
  const running = checksInProgress.has(photo.id);
  return `<div class="tire-check"><button class="secondary model-check-button" type="button"
    data-photo-id="${photo.id}" data-model="${model}" ${running ? 'disabled' : ''}>${running ? 'Checking photo…' : label}</button></div>`;
}

function bodyCheckPanel(photo) {
  const check = photo.body_check;
  if (!check) return bodyCheckAvailable ? modelButton(photo, 'body', 'Run experimental body check') : '<p class="hint">Body model unavailable. Review manually.</p>';
  const multi = check.inference_method === 'scratch_multiscale_v1';
  const items = check.detections.map((box, i)=>`<li><strong>B${i + 1} · Possible ${box.kind === 'body_dent' ? 'dent' : 'scratch'}</strong>
    <span>${multi && box.kind === 'body_scratch' ? 'Seen at '+Number(box.scales)+' of 4 sizes · score '+box.confidence.toFixed(3) : 'Model confidence '+Math.round(box.confidence * 100)+'%'}</span>
    ${box.repeating_detail ? '<strong>Repeating pattern · check for rivets</strong>' : ''}</li>`).join('');
  return `<section class="tire-check"><h4>Experimental body check</h4>
    ${multi ? '<p>Scratches checked at four sizes. Dents checked at one size. Both use mirrored views. Overlapping boxes may show the same mark.</p>' : check.inference_method === 'paired_views_v1' ? '<p>Original and mirrored views compared.</p>' : ''}
    ${items ? `<ol>${items}</ol>` : '<p>No model alert on this photo.</p>'}
    ${regionButtons(photo)}
    <p>Review the original to confirm the finding.</p></section>`;
}

function tireCheckPanel(photo) {
  const check = photo.tire_check;
  if (!check) {
    if (!tireCheckAvailable) return '<p class="hint">Tire model unavailable. Review manually.</p>';
    return modelButton(photo, 'tire', 'Run experimental tire check');
  }
  const labels = {possible_damage:'Possible visible damage', review_required:'Below alert threshold · review required', insufficient:'Photo insufficient'};
  const full = check.region_source === 'reviewer_confirmed_closeup';
  const retry = tireV2 && tireCheckAvailable && !check.tires.length && photo.component === 'tires_wheels'
    ? '<p>Only retry if one tire fills this photo. The check will score the full image.</p>' +
      modelButton(photo, 'closeup', 'Confirm single-tire close-up and retry') : '';
  const items = check.tires.map((tire, index) => `<li><strong>${full ? 'Whole photo' : 'Area ' + (index + 1)} · ${labels[tire.status]}</strong>
    <span>${tire.score === null ? escapeHTML(tire.reason || 'Request a clearer photo.') : `Model score ${tire.score.toFixed(3)}`}</span></li>`).join('');
  return `<section class="tire-check" aria-label="Experimental tire check">
    <h4>Experimental tire check</h4>
    ${check.model === 'tire-paired-v2' ? '<p>Tire v2 · Original and mirrored views compared.</p>' : ''}
    ${full ? '<p>Reviewer confirmed a close-up. No wheel was detected. The score does not locate damage.</p>' : ''}
    ${check.inference_method === 'paired_views_v1' ? '<p>Original and mirrored views compared.</p>' : ''}
    ${items ? `<ol>${items}</ol>`
      : '<p>No tire area detected. Check the original photo and request a close-up if needed.</p>'}
    ${retry}
    ${regionButtons(photo)}
    ${check.tires.length>1 ? '<p>Boxes may overlap on the same tire. Check each visible tire separately.</p>' : ''}
    <p>Record your own finding. Photos show only the visible tire surfaces.</p>
  </section>`;
}

function regionButtons(photo) {
  if (photo.tire_check?.region_source) return '';
  const areas = photo.tire_check?.tires || photo.body_check?.detections || [];
  if (!areas.length) return '';
  const prefix = photo.tire_check ? 'T' : 'B';
  return `<div class="region-actions">Inspect region ${areas.map((_,i)=>
    `<button type="button" class="secondary" data-region="${i}" data-photo="${photo.id}">${prefix}${i+1}</button>`).join('')}</div>`;
}

function inspectRegion(event) {
  const {photo,region} = event.currentTarget.dataset;
  const p = inspections.find(i=>i.id===selected)?.photos.find(i=>i.id===photo);
  if (!p) return;
  const tire = Boolean(p.tire_check);
  const area = (p.tire_check?.tires || p.body_check.detections)[Number(region)];
  const dialog = $('#region-dialog');
  $('#region-title').textContent = p.original_name + ' · ' + (tire ? 'T' : 'B') + (Number(region)+1);
  const value = tire ? area.score : area.confidence;
  const label = tire ? (area.status === 'possible_damage' ? 'Possible visible damage' :
    area.status === 'insufficient' ? 'Insufficient view' : 'Below alert threshold') :
    (area.kind === 'body_dent' ? 'Possible dent' : 'Possible scratch');
  $('#region-message').textContent = label + (value == null ? '' : ' · Score ' + value.toFixed(3)) +
    (tire ? '. The box marks a tire region. Several boxes may cover the same tire.' : area.repeating_detail ?
      '. Similar marks repeat across the panel. Check whether this is a rivet.' :
      '. Inspect seams and rivets before recording a finding.');
  const canvas = $('#region-image');
  canvas.width = 1;
  canvas.height = 1;
  const image = new Image();
  image.onload = () => {
    if (canvas.dataset.key !== photo + region) return;
    const [l,t,r,b] = area.box;
    const margin = tire ? .02 : Math.max(.04, Math.max(r-l,b-t)*.55);
    const x = Math.max(0,l-margin), y = Math.max(0,t-margin);
    const w = Math.min(1,r+margin)-x, h = Math.min(1,b+margin)-y;
    const scale = Math.min(4,1400/Math.max(w*image.width,h*image.height));
    canvas.width = Math.round(w*image.width*scale);
    canvas.height = Math.round(h*image.height*scale);
    const ctx = canvas.getContext('2d');
    ctx.drawImage(image,x*image.width,y*image.height,w*image.width,h*image.height,0,0,canvas.width,canvas.height);
    if (!tire) {
      ctx.strokeStyle='#88f4c4';
      ctx.lineWidth=Math.max(1,Math.max(canvas.width,canvas.height)/260);
      ctx.strokeRect((l-x)*canvas.width/w,(t-y)*canvas.height/h,(r-l)*canvas.width/w,(b-t)*canvas.height/h);
    }
  };
  canvas.dataset.key = photo + region;
  image.src = p.url;
  dialog.showModal();
}

function drawPhotoOverlay(canvas) {
  const photo = inspections.find(item => item.id === selected)?.photos.find(item => item.id === canvas.dataset.photoId);
  if (!photo) return;
  const image = new Image();
  image.onload = () => {
    const scale = Math.min(1, 720 / Math.max(image.width, image.height));
    canvas.width = Math.round(image.width * scale);
    canvas.height = Math.round(image.height * scale);
    const context = canvas.getContext('2d');
    context.drawImage(image, 0, 0, canvas.width, canvas.height);
    context.lineWidth = 3;
    context.font = 'bold 16px system-ui';
    const boxes = [
      ...(photo.component === 'body_panels' ? [] : photo.tire_check?.tires || []).map((tire, i)=>({
        box:tire.box, label:`T${i + 1}`, color:tire.status === 'possible_damage' ? '#ffc84c' : '#9be4ff'
      })),
      ...(photo.body_check?.detections || []).map((body, i)=>({box:body.box, label:`B${i + 1}`, color:'#88f4c4'}))
    ];
    boxes.forEach(({box, label, color}) => {
      const [x1, y1, x2, y2] = box;
      const x = x1 * canvas.width, y = y1 * canvas.height;
      context.strokeStyle = color;
      context.strokeRect(x, y, (x2-x1)*canvas.width, (y2-y1)*canvas.height);
      context.fillStyle = color;
      context.fillRect(x, y, context.measureText(label).width + 10, 22);
      context.fillStyle = '#152a35';
      context.fillText(label, x + 5, y + 17);
    });
  };
  image.src = photo.url;
}

async function runPhotoCheck(event) {
  const {photoId:id,model} = event.currentTarget.dataset;
  if (checksInProgress.has(id)) return;
  checksInProgress.add(id);
  renderDetail();
  try {
    const retry = model === 'closeup';
    await api(`/api/photos/${id}/${retry ? 'tire' : model}-check`, {
      method:'POST', body:retry ? JSON.stringify({confirm_single_tire_closeup:true}) : undefined
    });
    await refresh();
    notify('Photo check saved. Record the reviewer’s finding.');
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
    autoAnalyze = config.auto_analyze;
    visionEnabled = config.vision_enabled;
    components = config.components;
    coreComponents = config.core_components || Object.keys(components);
    checklistProfile = config.checklist_profile;
    checklistLabel = config.checklist_label;
    if (checklistProfile) $('#new-profile').add(new Option(checklistLabel, checklistProfile));
    tireCheckAvailable = config.tire_check_available;
    tireV2 = config.tire_v2;
    bodyCheckAvailable = config.body_check_available;
    await refresh();
  } catch (error) {
    notify(error.message);
  }
})();

