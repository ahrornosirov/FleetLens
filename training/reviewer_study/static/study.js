'use strict';
const form = document.querySelector('#decision');
const clock = document.querySelector('#timer');
const work = document.querySelector('#work');
const statusLine = document.querySelector('#status');
const savedKey = 'fleet-study-' + form.dataset.key;
let total = Number(sessionStorage.getItem(savedKey)) || 0;
let started = null;
let saving = false;
function elapsed() { return total + (started === null ? 0 : performance.now()-started); }
function persist() {
  sessionStorage.setItem(savedKey,String(elapsed()));
  document.querySelector('#elapsed').textContent = (elapsed()/1000).toFixed(0)+' active seconds';
}
function pause() {
  if (started === null) return;
  total = elapsed(); started = null;
  work.hidden=true; clock.textContent='Resume review'; persist();
}
clock.onclick = () => {
  if (started !== null) { pause(); return; }
  if (saving) return;
  started=performance.now(); work.hidden=false; clock.textContent='Pause review'; persist();
};
window.addEventListener('blur',pause);
window.addEventListener('pagehide',pause);
document.addEventListener('visibilitychange',()=>{if (document.hidden) pause();});
setInterval(persist,500);
for (const panel of document.querySelectorAll('.zoom')) {
  const toggle = ()=>panel.closest('article').classList.toggle('expanded');
  panel.onclick=toggle;
  panel.onkeydown=e=>{if(e.key==='Enter' || e.key===' ') { e.preventDefault();toggle(); }};
}
Promise.all(Array.from(document.images,img=>img.decode())).then(()=>{
  clock.disabled=false;clock.textContent=total?'Resume review':'Start review';
}).catch(()=>{statusLine.textContent='A photo did not load. Reload before starting.';});
form.onsubmit=async event=>{
  event.preventDefault();
  if(started === null || saving) return;
  const decision=form.elements.decision.value, notes=form.elements.notes.value.trim();
  if(decision!=='routine' && !notes) {statusLine.textContent='Record the photo or the missing view.';return;}
  saving=true;pause();clock.disabled=true;
  try {
    const response=await fetch(form.dataset.endpoint,{method:'POST',headers:{'Content-Type':'application/json','X-CSRF-Token':form.dataset.token},
     body:JSON.stringify({seconds:total/1000,decision,notes})});
    if(!response.ok) throw Error('Could not save. Reload to check whether the result was recorded.');
    sessionStorage.removeItem(savedKey);location.replace(location.pathname);
  } catch(err) {statusLine.textContent=err.message;clock.disabled=false;saving=false;}
};
