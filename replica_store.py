# replica_store.py
"""
Simple in-memory replica store that simulates 5 machines (r1..r5), chunking and replication.
"""

class ReplicaStore:
    def __init__(self, chunk_size=7, rf=3):
        self.chunk_size = chunk_size
        self.rf = rf
        # simulate machines r1..r5
        self.nodes = {f'r{i}': {} for i in range(1,6)}
        self.metadata = {}  # chunk_id -> [locations]

    def chunk_and_replicate(self, rows):
        # rows: list of dicts (marksheet)
        chunks = [rows[i:i+self.chunk_size] for i in range(0, len(rows), self.chunk_size)]
        for idx, chunk in enumerate(chunks):
            cid = f'chunk_{idx}'
            # choose first rf nodes (deterministic for simplicity)
            locs = list(self.nodes.keys())[:self.rf]
            self.metadata[cid] = locs
            for node in locs:
                # store a shallow copy
                self.nodes[node][cid] = [dict(r) for r in chunk]
        return self.metadata

    def read(self, chunk_id):
        locs = self.metadata.get(chunk_id, [])
        for l in locs:
            if chunk_id in self.nodes[l]:
                return self.nodes[l][chunk_id]
        return None

    def write(self, chunk_id, new_chunk):
        locs = self.metadata.get(chunk_id, [])
        for l in locs:
            self.nodes[l][chunk_id] = [dict(r) for r in new_chunk]
        return True
