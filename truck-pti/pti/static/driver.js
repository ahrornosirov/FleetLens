'use strict';

const byId = id => document.getElementById(id);
const csrf = document.querySelector('meta[name="csrf-token"]').content;
const form = byId('upload-form'), input = byId('photos'), truck = byId('truck');
const target = byId('target'), submit = byId('submit'), notice = byId('notice');
const megabyte = 1024 * 1024;
const staged = [];
let inspectionId = document.body.dataset.inspection;
let timer, busy = false, version = 0, lastReport = '';
byId('today').textContent = new Date().toLocaleDateString(undefined, {month:'short', day:'numeric', year:'numeric'});

function status(photo, evidence) {
  if (photo.auto_state === 'queued') return 'Waiting for analysis';
  if (['unassessable','recapture'].includes(photo.finding) || photo.auto_state === 'retake')
    return 'Please add a clearer photo of this view.';
  if (photo.finding === 'possible_defect') return 'Flagged by the fleet reviewer';
  if (photo.finding === 'no_visible_issue') return 'Fleet reviewer found no visible issue';
  if (evidence.model_cues.length) return 'Possible visible damage · fleet review needed';
  if (evidence.incomplete_tire_check) return 'Limited tire view · fleet review needed';
  if (photo.auto_state === 'unavailable') return 'Automatic check unavailable · fleet review needed';
  if (photo.quality.flags.length) return 'Photo quality needs fleet review';
  if (evidence.model_status === 'no_model_alert') return 'No model alert · awaiting fleet review';
  return 'Sent for manual review';
}

function render(item) {
  const pending = item.photos.filter(photo => photo.auto_state === 'queued' || photo.vision_state === 'queued').length;
  const total = item.photos.length;
  const report = item.maintenance_report;
  const snapshot = JSON.stringify(item);
  if (snapshot !== lastReport) {
    lastReport = snapshot;
    byId('truck-label').hidden = true;
    truck.required = false;
    byId('received').hidden = byId('again').hidden = false;
    byId('last-receipt').hidden = true;
    byId('title').textContent = 'Truck ' + item.truck_id;
    byId('today').textContent = item.inspection_date;
    byId('intro').textContent = total ? 'Your photos are in the fleet team’s inspection queue.' :
      'Add photos to this inspection and submit them to the fleet team.';
    byId('desk-link').href = '/review?inspection=' + item.id;
    byId('count').textContent = total + ' photo' + (total === 1 ? '' : 's') + ' received';
    byId('progress').max = total || 1;
    byId('progress').value = total - pending;
    byId('progress-text').textContent = pending ? (total-pending) + ' of ' + total + ' processed' :
      total ? 'Processing complete' : 'Waiting for photos';
    byId('checked').textContent = item.photos.filter(photo => photo.body_check || photo.tire_check || photo.vision_observation).length;
    byId('flagged').textContent = report.model_cue_photos;
    byId('fleet-state').textContent = item.reviewed ? 'Complete' : 'Pending';

    // The fleet summary is shown when the reviewer marks the inspection complete.
    const notes = byId('fleet-notes');
    notes.hidden = !item.reviewed || !item.notes;
    notes.textContent = notes.hidden ? '' : item.notes;
    const requests = report.follow_ups.filter(task => task.kind === 'retake' || task.kind === 'view_request');
    byId('requests').hidden = !requests.length;
    byId('requests').replaceChildren(...requests.map(task => {
      const instruction = document.createElement('li');
      instruction.textContent = task.label + ' · ' + task.instruction;
      return instruction;
    }));

    const rows = new Map(report.evidence.map(row => [row.photo_id,row]));
    byId('results').replaceChildren(...item.photos.map((photo,i) => {
      const row = rows.get(photo.id);
      const li = document.createElement('li'), image = new Image(), detail = document.createElement('div');
      image.src = photo.url;
      image.alt = '';
      image.loading = 'lazy';
      const heading = document.createElement('strong'), note = document.createElement('span');
      heading.textContent = 'Photo ' + (i+1) + (photo.component ? ' · ' + row.component : '');
      note.textContent = status(photo,row);
      detail.append(heading,note);
      const evidence = [...row.model_cues.map(cue => cue.label), ...photo.quality.flags];
      if (evidence.length) {
        const labels = document.createElement('span');
        labels.textContent = evidence.join(' · ');
        detail.append(labels);
      }
      const vision = photo.vision_observation;
      if (vision?.summary) {
        const observation = document.createElement('p');
        observation.className = 'driver-observation';
        observation.textContent = 'AI inspector · ' + vision.component_label + ' · ' + vision.summary +
          (vision.photo_quality === 'good' ? '' : ' · ' + vision.photo_quality_label);
        detail.append(observation);
      } else if (vision?.visible_details) {
        const observation = document.createElement('p');
        observation.className = 'driver-observation';
        observation.textContent = 'AI photo observation · ' + [...vision.visible_details,vision.framing].join(' · ');
        detail.append(observation);
      } else if (photo.vision_state === 'queued') {
        const awaiting = document.createElement('span');
        awaiting.textContent = 'AI inspector is looking at this photo…';
        detail.append(awaiting);
      }
      if (['recapture','unassessable','possible_defect'].includes(photo.finding) && photo.notes) {
        const finding = document.createElement('span');
        finding.textContent = photo.notes;
        detail.append(finding);
      }
      if (row.model_cues.length || row.incomplete_tire_check || photo.auto_state === 'retake') li.className = 'attention';
      li.append(image,detail);
      return li;
    }));
    updateSubmissionButton();
  }
  clearTimeout(timer);
  if (!busy) timer = setTimeout(poll, pending ? 1400 : 6500);
}

async function poll() {
  clearTimeout(timer);
  if (busy) return;
  const current = version;
  try {
    const response = await fetch('/api/inspections/'+inspectionId, {cache:'no-store'});
    if (!response.ok) throw Error('Unable to load the submission.');
    const data = await response.json();
    if (current === version) render(data);
  } catch {
    if (current === version) {
      lastReport = '';
      byId('progress-text').textContent = 'Reconnecting…';
      timer = setTimeout(poll, 4000);
    }
  }
}

function updateSubmissionButton() {
  submit.disabled = busy || !staged.length;
  submit.textContent = busy ? 'Submitting…' : inspectionId ? 'Submit additional photos' : 'Submit inspection';
  byId('action').textContent = staged.length || inspectionId ? 'Add photos' : 'Choose photos';
}

function showSelection() {
  byId('selection-count').hidden = byId('selection').hidden = !staged.length;
  byId('selection-count').textContent = staged.length + ' photo' + (staged.length === 1 ? '' : 's') + ' ready to submit';
  byId('selection').replaceChildren(...staged.map((entry,i) => {
    const li = document.createElement('li'), preview = new Image(), remove = document.createElement('button');
    preview.src = entry.url;
    preview.alt = '';
    const name = document.createElement('span');
    name.textContent = entry.file.name;
    remove.type = 'button';
    remove.className = 'secondary';
    remove.textContent = 'Remove';
    remove.disabled = busy;
    remove.setAttribute('aria-label', 'Remove ' + entry.file.name);
    remove.onclick = () => {
      URL.revokeObjectURL(entry.url);
      staged.splice(i,1);
      showSelection();
      const next = byId('selection').querySelectorAll('button')[i] || input;
      next.focus();
    };
    li.append(preview,name,remove);
    return li;
  }));
  updateSubmissionButton();
}

function addFiles(files) {
  if (!files.length || busy) return;
  input.value = '';
  const skipped = [];
  let totalBytes = staged.reduce((sum, entry) => sum + entry.file.size, 0);
  for (const file of files) {
    if (file.size > 12*megabyte) {
      skipped.push(file.name + ' exceeds 12 MB.');
      continue;
    }
    if (staged.length >= 30 || totalBytes + file.size > 39*megabyte) {
      skipped.push('The batch is full. Submit it, then add any remaining photos.');
      break;
    }
    staged.push({file, url:URL.createObjectURL(file)});
    totalBytes += file.size;
  }
  notice.textContent = skipped.join(' ');
  showSelection();
}

async function upload(event) {
  event.preventDefault();
  if (busy || !staged.length) return;
  if (!inspectionId && !truck.value.trim()) {
    truck.setCustomValidity('Enter a truck ID.');
    truck.reportValidity();
    return;
  }
  busy = true;
  version++;
  clearTimeout(timer);
  input.disabled = truck.disabled = true;
  showSelection();
  notice.textContent = '';
  const data = new FormData();
  staged.forEach(entry => data.append('photos',entry.file));
  if (!inspectionId) data.append('truck_id',truck.value.trim());
  try {
    const path = inspectionId ? '/api/inspections/'+inspectionId+'/photos' : '/api/driver/photos';
    const response = await fetch(path, {method:'POST', headers:{'X-CSRF-Token':csrf}, body:data});
    const result = await response.json();
    if (!response.ok) {
      throw Error([result.error || 'Upload failed. Try again.', ...(result.rejected || [])
        .map(row => row.name + ' · ' + row.reason)].join(' '));
    }
    const firstSubmission = !inspectionId;
    inspectionId = result.inspection.id;
    const receipt = '/driver/' + inspectionId;
    history.replaceState(null,'',receipt);
    try { localStorage.setItem('fleetlens-last-receipt', receipt); } catch { /* Receipt remains in the URL. */ }
    staged.splice(0).forEach(entry => URL.revokeObjectURL(entry.url));
    render(result.inspection);
    notice.textContent = [
      ...result.duplicates.map(name => name + ' was already submitted.'),
      ...result.rejected.map(row => row.name + ' was skipped. ' + row.reason)
    ].join(' ');
    if (firstSubmission) {
      byId('count').tabIndex = -1;
      byId('count').focus();
    }
  } catch (error) {
    notice.textContent = error.message;
  } finally {
    busy = false;
    input.disabled = truck.disabled = false;
    showSelection();
    if (inspectionId) poll();
  }
}

form.onsubmit = upload;
truck.oninput = () => truck.setCustomValidity('');
input.onchange = () => addFiles([...input.files]);
target.ondragover = event => { event.preventDefault(); target.classList.add('active'); };
target.ondragleave = () => target.classList.remove('active');
target.ondrop = event => {
  event.preventDefault();
  target.classList.remove('active');
  addFiles([...event.dataTransfer.files]);
};
if (inspectionId) {
  byId('truck-label').hidden = true;
  truck.required = false;
  poll();
} else {
  try {
    const recent = localStorage.getItem('fleetlens-last-receipt');
    if (/^\/driver\/[a-f0-9]{32}$/.test(recent)) {
      byId('last-link').href = recent;
      byId('last-receipt').hidden = false;
    }
  } catch { /* Private browsing may block storage. */ }
}
