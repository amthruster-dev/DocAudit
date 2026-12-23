"""Document library: persistent storage of known document types.

Each stored document type ("template") has:
  - a blank (unfilled) reference image
  - a fully-completed reference image
  - a fingerprint (perceptual hash + ORB descriptors) used to recognize
    that same document type when a new scan comes in

Library data lives under a user data directory so it persists across runs:
  Windows: %APPDATA%/DocAudit/library
  Linux/Mac (dev): ~/.docaudit/library
"""

import os
import json
import shutil
import uuid
from datetime import datetime

import cv2
import numpy as np


def get_library_root():
    appdata = os.environ.get("APPDATA")
    if appdata:
        root = os.path.join(appdata, "DocAudit", "library")
    else:
        root = os.path.join(os.path.expanduser("~"), ".docaudit", "library")
    os.makedirs(root, exist_ok=True)
    return root


def _phash(image, hash_size=16):
    """Perceptual hash (DCT-based) for fast whole-image similarity comparison."""
    gray = cv2.cvtColor(image, cv2.COLOR_BGR2GRAY)
    resized = cv2.resize(gray, (hash_size * 4, hash_size * 4), interpolation=cv2.INTER_AREA)
    dct = cv2.dct(np.float32(resized))
    dct_low = dct[:hash_size, :hash_size]
    median = np.median(dct_low)
    bits = (dct_low > median).flatten()
    return np.packbits(bits).tobytes()


def _hamming_distance(hash1, hash2):
    b1 = np.frombuffer(hash1, dtype=np.uint8)
    b2 = np.frombuffer(hash2, dtype=np.uint8)
    xor = np.bitwise_xor(b1, b2)
    return int(np.unpackbits(xor).sum())


class DocumentEntry:
    def __init__(self, doc_id, name, blank_path, filled_path, phash_hex, created):
        self.doc_id = doc_id
        self.name = name
        self.blank_path = blank_path
        self.filled_path = filled_path
        self.phash_hex = phash_hex
        self.created = created

    def to_dict(self):
        return {
            "doc_id": self.doc_id,
            "name": self.name,
            "blank_path": self.blank_path,
            "filled_path": self.filled_path,
            "phash": self.phash_hex,
            "created": self.created,
        }

    @staticmethod
    def from_dict(d):
        return DocumentEntry(
            d["doc_id"], d["name"], d["blank_path"], d["filled_path"],
            d["phash"], d.get("created", "")
        )


class DocumentLibrary:
    def __init__(self, root=None):
        self.root = root or get_library_root()
        self.index_path = os.path.join(self.root, "index.json")
        self.entries = []
        self._load()

    def _load(self):
        if os.path.exists(self.index_path):
            with open(self.index_path, "r", encoding="utf-8") as f:
                data = json.load(f)
            self.entries = [DocumentEntry.from_dict(d) for d in data]
        else:
            self.entries = []

    def _save(self):
        with open(self.index_path, "w", encoding="utf-8") as f:
            json.dump([e.to_dict() for e in self.entries], f, indent=2)

    def add_document(self, name, blank_image_path, filled_image_path):
        """Store a new document type (blank + filled reference) in the library."""
        doc_id = str(uuid.uuid4())[:8]
        doc_dir = os.path.join(self.root, doc_id)
        os.makedirs(doc_dir, exist_ok=True)

        blank_ext = os.path.splitext(blank_image_path)[1] or ".png"
        filled_ext = os.path.splitext(filled_image_path)[1] or ".png"
        blank_dest = os.path.join(doc_dir, "blank" + blank_ext)
        filled_dest = os.path.join(doc_dir, "filled" + filled_ext)

        shutil.copy2(blank_image_path, blank_dest)
        shutil.copy2(filled_image_path, filled_dest)

        blank_img = cv2.imread(blank_dest)
        phash = _phash(blank_img).hex()

        entry = DocumentEntry(
            doc_id, name, blank_dest, filled_dest, phash,
            datetime.now().isoformat(timespec="seconds")
        )
        self.entries.append(entry)
        self._save()
        return entry

    def remove_document(self, doc_id):
        entry = self.get(doc_id)
        if entry is None:
            return
        doc_dir = os.path.join(self.root, doc_id)
        if os.path.isdir(doc_dir):
            shutil.rmtree(doc_dir, ignore_errors=True)
        self.entries = [e for e in self.entries if e.doc_id != doc_id]
        self._save()

    def get(self, doc_id):
        for e in self.entries:
            if e.doc_id == doc_id:
                return e
        return None

    def list_documents(self):
        return list(self.entries)

    def match(self, target_image, max_distance=22):
        """Find the stored document type that best matches target_image.

        Returns (DocumentEntry or None, distance). A None result means no
        stored document was similar enough (likely a document type that
        hasn't been added to the library yet).
        """
        if not self.entries:
            return None, None

        target_hash = _phash(target_image)
        best_entry = None
        best_distance = None

        for entry in self.entries:
            stored_hash = bytes.fromhex(entry.phash_hex)
            distance = _hamming_distance(target_hash, stored_hash)
            if best_distance is None or distance < best_distance:
                best_distance = distance
                best_entry = entry

        if best_distance is not None and best_distance <= max_distance:
            return best_entry, best_distance
        return None, best_distance
