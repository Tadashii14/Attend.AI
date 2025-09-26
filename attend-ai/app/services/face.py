from __future__ import annotations

import io
from functools import lru_cache
from typing import Optional, Tuple

import numpy as np


def _lazy_imports():
    import onnxruntime as ort  # type: ignore
    import insightface  # type: ignore
    import cv2  # type: ignore
    return ort, insightface, cv2


@lru_cache(maxsize=1)
def get_insightface_model():
    ort, insightface, _cv2 = _lazy_imports()
    providers = ["CPUExecutionProvider"]
    model = insightface.app.FaceAnalysis(name="buffalo_l", providers=providers)
    model.prepare(ctx_id=0, det_size=(640, 640))
    return model


def _read_image_from_bytes(image_bytes: bytes) -> Optional[np.ndarray]:
    try:
        import cv2  # type: ignore

        image_array = np.frombuffer(image_bytes, dtype=np.uint8)
        image = cv2.imdecode(image_array, cv2.IMREAD_COLOR)
        return image
    except Exception:
        return None


def compute_face_embedding(image_bytes: bytes) -> Optional[np.ndarray]:
    image = _read_image_from_bytes(image_bytes)
    if image is None:
        return None
    model = get_insightface_model()
    faces = model.get(image)
    if not faces:
        return None
    # Use the largest face
    face = max(faces, key=lambda f: (f.bbox[2] - f.bbox[0]) * (f.bbox[3] - f.bbox[1]))
    emb = face.normed_embedding
    if emb is None:
        return None
    return np.array(emb, dtype=np.float32)


def cosine_similarity(a: np.ndarray, b: np.ndarray) -> float:
    a_norm = a / (np.linalg.norm(a) + 1e-8)
    b_norm = b / (np.linalg.norm(b) + 1e-8)
    return float(np.dot(a_norm, b_norm))


