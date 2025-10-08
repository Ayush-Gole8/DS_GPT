"""
app.py - Flask backend for Distributed Systems: Online Exam Proctoring

Run:
    pip install -r requirements.txt
    python app.py

Open:
    http://localhost:8000/  -> Admin web UI (single-page app)
"""

from flask import Flask, jsonify, request, send_file, send_from_directory
from threading import Thread, Lock
import threading, time, random, io
from collections import defaultdict
from datetime import datetime
import openpyxl
from openpyxl.utils import get_column_letter
from replica_store import ReplicaStore


app = Flask(__name__, static_folder='static', static_url_path='')

# ---------- Config ----------
NUM_STUDENTS = 20
EXAM_DURATION_SEC = 120
CHEAT_INTERVAL_SEC = 7
MAIN_SERVER_CAPACITY = 10
LOAD_BALANCER_THRESHOLD = 0.8  # 80%
CHUNK_SIZE = 7
REPLICATION_FACTOR = 3
# ----------------------------

# ---------- In-memory state ----------
students = {
    i: {
        'id': i,
        'name': f"Student_{i+1}",
        'warnings': 0,
        'marks': 100,
        'exam_running': True,
        'start_time': None,
        'submitted_manual': False,
        'submitted_auto': False
    } for i in range(NUM_STUDENTS)
}
students_lock = Lock()

detector_running = False
detector_thread = None
detector_lock = Lock()

# clocks for Berkeley: node_id -> unix_ms
node_clocks = {
    'admin': int(time.time()*1000),
    'teacher': int(time.time()*1000)
}
for i in range(NUM_STUDENTS):
    node_clocks[f'student_{i}'] = int(time.time()*1000)
node_clocks_lock = Lock()

# Ricart-Agrawala: we'll simulate requests as (timestamp, node_id). Teacher gets modification rights only.
ra_lock = Lock()
ra_request_queue = []   # list of tuples (ts, node)
ra_in_cs = None         # node in critical section

# Deadlock simulation state
deadlock_sim = {
    'active': False,
    'nodes': [],  # list of student ids involved
    'events': []
}
deadlock_lock = Lock()

# Load balancer simulation
load_state = {
    'main': [],
    'backup1': [],
    'backup2': []
}

# Replication store (simulated machines r1..r5)
replica = ReplicaStore(chunk_size=CHUNK_SIZE, rf=REPLICATION_FACTOR)

# metadata for marksheet chunking
metadata_lock = Lock()
marksheet_rows = []  # will hold dicts with rn,name,isa,mse,ese,total
# --------------------------------------

# ---------- Helper functions ----------
def now_ms():
    return int(time.time() * 1000)

def start_exam_for_all():
    with students_lock:
        base = int(time.time())
        for i,s in students.items():
            s['start_time'] = base
            s['exam_running'] = True
            s['submitted_manual'] = False
            s['submitted_auto'] = False
            s['warnings'] = 0
            s['marks'] = 100

def cheating_loop():
    """Background thread: randomly pick a student every CHEAT_INTERVAL_SEC and mark cheating."""
    global detector_running
    while True:
        with detector_lock:
            if not detector_running:
                break
        # pick a random student whose exam is running
        with students_lock:
            running = [i for i,s in students.items() if s['exam_running']]
        if not running:
            time.sleep(1)
            continue
        sid = random.choice(running)
        apply_cheating(sid)
        time.sleep(CHEAT_INTERVAL_SEC)

def apply_cheating(sid):
    """Apply cheating warning: first reduces marks by 20%, second => terminate and marks=0."""
    with students_lock:
        s = students[sid]
        s['warnings'] += 1
        if s['warnings'] == 1:
            # reduce by 20% from current (should be 100 -> 80)
            s['marks'] = int(s['marks'] * 0.8)
        else:
            s['marks'] = 0
            s['exam_running'] = False
        print(f"[DETECTOR] Student {sid} warnings={s['warnings']} marks={s['marks']}")

def chunk_and_replicate_marksheet():
    """Prepare dummy marksheet and create chunks + replicate."""
    global marksheet_rows
    with metadata_lock:
        rows = []
        for i in range(NUM_STUDENTS):
            rows.append({
                'rn': i+1,
                'name': students[i]['name'],
                'isa': random.randint(10,30),
                'mse': random.randint(15,40),
                'ese': random.randint(30,70),
            })
        for r in rows:
            r['total'] = r['isa'] + r['mse'] + r['ese']
        marksheet_rows = rows
        meta = replica.chunk_and_replicate(rows)
        return meta

# ---------- Flask endpoints (API) ----------

@app.route('/')
def index():
    return send_from_directory('static', 'index.html')

@app.route('/api/state')
def api_state():
    """Return full state for admin UI (safe for demo)."""
    with students_lock:
        s_copy = {i: dict(v) for i,v in students.items()}
    with node_clocks_lock:
        clocks = dict(node_clocks)
    with ra_lock:
        ra = {'queue': list(ra_request_queue), 'in_cs': ra_in_cs}
    with deadlock_lock:
        d = dict(deadlock_sim)
    return jsonify({
        'students': s_copy,
        'detector_running': detector_running,
        'clocks': clocks,
        'ra': ra,
        'deadlock': d,
        'load_state': load_state
    })

# Start/Stop cheating detector
@app.route('/api/detector/start', methods=['POST'])
def api_detector_start():
    global detector_running, detector_thread
    with detector_lock:
        if detector_running:
            return jsonify({'ok': False, 'msg': 'Detector already running'})
        detector_running = True
        detector_thread = Thread(target=cheating_loop, daemon=True)
        detector_thread.start()
    return jsonify({'ok': True})

@app.route('/api/detector/stop', methods=['POST'])
def api_detector_stop():
    global detector_running
    with detector_lock:
        detector_running = False
    return jsonify({'ok': True})

# Teacher/Student get marks
@app.route('/api/marks/<int:student_id>')
def api_get_marks(student_id):
    with students_lock:
        s = students.get(student_id)
        if s is None:
            return jsonify({'ok': False}), 404
        return jsonify({'ok': True, 'student': s})

# Teacher download as Excel
@app.route('/api/marks/download')
def api_download_marks():
    # Make a proper Excel workbook using openpyxl
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "Marks"
    headers = ['id','name','warnings','marks','exam_running']
    ws.append(headers)
    with students_lock:
        for i in range(NUM_STUDENTS):
            s = students[i]
            ws.append([s['id'], s['name'], s['warnings'], s['marks'], s['exam_running']])
    # autosize columns
    for col in ws.columns:
        maxlen = 0
        idx = col[0].column
        for cell in col:
            v = str(cell.value) if cell.value is not None else ""
            if len(v) > maxlen:
                maxlen = len(v)
        ws.column_dimensions[get_column_letter(idx)].width = max(10, maxlen+2)
    mem = io.BytesIO()
    wb.save(mem)
    mem.seek(0)
    return send_file(mem, as_attachment=True, download_name='marks.xlsx', mimetype='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet')

# ---------- Berkeley clock sync ----------
@app.route('/api/berkeley/sync', methods=['POST'])
def api_berkeley_sync():
    payload = request.json or {}
    master_time = int(payload.get('master_time', now_ms()))
    # Master sends master_time; compute mean offset and set all nodes to master_time (simplified)
    with node_clocks_lock:
        # In true Berkeley, server polls nodes, computes offsets; here admin is master
        for k in node_clocks.keys():
            node_clocks[k] = master_time
    return jsonify({'ok': True, 'master_time': master_time, 'clocks': node_clocks})

# ---------- Ricart-Agrawala (simulated) ----------
@app.route('/api/ra/request', methods=['POST'])
def api_ra_request():
    """
    Client requests to enter CS. Payload: {node: 'teacher'/'student_X', ts: <int>}
    Server orders by (ts, node) and grant permits sequentially.
    Only teacher can modify marksheet - we'll simulate teacher writing and students reading.
    """
    global ra_in_cs
    data = request.json or {}
    node = data.get('node')
    ts = int(data.get('ts', now_ms()))
    with ra_lock:
        ra_request_queue.append((ts, node))
        ra_request_queue.sort(key=lambda x: (x[0], str(x[1])))
        # if nobody is in CS and this request is first, grant
        if ra_in_cs is None and ra_request_queue and ra_request_queue[0][1] == node:
            ra_in_cs = node
            ra_request_queue.pop(0)
            return jsonify({'ok': True, 'permit': True, 'granted_to': node})
    return jsonify({'ok': True, 'permit': False})

@app.route('/api/ra/release', methods=['POST'])
def api_ra_release():
    global ra_in_cs
    data = request.json or {}
    node = data.get('node')
    with ra_lock:
        if ra_in_cs == node:
            ra_in_cs = None
            # grant next if exists
            if ra_request_queue:
                next_ts, next_node = ra_request_queue.pop(0)
                ra_in_cs = next_node
                return jsonify({'ok': True, 'granted_to': next_node})
            return jsonify({'ok': True, 'granted_to': None})
    return jsonify({'ok': False, 'msg': 'release failed'})

# ---------- Deadlock simulation ----------
@app.route('/api/deadlock/simulate', methods=['POST'])
def api_deadlock_simulate():
    """
    Simulate 3-4 students running exam for 60s; resources: manual_submit DB and auto_submit DB.
    We'll trigger a scenario where one node attempts manual submit exactly at 60s while auto triggers too,
    and demonstrate prevention via ordering and detection: we implement prevention by ensuring auto-submission wins but manual marks saved if acquired lock first.
    """
    with deadlock_lock:
        if deadlock_sim['active']:
            return jsonify({'ok': False, 'msg': 'Already active'})
        nodes = random.sample(range(NUM_STUDENTS), 4)
        deadlock_sim['active'] = True
        deadlock_sim['nodes'] = nodes
        deadlock_sim['events'] = []
    # launch background thread to simulate
    def sim():
        locks = {n: {'manual': False, 'auto': False} for n in nodes}
        # simulate 60s window but compress time for demo: use 6 seconds instead of 60 for faster testing
        window = 6.0
        start = time.time()
        # random student will attempt manual at exact window
        special = random.choice(nodes)
        while time.time() - start < window:
            for n in nodes:
                # small chance of manual early submit
                if random.random() < 0.05:
                    locks[n]['manual'] = True
                    deadlock_lock.acquire()
                    deadlock_sim['events'].append({'time': time.time()-start, 'node': n, 'event': 'manual_submitted_early'})
                    deadlock_lock.release()
            time.sleep(0.2)
        # at exact window, all auto submissions triggered
        for n in nodes:
            locks[n]['auto'] = True
            deadlock_lock.acquire()
            deadlock_sim['events'].append({'time': window, 'node': n, 'event': 'auto_submitted'})
            deadlock_lock.release()
        # special: if both manual and auto for same node -> potential conflict; we show prevention by define ordering: manual wins if earlier, else auto wins.
        with deadlock_lock:
            results = []
            for n in nodes:
                manual = any(ev for ev in deadlock_sim['events'] if ev['node']==n and ev['event'].startswith('manual'))
                auto = any(ev for ev in deadlock_sim['events'] if ev['node']==n and ev['event'].startswith('auto'))
                if manual and auto:
                    # who came earlier -> we'll have tie condition; demonstrate prevention by timestamp order (manual wins if earlier)
                    results.append({'node': n, 'resolution': 'manual_saved_then_auto_ignored'})
                elif manual:
                    results.append({'node': n, 'resolution': 'manual_saved'})
                elif auto:
                    results.append({'node': n, 'resolution': 'auto_saved'})
            deadlock_sim['events'].append({'time': window+0.1, 'resolution': results})
            deadlock_sim['active'] = False
    Thread(target=sim, daemon=True).start()
    return jsonify({'ok': True, 'nodes': deadlock_sim['nodes']})

# ---------- Load balancer simulation ----------
@app.route('/api/loadbomb', methods=['POST'])
def api_loadbomb():
    """
    Bombard server with N simulated submission requests.
    Main capacity = MAIN_SERVER_CAPACITY; when main reaches threshold, start spilling to backups.
    """
    data = request.json or {}
    n = int(data.get('n', 15))
    assigned = {'main': [], 'backup1': [], 'backup2': []}
    main_cap = MAIN_SERVER_CAPACITY
    threshold = int(LOAD_BALANCER_THRESHOLD * main_cap)
    for i in range(n):
        # simulate request id i
        if len(assigned['main']) < main_cap:
            assigned['main'].append(i)
            # once main hits threshold, next requests will be considered for backups
            continue
        else:
            # pick backup with least load
            b = min(['backup1','backup2'], key=lambda k: len(assigned[k]))
            assigned[b].append(i)
    # store in global for UI
    load_state['main'] = assigned['main']
    load_state['backup1'] = assigned['backup1']
    load_state['backup2'] = assigned['backup2']
    return jsonify({'ok': True, 'assigned': assigned})

# ---------- Replication endpoints ----------
@app.route('/api/replica/prepare', methods=['POST'])
def api_replica_prepare():
    # chunk and replicate current dummy marksheet
    meta = chunk_and_replicate_marksheet()
    return jsonify({'ok': True, 'metadata': meta})

@app.route('/api/replica/read/<chunk_id>')
def api_replica_read(chunk_id):
    data = replica.read(chunk_id)
    if data is None:
        return jsonify({'ok': False}), 404
    return jsonify({'ok': True, 'chunk': data})

@app.route('/api/replica/write/<chunk_id>', methods=['POST'])
def api_replica_write(chunk_id):
    new_chunk = request.json.get('chunk')
    if new_chunk is None:
        return jsonify({'ok': False, 'msg': 'no chunk'})
    ok = replica.write(chunk_id, new_chunk)
    return jsonify({'ok': ok})

# ---------- Utilities for frontend ----------
@app.route('/static/<path:p>')
def static_files(p):
    return send_from_directory('static', p)

# ---------- Start everything ----------
if __name__ == '__main__':
    # initialize exam start times
    start_exam_for_all()
    print("Starting Flask server on http://0.0.0.0:8000")
    app.run(host='0.0.0.0', port=8000, debug=True, threaded=True)
