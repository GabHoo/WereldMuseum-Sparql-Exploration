"""
Environment for the second evaluation: imports the app in-process (no server,
no port) with the settings the evaluation prescribes. Import this module, then
use `app` (the Flask module), `client` (its test client) and `M` (MODULES).
Adapted from ../evaluation/evalenv.py.

The caller must set TEXT_QUERY ("" or "words") in os.environ before importing
this module: the app reads it once, when it builds its modules.

Nothing is written inside the repository:
  - run log, sessions and the image cache point to this directory;
  - the image cache starts as a copy of the repo's 948 *.placeholder markers
    (cp .cache/thumbnails/*.placeholder thumbs/), so is_placeholder() answers
    as on the curator's machine;
  - PYTHONDONTWRITEBYTECODE must be set by the caller (run2.sh does) so no
    .pyc lands in the repo's __pycache__.
Run from the repository root with the repo's .venv python.
"""
import os
import sys

EV = os.path.dirname(os.path.abspath(__file__))
if "TEXT_QUERY" not in os.environ:
    raise SystemExit("set TEXT_QUERY ('' or 'words') before importing evalenv")
os.environ.update(
    CHAT_MODEL="", PRELOAD_QUERIES="", SAMPLING="by_query",
    EMBEDDING="metadata_text", EMBEDDING_VIEW="", SELECTION="rerank",
    LOG_FILE=f"{EV}/runs.log", SESSION_DIR=f"{EV}/sessions",
    THUMBNAIL_CACHE_DIR=f"{EV}/thumbs",
)
sys.dont_write_bytecode = True
sys.path.insert(0, os.getcwd())

import app  # noqa: E402  (builds the modules from .env + the overrides above)

# The background thumbnail prefetch is switched off for the evaluation: it
# runs after the response is built (so it is not part of the measured time),
# but it downloads originals and marks placeholders between runs, which would
# make the candidate sets depend on the order the settings run in.
# (metadata_text needs no images, so the embedding service downloads none.)
app._prefetch_thumbnails = lambda items: None

client = app.app.test_client()
M = app.MODULES
