# Online Exam Proctoring — Distributed Systems Demo (Flask + HTML/CSS/JS)

## Files
- `app.py` — Flask server implementing all simulation endpoints and background threads.
- `replica_store.py` — chunking + replication simulation (in-memory).
- `static/index.html`, `static/styles.css`, `static/app.js` — frontend (Admin / Teacher / Student).
- `requirements.txt` — Python packages.
- `README.md` — this file.

## Features implemented
1. Random cheating detector:
   - Admin can start/stop. Every 7 seconds a random running student is selected.
   - 1st warning => marks reduced by 20% (100->80). 2nd => marks set to 0 and exam terminated.
   - Exam duration defaults to 120s (start times are tracked).

2. Teacher & Student views:
   - Teacher can view marks, download Excel (`marks.xlsx`) after/anytime.
   - Student can query their individual marks.

3. Berkeley clock synchronization:
   - Admin supplies master time; all simulated node clocks set to master.

4. Ricart–Agrawala:
   - Simulated RA request/release endpoints; server orders requests by (ts,node) and grants mutual exclusion.

5. Deadlock simulation & prevention:
   - Simulate a scenario with manual and auto submissions; logically demonstrate prevention by ordering.

6. Load balancer simulation:
   - Main server capacity 10; at 80% threshold spills to 2 backups.

7. Replication (chunking + RF):
   - Marksheet chunked (chunk_size=7) and replicated across simulated nodes (r1..r5) with replication factor 3.

## Quick start
1. Create a virtualenv (recommended).
2. `pip install -r requirements.txt`
3. `python app.py`
4. Open `http://localhost:8000` in your browser.

## Notes / Next improvements
- Everything is in-memory for clarity and ease of grading. You can easily swap persistent storage (Postgres).
- Ricart–Agrawala is implemented as a central coordinator simulation; if you need full distributed RPC between processes, I can convert each client into a separate process that exchanges gRPC messages.
- Deadlock timing is compressed for demo (6s instead of 60s) to speed up testing; change in `app.py` if you want real-time behaviour.
- Replica meta is deterministic (first rf nodes), but can be randomized.

If you'd like, I can:
- Convert RA to real gRPC peer-to-peer across multiple processes.
- Add animations/visual timeline for events on the admin UI.
- Integrate a simple persistent DB (SQLite/Postgres) and run multiple worker processes to better demo replication.

Tell me which of those (if any) you want next and I’ll provide the updated files. 👍
