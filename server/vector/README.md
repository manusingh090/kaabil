# Vector search index definitions

One JSON file per Atlas Vector Search index. `kaabil/repositories/search_indexes.py` reads every
`*.json` here at startup and creates the index, or updates it when its fields changed.

- `embedding` is a BGE-M3 vector (1024 numbers, cosine). Store `embedding_model` and `embedding_hash`
  (see `integrations/embeddings.py`) next to it, so a document is re-embedded only when its text or the
  model changes.
- `filter` fields can be used in the `filter` of a `$vectorSearch` stage. `careers.active`,
  `careers.levels` and `schemes.active` are top-level fields the vector search work (phase 2) will
  write; until then they are missing and the filters match nothing.
- Plain `mongo:8` has no search: the indexes are skipped with one log line. `docker compose up -d`
  runs `mongodb/mongodb-atlas-local`, which has search, as does Atlas.
- Change a file and restart the server: the index is updated in place and rebuilt in the background.
