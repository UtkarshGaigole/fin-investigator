"""Near-duplicate detection (MinHash + LSH): run it on the store and check it without hand labels.

    python scripts/eval_dedup.py [--rebuild]

1. Detection: signs every document and chunk that has no signature yet (all of them with --rebuild, which
   first empties both tables), stores pairs in near_duplicates; prints pair counts and run time.
2. Planted duplicates: 50 random chunks, 5% of their words replaced by random corpus words. Recall = share
   whose original is found (LSH candidate with Jaccard estimate >= threshold). With 5-word shingles one changed
   word breaks up to 5 shingles, so the expected Jaccard is about 0.95^5 / (2 - 0.95^5) = 0.63, below 0.8:
   recall at the threshold is expected to be low. Also printed: LSH candidate recall (found before the
   threshold) and the exact Jaccard of the planted pairs.
3. Accuracy of the estimate: exact Jaccard vs MinHash estimate on 200 random LSH candidate chunk pairs.
4. Known case: the Apple 10-K (HTML) and the Apple annual report PDF of the same year must be a document pair.
Nothing planted is written to the store.
"""
from __future__ import annotations

import random
import statistics
import sys
import time
from array import array
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from investigator.config import load_config  # noqa: E402
from investigator.dedup.minhash import (MinHasher, detect, estimate, jaccard, lsh_candidates,  # noqa: E402
                                        shares_band, shingles)
from investigator.store.metadata_store import MetadataStore  # noqa: E402

SEED = 42


def main() -> None:
    cfg = load_config()
    dd = cfg["dedup"]
    store = MetadataStore(cfg["paths"]["database"])
    conn = store.conn
    hasher = MinHasher(dd["num_hashes"], dd["seed"], dd["shingle_words"])
    k, thr, bands, rows = dd["shingle_words"], dd["threshold"], dd["bands"], dd["rows"]

    if "--rebuild" in sys.argv:
        with conn:
            conn.execute("DELETE FROM near_duplicates")
            conn.execute("DELETE FROM minhash_signatures")
    t0 = time.perf_counter()
    added = detect(store, hasher, thr, bands, rows)
    seconds = time.perf_counter() - t0
    n_docs = conn.execute("SELECT COUNT(*) FROM near_duplicates WHERE level = 'document'").fetchone()[0]
    n_chunks = conn.execute("SELECT COUNT(*) FROM near_duplicates WHERE level = 'chunk'").fetchone()[0]
    print(f"Detection: {seconds:.1f} s (new pairs {added}; 128 hashes, {bands} bands x {rows} rows, "
          f"threshold {thr}: documents by containment, chunks by Jaccard)")
    print(f"Near-duplicate document pairs: {n_docs}")
    print(f"Near-duplicate chunk pairs (across documents): {n_chunks}")
    name = {r[0]: f"{r[1]} {r[2]} {r[3] or ''}".strip() for r in conn.execute(
        "SELECT doc_id, ticker, form_type, period_of_report FROM documents")}
    for a, b, j, c in conn.execute("SELECT id_a, id_b, jaccard_estimate, containment_estimate FROM near_duplicates "
                                   "WHERE level = 'document' ORDER BY containment_estimate DESC"):
        print(f"  containment {c:.2f}  Jaccard {j:.2f}  {name[a]}  |  {name[b]}")

    texts = {cid: (text, doc) for cid, text, doc in conn.execute("SELECT chunk_id, text, doc_id FROM chunks")}
    sigs = {i: list(array("Q", b)) for i, b in conn.execute(
        "SELECT item_id, signature FROM minhash_signatures WHERE level = 'chunk' AND signature IS NOT NULL")}

    # 2. planted duplicates
    rng = random.Random(SEED)
    vocab = [w for cid in rng.sample(sorted(texts), 300) for w in texts[cid][0].split()]
    originals = rng.sample([c for c in sorted(sigs) if len(texts[c][0].split()) >= 100], 50)
    t1 = time.perf_counter()
    found = candidate = 0
    planted_j = []
    for orig in originals:
        words = texts[orig][0].split()
        for i in rng.sample(range(len(words)), max(1, round(0.05 * len(words)))):
            new = rng.choice(vocab)
            while new == words[i]:
                new = rng.choice(vocab)
            words[i] = new
        copy_text = " ".join(words)
        planted_j.append(jaccard(shingles(texts[orig][0], k), shingles(copy_text, k)))
        sig, _ = hasher.signature(copy_text)
        is_candidate = shares_band(sig, sigs[orig], bands, rows)  # what LSH would decide for this pair
        candidate += is_candidate
        found += is_candidate and estimate(sig, sigs[orig]) >= thr
    print(f"\nPlanted duplicates (50 chunks, 5% of words changed; {time.perf_counter() - t1:.1f} s):")
    print(f"  exact Jaccard of the planted pairs: mean {statistics.mean(planted_j):.3f} "
          f"[{min(planted_j):.3f}-{max(planted_j):.3f}] (expected ~0.63)")
    print(f"  recall at threshold {thr}: {found}/50 = {found / 50:.2f}")
    print(f"  LSH candidate recall (before the threshold): {candidate}/50 = {candidate / 50:.2f}")

    # 3. estimate vs exact on random candidate pairs
    all_pairs = sorted(p for p in lsh_candidates(sigs, set(sigs), bands, rows) if texts[p[0]][1] != texts[p[1]][1])
    sample = rng.sample(all_pairs, min(200, len(all_pairs)))
    errors = []
    for a, b in sample:
        exact = jaccard(shingles(texts[a][0], k), shingles(texts[b][0], k))
        errors.append(estimate(sigs[a], sigs[b]) - exact)
    print(f"\nEstimate vs exact Jaccard, {len(sample)} random LSH candidate pairs (of {len(all_pairs)}):")
    print(f"  mean abs error {statistics.mean(abs(e) for e in errors):.3f}, max {max(abs(e) for e in errors):.3f}, "
          f"within ±0.1: {sum(abs(e) <= 0.1 for e in errors)}/{len(errors)}, mean error (bias) "
          f"{statistics.mean(errors):+.3f}")

    # 4. known case: Apple 10-K HTML vs the annual report PDF of the same year
    html, pdf = (conn.execute(f"SELECT doc_id, period_of_report FROM documents WHERE ticker = 'AAPL' AND {w} "
                              "ORDER BY period_of_report DESC LIMIT 1").fetchone()
                 for w in ("form_type = '10-K' AND file_format = 'html'", "file_format = 'pdf'"))
    row = conn.execute("SELECT jaccard_estimate, containment_estimate FROM near_duplicates WHERE level = 'document' "
                       "AND id_a = ? AND id_b = ?", (min(html[0], pdf[0]), max(html[0], pdf[0]))).fetchone()
    doc_text = {d: t for d, t in conn.execute("SELECT doc_id, text FROM documents WHERE doc_id IN (?, ?)",
                                              (html[0], pdf[0]))}
    sa, sb = shingles(doc_text[html[0]], k), shingles(doc_text[pdf[0]], k)
    print(f"\nKnown case: Apple 10-K HTML (doc {html[0]}) vs annual report PDF (doc {pdf[0]}), {html[1]}:")
    print(f"  detected: {'YES' if row else 'NO'}"
          + (f" (containment estimate {row[1]:.2f}, Jaccard estimate {row[0]:.2f})" if row else ""))
    print(f"  exact: containment {len(sa & sb) / min(len(sa), len(sb)):.2f}, Jaccard {jaccard(sa, sb):.2f}")
    print(f"\nTotal run time: {time.perf_counter() - t0:.1f} s")
    store.close()


if __name__ == "__main__":
    main()
