"""MongoDB access, one module per collection (e.g. profile_repository.py).

The only layer that talks to the database. Takes and returns models. Never imports services,
controllers or dto."""
