// static/app.js
// Polls /api/state frequently and wires buttons to endpoints.

async function api(path, opts) {
  const r = await fetch(path, opts);
  return r.json();
}

function pretty(obj){ return JSON.stringify(obj, null, 2); }

// Poll state every 2s
async function refreshState() {
  const state = await api('/api/state');
  document.getElementById('teacher-view').innerText = pretty(state.students);
  document.getElementById('clocks').innerText = pretty(state.clocks);
  document.getElementById('ra-status').innerText = pretty(state.ra);
  document.getElementById('deadlock-log').innerText = pretty(state.deadlock);
  document.getElementById('load-log').innerText = pretty(state.load_state);
  document.getElementById('replica-log').innerText = 'Use prepare/read buttons';
}

setInterval(refreshState, 2000);
refreshState();

// Detector
document.getElementById('start-detector').onclick = async () => {
  const r = await api('/api/detector/start', {method:'POST'});
  alert(JSON.stringify(r));
}
document.getElementById('stop-detector').onclick = async () => {
  const r = await api('/api/detector/stop', {method:'POST'});
  alert(JSON.stringify(r));
}

// Berkeley sync
document.getElementById('sync-clocks').onclick = async () => {
  const v = document.getElementById('master-time').value;
  let ts = Date.now();
  if (v) {
    // convert datetime-local to ms
    const d = new Date(v);
    ts = d.getTime();
  }
  const r = await api('/api/berkeley/sync', {method:'POST', headers:{'Content-Type':'application/json'}, body: JSON.stringify({master_time: ts})});
  alert('Synced: ' + JSON.stringify(r));
  refreshState();
}

// Ricart-Agrawala sim (simulate teacher requests)
document.getElementById('ra-request').onclick = async () => {
  const node = 'teacher';
  const ts = Date.now();
  const r = await api('/api/ra/request', {method:'POST', headers:{'Content-Type':'application/json'}, body: JSON.stringify({node, ts})});
  alert('Request response: ' + JSON.stringify(r));
  refreshState();
}
document.getElementById('ra-release').onclick = async () => {
  const node = 'teacher';
  const r = await api('/api/ra/release', {method:'POST', headers:{'Content-Type':'application/json'}, body: JSON.stringify({node})});
  alert('Release response: ' + JSON.stringify(r));
  refreshState();
}

// Deadlock
document.getElementById('simulate-deadlock').onclick = async () => {
  const r = await api('/api/deadlock/simulate', {method:'POST'});
  alert('Deadlock simulation started: ' + JSON.stringify(r));
  refreshState();
  setTimeout(refreshState, 4000);
}

// Load bomb
document.getElementById('load-bomb').onclick = async () => {
  const n = parseInt(document.getElementById('load-n').value || '15', 10);
  const r = await api('/api/loadbomb', {method:'POST', headers:{'Content-Type':'application/json'}, body: JSON.stringify({n})});
  alert('Load assigned: ' + JSON.stringify(r.assigned));
  refreshState();
}

// Replication prepare
document.getElementById('replica-prepare').onclick = async () => {
  const r = await api('/api/replica/prepare', {method:'POST'});
  document.getElementById('replica-log').innerText = JSON.stringify(r.metadata, null, 2);
}
document.getElementById('replica-read').onclick = async () => {
  const r = await api('/api/replica/read/chunk_0');
  document.getElementById('replica-log').innerText = JSON.stringify(r, null, 2);
}

// Teacher download
document.getElementById('teacher-download').onclick = () => {
  // download the excel file
  const a = document.createElement('a');
  a.href = '/api/marks/download';
  a.download = 'marks.xlsx';
  a.click();
}

// Teacher refresh (explicit)
document.getElementById('teacher-refresh').onclick = refreshState;

// Student view (individual)
document.getElementById('student-refresh').onclick = async () => {
  const sid = parseInt(document.getElementById('student-id').value || '0', 10);
  const r = await fetch(`/api/marks/${sid}`);
  const j = await r.json();
  document.getElementById('student-view').innerText = JSON.stringify(j, null, 2);
}
