"""Streamlit demo: ask (answer + verifier), compare retrieval methods, upload / remove documents.

Start from the project root:   streamlit run app/app.py
Another config (e.g. a copy of the database):   streamlit run app/app.py -- --config path/to/config.yaml
"""
from __future__ import annotations

import argparse
import re
import sys
import time
from datetime import date, datetime
from pathlib import Path

import pandas as pd
import psutil
import requests
import streamlit as st

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from investigator.config import load_config  # noqa: E402
from investigator.demo import remove_uploaded, upload  # noqa: E402

st.set_page_config(page_title="Financial filings investigator", page_icon="🔎", layout="wide")


def config_path() -> str | None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--config")
    return ap.parse_known_args(sys.argv[1:])[0].config


# ---------------------------------------------------------------- resources (loaded once)
@st.cache_resource(show_spinner="Loading indexes and models (first start only)...")
def resources(cfg_path: str | None) -> dict:
    from investigator.classify.doc_type import DocTypeClassifier
    from investigator.contradiction.nli import NLI
    from investigator.contradiction.numbers import RecastCheck
    from investigator.generation.answer import Retriever
    from investigator.store.metadata_store import MetadataStore

    cfg = load_config(cfg_path)
    store = MetadataStore(cfg["paths"]["database"], check_same_thread=False)
    retriever = Retriever(cfg, store)  # BM25 + dense + router with the facts lookup
    return {"cfg": cfg, "store": store, "retriever": retriever, "nli": NLI(),
            "recast": RecastCheck(store.conn).later,
            "doc_classifier": DocTypeClassifier.load(cfg["paths"]["doc_type_model"])}


@st.cache_resource(show_spinner="Loading spaCy for entity and relation extraction (first upload only)...")
def extractor(cfg_path: str | None):
    """spaCy is loaded only when a document is uploaded: it is not needed to ask or compare."""
    from investigator.extraction.relations import build_extractor
    return build_extractor(load_config(cfg_path))


R = resources(config_path())
cfg, store, retriever = R["cfg"], R["store"], R["retriever"]
G = cfg["generation"]
OLLAMA = G["ollama_url"].rstrip("/")


def ollama_up() -> bool:
    try:
        return requests.get(f"{OLLAMA}/api/tags", timeout=1.5).ok
    except requests.RequestException:
        return False


def chunk_meta(chunk_ids: list[int]) -> dict[int, dict]:
    if not chunk_ids:
        return {}
    rows = store.conn.execute(
        "SELECT c.chunk_id, c.text, c.section, c.page, d.ticker, d.form_type, d.period_of_report, d.source_url "
        f"FROM chunks c JOIN documents d USING (doc_id) WHERE c.chunk_id IN ({','.join('?' * len(chunk_ids))})",
        chunk_ids)
    return {r["chunk_id"]: dict(r) for r in rows}


def md(text: str) -> str:
    """Text safe for st.markdown: a $ would start LaTeX (filings are full of dollar amounts)."""
    return (text or "").replace("$", "\\$")


def sec_link(e: dict) -> str | None:
    """Chunk: the document's source URL. Fact: the EDGAR filing folder of its accession."""
    if e["kind"] == "chunk":
        row = store.conn.execute("SELECT d.source_url FROM chunks c JOIN documents d USING (doc_id) "
                                 "WHERE c.chunk_id = ?", (e["chunk_id"],)).fetchone()
        return row[0] if row else None
    cik = next((co["cik"] for co in cfg["corpus"]["companies"] if co["ticker"] == e["company"]), None)
    if cik and re.fullmatch(r"\d{10}-\d{2}-\d{6}", e["source"] or ""):
        return f"https://www.sec.gov/Archives/edgar/data/{cik}/{e['source'].replace('-', '')}/"
    return None


def chip(label: str, color: str = "gray") -> str:
    """A compact markdown badge; brackets would end the badge, $ would start LaTeX."""
    return f":{color}-badge[{md(label).replace('[', '(').replace(']', ')')}]"


# ---------------------------------------------------------------- header
st.title("🔎 Financial filings investigator")
st.caption("Evidence-grounded investigation of SEC filings, AAPL · MSFT · NVDA · INTC · AMD")

# ---------------------------------------------------------------- sidebar
up = ollama_up()
with st.sidebar:
    st.header("System")
    status_box = st.container(border=True)
    status_box.markdown("**Ollama**  \n" + (chip("reachable", "green") if up else chip("not reachable", "red"))
                        + f"  \n`{OLLAMA}`")
    status_box.markdown(f"**Model**  \n`{G['model']}`")
    if st.button("Warm up model", disabled=not up, type="primary", icon="🔥", width="stretch",
                 help="One tiny request so the model is loaded before the demo"):
        t0 = time.perf_counter()
        try:
            requests.post(f"{OLLAMA}/api/generate", timeout=G["timeout_s"], json={
                "model": G["model"], "prompt": "Hi", "stream": False, "think": G["think"],
                # Same options as the answer call: a different num_ctx would make the first Ask reload the model.
                "options": {"num_predict": 1, "temperature": G["temperature"], "num_ctx": G["num_ctx"],
                            "seed": G["seed"]}, "keep_alive": G["keep_alive"]}).raise_for_status()
            st.success(f"Model loaded in {time.perf_counter() - t0:.1f} s")
        except requests.RequestException as e:
            st.error(f"Warm-up failed: {type(e).__name__}")
    mem = psutil.virtual_memory()
    status_box.markdown(f"**Free RAM**  \n{mem.available / 2**30:.1f} of {mem.total / 2**30:.1f} GB")
    if mem.available < 2 * 2**30:
        status_box.warning("Less than 2 GB free: loading models or the LLM may fail. Close other programs.")
    stats_box = st.container(border=True)  # filled at the end, after an upload / removal

tab_ask, tab_cmp, tab_docs = st.tabs(["Ask", "Compare retrieval", "Documents"])

# ---------------------------------------------------------------- tab 1: ask
with tab_ask:
    with st.form("ask"):
        question = st.text_input("Question", placeholder="What was NVIDIA's revenue in fiscal 2026?")
        verify = st.checkbox("verify", value=True, help="Check every claim against its cited evidence (no LLM)")
        asked = st.form_submit_button("Ask")
    if asked and question.strip():
        if not ollama_up():
            st.session_state.pop("result", None)
            st.error(f"Ollama is not reachable at {OLLAMA}. Start it with `ollama serve` "
                     f"(model `{G['model']}`), then ask again.")
        else:
            from investigator.generation.answer import answer_question
            with st.spinner("Retrieving, generating and verifying..."):
                try:
                    st.session_state.result = answer_question(question.strip(), cfg, store, retriever, R["nli"],
                                                              R["recast"], verify=verify).to_dict()
                    # Display only (multi-step trace): how multistep.decompose splits the question and what the
                    # router finds per sub-question. Does not change the answer above.
                    from investigator.retrieval.multistep import multistep_search
                    fu = cfg["retrieval"]["fusion"]
                    ms = multistep_search(retriever.router, retriever.indexes, question.strip(), G["top_k_evidence"],
                                          fu["candidates"], fu["rrf_k"])
                    st.session_state.trace = (ms.subquestions, [(cid, ms.found_by[cid]) for cid, _ in ms.results])
                except Exception as e:  # shown as a message, never as a traceback
                    st.session_state.pop("result", None)
                    st.session_state.pop("trace", None)
                    st.error(f"The answer could not be produced: {type(e).__name__}: {e}")
    res = st.session_state.get("result")
    if res:
        by_id = {e["eid"]: e for e in res["evidence"]}
        if any("Ollama call failed" in f for f in res["flags"]):
            st.error("The model did not answer (Ollama call failed). Check that Ollama is running.")

        def sources(c: dict) -> str:
            return " ".join(chip(f"{x} · {by_id[x]['company']} {by_id[x]['form']} {by_id[x]['period']}", "blue")
                            for x in c["evidence"]) or chip("no valid citation", "red")

        def section(icon: str, title: str, n: int | None = None) -> None:
            st.markdown(f"#### {icon} {title}" + (f" &nbsp;{chip(str(n))}" if n is not None else ""))

        def claims(icon: str, title: str, items: list[dict], reasons: bool = False) -> None:
            section(icon, title, len(items))
            if not items:
                st.caption("(none)")
            for c in items:
                why = f"  \n*verifier:* {md('; '.join(c.get('reasons', [])))}" if reasons and c.get("reasons") else ""
                st.container(border=True).markdown(f"{md(c['text'])}  \n{sources(c)}{why}")

        def pairs(icon: str, title: str, items: list[dict]) -> None:
            section(icon, title, len(items))
            if not items:
                st.caption("(none)")
            for it in items:
                reason = f" — reason: **{it['reason']}**" if "reason" in it else ""
                st.container(border=True).markdown(
                    f"**{it['metric']}**: {it['label']}{reason}  \n"
                    f"{chip(it['a']['eid'], 'blue')} {md(it['a']['text'][:200])} *({it['a']['source']})*  \n"
                    f"{chip(it['b']['eid'], 'blue')} {md(it['b']['text'][:200])} *({it['b']['source']})*")

        d = res["decision"]
        color = {"accept": "green", "partial": "orange", "abstain": "gray"}.get(d, "gray")
        st.markdown("### Decision &nbsp;" + (f":{color}-badge[{d.upper()}]" if d else
                                             ":gray-badge[NOT VERIFIED]")
                    + (" &nbsp;:gray-badge[after 1 retry round]" if d and res["retried"] else "")
                    + ("" if d else " &nbsp;*verify was off*"))
        for r in res["decision_reasons"]:
            st.caption(f"• {r}")
        st.subheader("Answer")
        st.markdown(md(res["answer"]) or "(none)")
        with st.expander("Multi-step trace"):
            subs, found = st.session_state.get("trace", ([], []))
            if len(subs) <= 1:
                st.markdown("**Sub-questions:** not decomposed (one search with the whole question)")
            else:
                st.markdown(f"**Sub-questions** (multistep.decompose): {len(subs)}")
            meta = chunk_meta([cid for cid, _ in found])
            in_answer = {e["chunk_id"] for e in res["evidence"] if e["kind"] == "chunk"}
            for i, sq in enumerate(subs or [question]):
                st.markdown(f"{i + 1}. *{md(sq)}*")
                for cid, _ in [(c, j) for c, j in found if j == i]:
                    m = meta.get(cid, {})
                    loc = m.get("section") or (f"page {m['page']}" if m.get("page") else "section not recorded")
                    st.markdown(f"   - chunk {cid} · {m.get('ticker')} · {m.get('form_type')} · "
                                f"{m.get('period_of_report')} · {md(loc[:60])}"
                                + (" · *in the answer's evidence*" if cid in in_answer else ""))
            st.caption("The answer's evidence comes from the router on the whole question (plus one retry round per "
                       "company without a supported claim); this trace shows the decomposition for inspection only.")
            st.markdown(f"**Documents cited by each {'supported ' if res['decision'] else ''}claim**")
            used: set[str] = set()
            for c in res["facts"] + res["inferences"]:
                docs: dict[str, dict] = {}  # a document = accession, else file name (as in eval_dependency.py)
                for x in c["evidence"]:
                    docs.setdefault(by_id[x]["source"], by_id[x])
                used.update(docs)
                labels = "; ".join(f"{e['company']} {e['form']} {e['period']} ({s})" for s, e in docs.items())
                st.markdown(f"- ({c['type']}) {md(c['text'][:120])}  \n  → {labels or 'no valid citation'}")
            if not res["facts"] + res["inferences"]:
                st.caption("(no supported claim)")
            st.markdown(f"**This answer combines evidence from {len(used)} document{'s' if len(used) != 1 else ''}.**")
        verified = d is not None
        claims("✓", "Supported facts" if verified else "Facts", res["facts"], reasons=True)
        claims("→", "Supported inferences" if verified else "Inferences", res["inferences"], reasons=True)
        pairs("⚠", "Conflicts", res["conflicts"])
        pairs("ℹ", "Explained differences", res["explained_differences"])
        if verified:
            claims("?", "Uncertain claims", res["uncertain_claims"], reasons=True)
            claims("✗", "Rejected claims", res["rejected_claims"], reasons=True)
        section("∅", "Missing information", len(res["missing"]))
        st.markdown("\n".join(f"- {md(m)}" for m in res["missing"]) or "(none)")
        if res["flags"]:
            st.caption("Flags: " + "; ".join(res["flags"]))

        with st.expander(f"Evidence ({len(res['evidence'])} items)"):
            for e in res["evidence"]:
                link = sec_link(e)
                st.markdown(f"**{e['eid']}** · {e['company']} · {e['form']} · period {e['period']} · {e['location']}"
                            + (f" · [SEC source]({link})" if link else f" · {e['source']}"))
                st.text(e["text"])
                st.divider()
        lat, tok = res["latency"], res["tokens"]
        st.markdown("#### ⏱ Latency and tokens")
        cols = st.columns(6)
        for col, (name, key) in zip(cols, [("Retrieval", "retrieval_s"), ("Generation", "generation_s"),
                                           ("Verifier", "verifier_s"), ("Retry", "retry_s"),
                                           ("Contradiction", "contradiction_s"), ("Total", "total_s")]):
            col.metric(name, f"{lat.get(key, 0):.2f} s", border=True)
        cols = st.columns(6)
        cols[0].metric("Prompt tokens", tok.get("prompt"), border=True)
        cols[1].metric("Output tokens", tok.get("output"), border=True)
        cols[2].metric("Output tokens/s", tok.get("output_per_s"), border=True)

# ---------------------------------------------------------------- tab 2: compare retrieval
with tab_cmp:
    from investigator.retrieval.fusion import fused_search
    from investigator.retrieval.router import routed_search

    with st.form("compare"):
        cq = st.text_input("Question", key="cq", placeholder="Apple revenue fiscal 2026")
        compared = st.form_submit_button("Compare")
    if compared and cq.strip():
        fu, ix, router = cfg["retrieval"]["fusion"], retriever.indexes, retriever.router
        methods = {
            "BM25": lambda q: ix["bm25"].search(q, 10),
            "Dense": lambda q: ix["dense"].search(q, 10),
            "Facts lookup": lambda q: ix["facts"].search(q, 10),
            "RRF (BM25 + dense)": lambda q: fused_search({"bm25": ix["bm25"], "dense": ix["dense"]}, q, 10,
                                                         fu["candidates"], fu["rrf_k"]),
            "Router": lambda q: routed_search(router, ix, q, 10, fu["candidates"], fu["rrf_k"])[0],
        }
        try:
            results, times = {}, {}
            for name, fn in methods.items():
                t0 = time.perf_counter()
                results[name] = fn(cq)
                times[name] = time.perf_counter() - t0
            st.session_state.cmp = (cq, results, times, router.route(cq))
        except Exception as e:  # shown as a message, never as a traceback
            st.session_state.pop("cmp", None)
            st.error(f"The search failed: {type(e).__name__}: {e}")
    if st.session_state.get("cmp"):
        cq, results, times, route = st.session_state.cmp
        st.subheader("Router explanation")
        qtype = next((r for r in route.reasons if r.startswith("type ")), "rules (exact terms)")
        period_filter = (f"most recent from {route.latest_from}" if route.latest_from is not None else
                         f"years {sorted(route.years)}" if route.years else "none")
        st.markdown(f"- **Query type:** {qtype}\n- **Companies:** {', '.join(route.tickers) if route.tickers else 'all'}"
                    f"\n- **Period filter:** {period_filter}\n- **Weights:** "
                    + ", ".join(f"{m} = {w:g}" for m, w in route.weights.items())
                    + f"\n- **Chunks allowed by the filters:** {'all' if route.allowed is None else len(route.allowed)}"
                    + f"\n- **Rules fired:** {'; '.join(route.reasons) or 'none'}")
        seen: dict[int, list[str]] = {}
        for name, hits in results.items():
            for cid, _ in hits:
                seen.setdefault(cid, []).append(name)
        meta = chunk_meta(list(seen))
        st.markdown("#### ⏱ Search time per method")
        for col, name in zip(st.columns(len(results)), results):
            col.metric(name, f"{times[name] * 1000:.0f} ms", border=True)
        st.caption("Highlighted (orange, ★ n) = the chunk is in n methods' top 10; the same chunk is highlighted the "
                   "same way in every method.")
        cols = st.columns(len(results))
        for col, (name, hits) in zip(cols, results.items()):
            with col.container(border=True):
                st.markdown(f"**{name}**  \n{chip(f'{len(hits)} hits')}")
                for rank, (cid, score) in enumerate(hits, 1):
                    m, n = meta.get(cid, {}), len(seen[cid])
                    loc = m.get("section") or (f"page {m['page']}" if m.get("page") else "")
                    box = st.container(border=True)
                    box.markdown((chip(f"★ {n}", "orange") + " " if n > 1 else "")
                                 + f"**#{rank}** · chunk {cid} · score {score:.3f}  \n"
                                 + chip(" ".join(str(m.get(k) or "–") for k in ("ticker", "form_type",
                                                                                 "period_of_report")))
                                 + (f"  \n*{md(loc[:60])}*" if loc else ""))
                    preview = md(" ".join((m.get("text") or "").split())[:220]).replace("[", "(").replace("]", ")")
                    box.caption(f":orange-background[{preview}]" if n > 1 else preview)
                if not hits:
                    st.caption("(no hits" + (": needs company + metric + period)" if name == "Facts lookup" else ")"))

# ---------------------------------------------------------------- tab 3: documents
with tab_docs:
    st.subheader("Upload a document")
    tickers = [co["ticker"] for co in cfg["corpus"]["companies"]]
    with st.form("upload_form", clear_on_submit=True):  # not "upload": that session_state key holds the result
        f = st.file_uploader("HTML, PDF or XBRL company-facts JSON", type=["html", "htm", "pdf", "json"])
        c1, c2, c3 = st.columns(3)
        ticker = c1.selectbox("Company (optional)", ["(none)"] + tickers)
        form_type = c2.text_input("Form type (optional)", placeholder="10-K")
        period = c3.text_input("Period of report (optional)", placeholder="YYYY-MM-DD")
        submitted = st.form_submit_button("Ingest")
    if submitted and period.strip():
        try:
            date.fromisoformat(period.strip())
        except ValueError:
            st.error("Period must be YYYY-MM-DD")
            submitted = False  # not ingested
    if submitted and f is not None:
        updir = Path(cfg["paths"]["processed_dir"]) / "uploads"
        updir.mkdir(parents=True, exist_ok=True)
        path = updir / f"{datetime.now():%Y%m%d_%H%M%S}_{Path(f.name).name}"
        path.write_bytes(f.getvalue())
        meta = {"uploaded_name": f.name}
        if ticker != "(none)":
            co = next(c for c in cfg["corpus"]["companies"] if c["ticker"] == ticker)
            meta.update(ticker=ticker, company=co["name"], cik=co["cik"])
        if form_type.strip():
            meta["form_type"] = form_type.strip()
        if period.strip():
            meta["period_of_report"] = period.strip()
        with st.spinner("Ingesting: parse, deduplicate, classify, extract, index..."):
            try:
                st.session_state.upload = (f.name, upload(store, path, meta, cfg, retriever.indexes,
                                                          retriever.router, R["doc_classifier"],
                                                          extractor(config_path())))
            except Exception as e:
                path.unlink(missing_ok=True)
                st.session_state.pop("upload", None)
                st.error(f"Ingestion failed: {type(e).__name__}: {e}")
        if st.session_state.get("upload", (None, {}))[1].get("status") == "exact_duplicate":
            path.unlink(missing_ok=True)  # nothing was stored from this copy
    if st.session_state.get("upload"):
        name, out = st.session_state.upload
        if out["status"] == "exact_duplicate":
            st.warning(f"**{name}** is an exact duplicate of document {out['doc_id']} (same normalised text): "
                       "nothing added.")
        else:
            st.success(f"**{name}** added as document {out['doc_id']}. "
                       f"Index updated incrementally in {out['index_s']:.2f} s.")
            c = st.columns(4)
            c[0].metric("Chunks added", out["n_chunks"], border=True)
            c[1].metric("Facts added", out["n_facts"], border=True)
            c[2].metric("Predicted class", out["doc_class"] or "–", border=True)
            c[3].metric("Near-duplicate documents", len(out["near_duplicates"]), border=True)
            c = st.columns(4)
            c[0].metric("Entities", out["entities"], border=True)
            c[1].metric("Relations", out["relations"], border=True)
            c[2].metric("Index time", f"{out['index_s']:.2f} s", border=True)
            c[3].metric("Total time", f"{out['ingest_s'] + out['index_s']:.1f} s", border=True)
            st.markdown("**Near-duplicate documents** (containment ≥ threshold)")
            if out["near_duplicates"]:
                st.dataframe(pd.DataFrame(out["near_duplicates"]).rename(columns={
                    "other_doc": "doc", "jaccard_estimate": "jaccard", "containment_estimate": "containment"}),
                    hide_index=True)
            else:
                st.caption("(none)")
            st.caption(f"Near-duplicate chunk pairs with other documents: {out['near_duplicate_chunks']}")

    n_up = store.conn.execute("SELECT COUNT(*) FROM documents WHERE uploaded = 1").fetchone()[0]
    if st.button(f"Remove uploaded documents ({n_up})", disabled=not n_up, type="primary"):
        t0 = time.perf_counter()
        out = remove_uploaded(store, retriever.indexes, retriever.router)
        st.session_state.pop("upload", None)
        st.session_state.pop("cmp", None)
        st.success(f"Removed {out['documents']} document(s) and {out['chunks']} chunk(s) from the store and the "
                   f"indexes in {time.perf_counter() - t0:.2f} s. The evaluation corpus is restored.")

    st.subheader("All documents")
    docs = pd.read_sql_query(
        "SELECT d.doc_id, d.ticker AS company, d.form_type AS form, d.period_of_report AS period, "
        "d.file_format AS format, d.doc_class AS class, COUNT(c.chunk_id) AS chunks, d.uploaded "
        "FROM documents d LEFT JOIN chunks c USING (doc_id) GROUP BY d.doc_id ORDER BY d.doc_id", store.conn)
    st.dataframe(docs, hide_index=True, width="stretch")

# ---------------------------------------------------------------- corpus size (after any change above)
with stats_box:
    s = store.stats()
    st.markdown(f"**Corpus**  \n{s['documents']} documents · {s['chunks']:,} chunks · {s['facts']:,} facts")
    st.caption("Indexes: " + f"BM25 {len(retriever.indexes['bm25']):,} · dense {len(retriever.indexes['dense']):,} chunks")
