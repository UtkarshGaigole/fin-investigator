"""Near-duplicate detection with MinHash and LSH, from scratch (standard library only; requirement A3).

Shingles. A text is normalised (lower case, whitespace collapsed) and turned into the set of its k-word
shingles (k = 5): "a b c d e f" -> {"a b c d e", "b c d e f"}. Two texts are compared by the Jaccard
similarity of their shingle sets, J(A, B) = |A ∩ B| / |A ∪ B|. Each shingle is hashed to a 64-bit number x
(blake2b), reduced below the prime p = 2^61 - 1.

Why P(min-hashes equal) = J. Take a random permutation π of all possible shingles and let
h(S) = min over x in S of π(x). Look at the element of A ∪ B that π puts first. Every element of A ∪ B is
equally likely to be that first one. h(A) = h(B) exactly when it lies in A ∩ B: if it is in both sets it is
the minimum of both; if it is in only one set, that set's minimum is smaller than anything in the other set.
So P(h(A) = h(B)) = |A ∩ B| / |A ∪ B| = J(A, B).
A true random permutation of 2^61 values cannot be stored, so each of the n = 128 "permutations" is a
universal hash h_i(x) = (a_i·x + b_i) mod p, with a_i, b_i drawn once from a fixed seed. These behave close
enough to random permutations for the argument above (approximately min-wise independent).

Signature and estimate. The signature of S is [min h_1(S), ..., min h_n(S)]. Each position agrees with
probability J, independently across hash functions, so the share of equal positions is an unbiased
estimate of J with standard error sqrt(J(1 - J) / n): at most 0.044 for n = 128.

LSH. Comparing every pair is quadratic. The signature is cut into b = 32 bands of r = 4 rows; two items
become a candidate pair if all 4 rows of at least one band are equal. For similarity s,
P(candidate) = 1 - (1 - s^r)^b: 1.0000 at s = 0.8, 0.87 at s = 0.5, 0.23 at s = 0.3. The S-curve's midpoint
is (1/b)^(1/r) = 0.42, well below the threshold 0.8, so true near-duplicates are almost never missed; the
candidates are then kept only if their estimated J reaches the threshold.

Documents: containment, all pairs. A filing and the annual-report PDF that wraps it share most of the
filing's text, but the PDF adds pages, so their Jaccard is low (Apple 10-K HTML vs PDF: 0.49). At document
level the measure is therefore containment, the share of the smaller set found in the larger:
C = |A ∩ B| / min(|A|, |B|). From |A ∪ B| = (|A| + |B|) / (1 + J) it follows that
|A ∩ B| = J (|A| + |B|) / (1 + J), so C is estimated from the MinHash estimate of J and the two set sizes
(stored with the signature). LSH is tuned to Jaccard and would miss such pairs, and there are only a few dozen
documents, so every document pair is compared. Chunks use LSH and Jaccard, as above.

Store and increments (requirement A7). Signatures are saved in minhash_signatures; detect() only signs items
without a signature and compares those against everything already signed, so adding a document costs work
for that document only. Pairs at or above the threshold (documents: containment; chunks: Jaccard) go to
near_duplicates(id_a, id_b, level, jaccard_estimate, containment_estimate), id_a < id_b. Chunk pairs are only kept across different documents (overlapping chunks of one document are
not repeats).
"""
from __future__ import annotations

import hashlib
import random
from array import array
from collections import defaultdict
from itertools import combinations

P = (1 << 61) - 1


def normalise(text: str) -> str:
    return " ".join(text.lower().split())


def shingles(text: str, k: int = 5) -> set[int]:
    """Hashed k-word shingles of the normalised text; a text shorter than k words is one shingle."""
    words = normalise(text).split()
    grams = [" ".join(words[i:i + k]) for i in range(max(len(words) - k + 1, 1))] if words else []
    return {int.from_bytes(hashlib.blake2b(g.encode(), digest_size=8).digest(), "big") % P for g in grams}


def jaccard(a: set, b: set) -> float:
    return len(a & b) / len(a | b) if a or b else 1.0


class MinHasher:
    def __init__(self, num_hashes: int = 128, seed: int = 42, shingle_words: int = 5):
        rng = random.Random(seed)
        self.k = shingle_words
        self.params = [(rng.randrange(1, P), rng.randrange(0, P)) for _ in range(num_hashes)]

    def signature(self, text: str) -> tuple[list[int] | None, int]:
        """(signature, number of shingles); signature None for a text without words (nothing to compare)."""
        xs = shingles(text, self.k)
        if not xs:
            return None, 0
        return [min((a * x + b) % P for x in xs) for a, b in self.params], len(xs)


def estimate(sig_a: list[int], sig_b: list[int]) -> float:
    return sum(x == y for x, y in zip(sig_a, sig_b)) / len(sig_a)


def containment(j: float, n_a: int, n_b: int) -> float:
    """|A ∩ B| / min(|A|, |B|) from Jaccard j and the set sizes (capped at 1: j is an estimate)."""
    return min(1.0, j * (n_a + n_b) / (1 + j) / min(n_a, n_b))


def shares_band(sig_a: list[int], sig_b: list[int], bands: int, rows: int) -> bool:
    """True if LSH makes the two a candidate pair: all rows of at least one band are equal."""
    return any(sig_a[i * rows:(i + 1) * rows] == sig_b[i * rows:(i + 1) * rows] for i in range(bands))


def lsh_candidates(sigs: dict[int, list[int]], new: set[int], bands: int, rows: int) -> set[tuple[int, int]]:
    """Pairs (lower id first) that share at least one band and include at least one new item."""
    buckets: dict[tuple, list[int]] = defaultdict(list)
    for item, sig in sigs.items():
        for band in range(bands):
            buckets[(band, *sig[band * rows:(band + 1) * rows])].append(item)
    pairs = set()
    for members in buckets.values():
        if len(members) > 1 and any(m in new for m in members):
            pairs.update((min(x, y), max(x, y)) for x, y in combinations(members, 2) if x in new or y in new)
    return pairs


ITEMS = {  # level -> (id, text, doc_id) of every item that can be compared
    "document": "SELECT doc_id, COALESCE(text, (SELECT group_concat(text, ' ') FROM chunks c "
                "WHERE c.doc_id = d.doc_id)), doc_id FROM documents d WHERE file_format != 'xbrl_json'",
    "chunk": "SELECT chunk_id, text, doc_id FROM chunks",
}


def detect(store, hasher: MinHasher, threshold: float = 0.8, bands: int = 32, rows: int = 4,
           levels: tuple[str, ...] = ("document", "chunk")) -> dict[str, int]:
    """Sign every item that has no signature yet, compare it with all signed items, store near-duplicates.
    Returns the number of new pairs per level."""
    if bands * rows != len(hasher.params):
        raise ValueError(f"bands x rows = {bands * rows}, but there are {len(hasher.params)} hash functions")
    conn = store.conn  # tables: see store/metadata_store.py
    added = {}
    for level in levels:
        doc_of, sigs, sizes = {}, {}, {}
        signed = {item: (blob, n) for item, blob, n in conn.execute(
            "SELECT item_id, signature, n_shingles FROM minhash_signatures WHERE level = ?", (level,))}
        new, to_store = set(), []
        for item, text, doc_id in conn.execute(ITEMS[level]).fetchall():
            doc_of[item] = doc_id
            if item in signed:
                blob, sizes[item] = signed[item]
                if blob:
                    sigs[item] = list(array("Q", blob))
                continue
            sig, sizes[item] = hasher.signature(text or "")
            to_store.append((level, item, array("Q", sig).tobytes() if sig else None, sizes[item]))
            if sig:
                sigs[item] = sig
                new.add(item)
        if level == "document":  # all pairs with a new document (see the docstring)
            candidates = {(min(a, b), max(a, b)) for a in new for b in sigs if a != b}
        else:
            candidates = lsh_candidates(sigs, new, bands, rows)
        rows_out = []
        for a, b in candidates:
            if level == "chunk" and doc_of[a] == doc_of[b]:
                continue
            j = estimate(sigs[a], sigs[b])
            c = containment(j, sizes[a], sizes[b])
            if (c if level == "document" else j) >= threshold:
                rows_out.append((a, b, level, j, c))
        with conn:  # signatures and their pairs are saved together
            conn.executemany("INSERT INTO minhash_signatures VALUES (?, ?, ?, ?)", to_store)
            conn.executemany("INSERT OR REPLACE INTO near_duplicates VALUES (?, ?, ?, ?, ?)", rows_out)
        added[level] = len(rows_out)
    return added


def detect_with_config(store, cfg: dict) -> dict[str, int]:
    """detect() with the settings of config.yaml's dedup section."""
    hasher = MinHasher(cfg["num_hashes"], cfg["seed"], cfg["shingle_words"])
    return detect(store, hasher, cfg["threshold"], cfg["bands"], cfg["rows"])
