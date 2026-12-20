# Rehearse the SQLite-to-MongoDB data transfer

Use a synthetic SQLite database and a new MongoDB test database. The importer
opens SQLite read-only, checks database integrity and foreign-key references,
copies durable tables, and reads each batch back for field-level verification.
It preserves the SQLite primary key as the MongoDB document ID. Existing
sessions, quick-action tokens, and rate-limit entries are omitted.

From the repository root, with a disposable local MongoDB instance running on
port 27017, install the driver and run the migration tests.

```sh
python -m pip install -r scripts/mongodb-rehearsal-requirements.txt
SHALOM_TEST_MONGODB_URI=mongodb://127.0.0.1:27017 \
  python -m unittest discover -s tests -p test_mongodb_rehearsal.py
```

For a manual rehearsal, point the `MONGODB_URI` environment variable at your
test server and run the importer. Keep any credential-bearing URI out of the
repository. The destination must be a fresh database.

```sh
python -m scripts.rehearse_mongodb_migration /path/to/demo.sqlite shalom_rehearsal
```

A successful run prints verified counts. The destination's
`_migration_manifest` collection records completion. If an import is
interrupted, use a fresh test database for the next run.

The CRM still uses SQLite. Before a production cutover, implement a MongoDB
storage layer and test booking conflicts, concurrent writes, payments,
authentication, webhooks, and rollback. Uploaded files remain separate.
