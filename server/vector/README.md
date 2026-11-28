# Vector search index definitions

One JSON file per Atlas Vector Search index. `kaabil/repositories/search_indexes.py` reads every
`*.json` here at startup and creates the index, or updates it when its fields changed.

- `embedding` is a BGE-M3 vector (1024 numbers, cosine). Store `embedding_model` and `embedding_hash`
  (see `integrations/embeddings.py`) next to it, so a document is re-embedded only when its text or the
  model changes.
- `filter` fields can be used in the `filter` of a `$vectorSearch` stage. `scripts/seed_careers.py`
  writes `careers.active` (true) and `careers.levels` (the entry levels of the path's routes, such as
  `class_10` or `graduate`); `scripts/seed_schemes.py` writes `schemes.active`. Both embed only entries
  whose text changed. `profiles.embedding` is written when Know me saves the profile or the student
  edits it (and by Plan my path when it is missing or stale).
- `careers_embedding` is queried by `CareerRepository.search` (Plan my path): filters `active: true`
  and `levels` in the levels the student can reach, optionally `entry.stem`. `schemes_embedding` and
  `profiles_embedding` are filled but not queried yet.
- An index answers queries a moment after it is created, and a write reaches it a moment after it is
  stored. `search_indexes.ensure_searchable` creates the index if needed and polls until every stored
  vector is searchable; the career and scheme seeds call it, so search works on a fresh database before
  the API has ever started, and tests use it too (`tests/search_wait.py`) instead of sleeping.
- Plain `mongo:8` has no search: the indexes are skipped with one log line. `docker compose up -d`
  runs `mongodb/mongodb-atlas-local`, which has search, as does Atlas.
- Change a file and restart the server: the index is updated in place and rebuilt in the background.
