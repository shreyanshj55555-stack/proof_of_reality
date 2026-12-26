"""Lightweight 64-bit DCT perceptual hashing (pHash) using OpenCV and NumPy.

Important distinction:
- SHA-256 identifies EXACT bytes (one changed bit gives a completely different hash).
- pHash estimates VISUAL SIMILARITY (resized or re-compressed copies of the same
  picture often produce a small Hamming distance, even though their SHA-256 hashes
  are completely different).
"""

from __future__ import annotations

import cv2
import numpy as np
from PIL import Image

PHASH_HEX_LENGTH = 16  # 64 bits = 16 hex chars


def compute_phash(image: Image.Image) -> str:
    """Compute a 64-bit DCT perceptual hash (16-char lowercase hex string)."""
    grayscale = image.convert("L").resize((32, 32), Image.Resampling.LANCZOS)
    pixels = np.asarray(grayscale, dtype=np.float32)

    dct = cv2.dct(pixels)
    low_freq = dct[:8, :8]

    # Exclude the DC component [0, 0] (average brightness) from the median threshold
    # so overall brightness shifts do not dominate the hash.
    ac_terms = low_freq.flatten()[1:]
    median_val = float(np.median(ac_terms))

    bits = (low_freq > median_val).flatten()
    value = 0
    for bit in bits:
        value = (value << 1) | int(bool(bit))
    return f"{value:016x}"


def hamming_distance(hash_a: str, hash_b: str) -> int:
    """Return the bit-level Hamming distance (0..64) between two 64-bit hex pHashes.

    Intended for future Truth Trail visual-similarity comparison.
    """
    a = hash_a.strip().lower()
    b = hash_b.strip().lower()
    if len(a) != PHASH_HEX_LENGTH or len(b) != PHASH_HEX_LENGTH:
        raise ValueError(f"Perceptual hashes must be {PHASH_HEX_LENGTH}-character hex strings.")
    try:
        xor_val = int(a, 16) ^ int(b, 16)
    except ValueError as exc:
        raise ValueError("Perceptual hashes must contain valid hexadecimal characters.") from exc
    return xor_val.bit_count()


def describe_hamming_distance(distance: int) -> str:
    """Return a cautious plain-language interpretation of a pHash Hamming distance."""
    if distance == 0:
        return "Identical perceptual hash (very similar or identical visual layout)."
    if distance <= 5:
        return "Very small difference (consistent with resizing, re-saving, or minor compression changes)."
    if distance <= 10:
        return "Moderate similarity (worth visual side-by-side review; not proof of same source)."
    return "Substantial difference (likely visually distinct images or heavy cropping/editing)."
