"""Print the resolved settings the evaluation runs with (no secrets)."""
import os
import sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
os.environ.setdefault("TEXT_QUERY", "words")
from evalenv import app, M  # noqa: E402
import config  # noqa: E402

rel = M.get("relevance")
alt = M.get("alternative_queries")
sel = M["selection"]
emb = M.get("embedding")
tq = M.get("text_query")
print({
    "SAMPLING": config.SAMPLING, "SURPRISE_TAU": config.SURPRISE_TAU, "POOL_LIMIT": config.POOL_LIMIT,
    "WORKING_POOL_SIZE": config.WORKING_POOL_SIZE, "SPARQL_TIMEOUT": config.SPARQL_TIMEOUT,
    "N_PER_BATCH": config.N_PER_BATCH,
    "relevance_model": getattr(rel, "_model_name", None) or getattr(rel, "model_name", None),
    "relevance_length_prior": getattr(rel, "length_prior", None),
    "alternatives": type(alt).__name__ if alt else None,
    "alt_limit": getattr(alt, "limit", None), "alt_min_new": getattr(alt, "min_new", None),
    "alt_max_levels": getattr(alt, "max_levels", None),
    "text_query": type(tq).__name__ if tq else None, "text_query_limit": getattr(tq, "limit", None),
    "selection": type(sel).__name__, "rerank": {k: getattr(sel, k, None) for k in
        ("view", "scoring", "beta", "gamma", "k", "prior_weight", "duplicate_threshold", "wait", "cross_query")},
    "embedding_encoder": type(emb.encoder).__name__ if emb else None,
    "embedding_views": getattr(emb.encoder, "views", None) if emb else None,
    "embedding_needs_images": emb.encoder.needs_images if emb else None,
    "fetch_workers": M["artifact_fetcher"]._workers,
    "relevance_fields": os.getenv("RELEVANCE_TEXT_FIELDS", "") or "(default)",
    "embedding_text_fields": os.getenv("EMBEDDING_TEXT_FIELDS", "") or "(default)",
    "EMBEDDING_MODEL set": bool(os.getenv("EMBEDDING_MODEL", "").strip()),
    "RELEVANCE_MODEL set": bool(os.getenv("RELEVANCE_MODEL", "").strip()),
})
print("same model object (relevance, embedding):", rel.model is getattr(emb.encoder, "_model", None))
