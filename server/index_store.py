"""
IndexStore: FAISS index + JSON metadata storage
Supports multiple named profiles (separate folders).
Each profile has fixed_size and structure indexes.
"""
import json
import os
import shutil
import time
import numpy as np
import faiss

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
PROFILES_DIR = os.path.join(BASE_DIR, "rag", "data", "profiles")
UPLOADS_DIR = os.path.join(BASE_DIR, "rag", "uploads")
os.makedirs(PROFILES_DIR, exist_ok=True)
os.makedirs(UPLOADS_DIR, exist_ok=True)

DIM = 768  # nomic-embed-text dimension


class ProfileIndex:
    """One profile = one folder with two FAISS indexes + metadata."""

    def __init__(self, name):
        self.name = name
        self.dir = os.path.join(PROFILES_DIR, name)
        os.makedirs(self.dir, exist_ok=True)

        self.fixed_index = None
        self.struct_index = None
        self.fixed_meta = []
        self.struct_meta = []
        self.files_index = {}

        self._load()

    def _path(self, filename):
        return os.path.join(self.dir, filename)

    def _load(self):
        fp = self._path("fixed.index")
        sp = self._path("struct.index")
        if os.path.exists(fp):
            self.fixed_index = faiss.read_index(fp)
        if os.path.exists(sp):
            self.struct_index = faiss.read_index(sp)
        if os.path.exists(self._path("fixed_meta.json")):
            with open(self._path("fixed_meta.json"), "r", encoding="utf-8") as f:
                self.fixed_meta = json.load(f)
        if os.path.exists(self._path("struct_meta.json")):
            with open(self._path("struct_meta.json"), "r", encoding="utf-8") as f:
                self.struct_meta = json.load(f)
        if os.path.exists(self._path("files_index.json")):
            with open(self._path("files_index.json"), "r", encoding="utf-8") as f:
                self.files_index = json.load(f)

    def _ensure_index(self, strategy):
        if strategy == "fixed_size":
            if self.fixed_index is None:
                self.fixed_index = faiss.IndexFlatIP(DIM)
        elif strategy == "structure":
            if self.struct_index is None:
                self.struct_index = faiss.IndexFlatIP(DIM)

    def add_embeddings(self, chunks, embeddings, strategy):
        if not chunks or not embeddings:
            return
        self._ensure_index(strategy)
        matrix = np.array(embeddings, dtype=np.float32)
        faiss.normalize_L2(matrix)
        if strategy == "fixed_size":
            self.fixed_index.add(matrix)
            self.fixed_meta.extend(chunks)
        elif strategy == "structure":
            self.struct_index.add(matrix)
            self.struct_meta.extend(chunks)

    def search(self, query_embedding, strategy, top_k=5):
        self._ensure_index(strategy)
        idx = self.fixed_index if strategy == "fixed_size" else self.struct_index
        meta = self.fixed_meta if strategy == "fixed_size" else self.struct_meta
        if idx.ntotal == 0:
            return []
        query_vec = np.array([query_embedding], dtype=np.float32)
        faiss.normalize_L2(query_vec)
        k = min(top_k, idx.ntotal)
        scores, indices = idx.search(query_vec, k)
        results = []
        for i, idx_i in enumerate(indices[0]):
            if idx_i < len(meta):
                chunk = dict(meta[idx_i])
                chunk["score"] = float(scores[0][i])
                results.append(chunk)
        return results

    def register_file(self, filename, size, chunks_fixed=0, chunks_struct=0):
        if filename not in self.files_index:
            self.files_index[filename] = {
                "file_id": len(self.files_index) + 1,
                "filename": filename,
                "date": time.strftime("%Y-%m-%d %H:%M:%S"),
                "size": size,
                "chunks_fixed": 0,
                "chunks_struct": 0,
            }
        self.files_index[filename]["chunks_fixed"] += chunks_fixed
        self.files_index[filename]["chunks_struct"] += chunks_struct
        self.files_index[filename]["size"] = size

    def get_stats(self):
        f_total = self.fixed_index.ntotal if self.fixed_index else 0
        s_total = self.struct_index.ntotal if self.struct_index else 0
        return {
            "profile": self.name,
            "total_files": len(self.files_index),
            "fixed_size": {"total_chunks": f_total},
            "structure": {"total_chunks": s_total},
            "files": self.files_index,
        }

    def get_files_list(self):
        return list(self.files_index.values())

    def save(self):
        if self.fixed_index and self.fixed_index.ntotal > 0:
            faiss.write_index(self.fixed_index, self._path("fixed.index"))
        if self.struct_index and self.struct_index.ntotal > 0:
            faiss.write_index(self.struct_index, self._path("struct.index"))
        with open(self._path("fixed_meta.json"), "w", encoding="utf-8") as f:
            json.dump(self.fixed_meta, f, ensure_ascii=False, indent=2)
        with open(self._path("struct_meta.json"), "w", encoding="utf-8") as f:
            json.dump(self.struct_meta, f, ensure_ascii=False, indent=2)
        with open(self._path("files_index.json"), "w", encoding="utf-8") as f:
            json.dump(self.files_index, f, ensure_ascii=False, indent=2)

    def delete(self):
        shutil.rmtree(self.dir)


class IndexStore:
    """Manages multiple profiles. One profile is active at a time."""

    def __init__(self):
        self.active_profile_name = "default"
        self.profile = None
        self._init_default()

    def _init_default(self):
        """Ensure default profile exists."""
        self.load_profile("default")

    def list_profiles(self):
        """Scan profiles directory, return list of profile names."""
        if not os.path.exists(PROFILES_DIR):
            return []
        return [d for d in os.listdir(PROFILES_DIR)
                if os.path.isdir(os.path.join(PROFILES_DIR, d))]

    def load_profile(self, name):
        """Switch to a named profile. Creates if not exists."""
        self.active_profile_name = name
        self.profile = ProfileIndex(name)

    def delete_profile(self, name):
        """Delete a profile folder. Cannot delete active profile."""
        if name == self.active_profile_name:
            return False
        p = ProfileIndex(name)
        p.delete()
        return True

    def get_active_name(self):
        return self.active_profile_name

    # --- delegate to active profile ---
    def add_embeddings(self, chunks, embeddings, strategy):
        return self.profile.add_embeddings(chunks, embeddings, strategy)

    def search(self, query_embedding, strategy, top_k=5):
        return self.profile.search(query_embedding, strategy, top_k)

    def register_file(self, filename, size, chunks_fixed=0, chunks_struct=0):
        return self.profile.register_file(filename, size, chunks_fixed, chunks_struct)

    def get_stats(self):
        return self.profile.get_stats()

    def get_files_list(self):
        return self.profile.get_files_list()

    def save(self):
        return self.profile.save()