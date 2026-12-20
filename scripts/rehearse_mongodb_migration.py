"""Copy and verify a Shalom Reserve SQLite snapshot in a fresh MongoDB database."""

from __future__ import annotations

import argparse
import json
import os
import sqlite3
from contextlib import closing
from pathlib import Path

from pymongo import MongoClient
from pymongo.errors import PyMongoError
from pymongo.write_concern import WriteConcern


BATCH_SIZE = 250
MANIFEST = "_migration_manifest"
# Existing sign-ins and one-use links must not carry over to the rehearsal.
SKIPPED_TABLES = frozenset({"sessions", "quick_action_tokens", "rate_limits"})
REQUIRED_TABLES = frozenset({"schema_migrations", "bookings", "contacts", "users"})


class MigrationError(Exception):
    """A safe-to-display error without credentials or customer data."""


def identifier(name: str) -> str:
    return '"' + name.replace('"', '""') + '"'


def rehearse(source: Path, target) -> dict[str, int]:
    uri = source.resolve().as_uri() + "?mode=ro"
    with closing(sqlite3.connect(uri, uri=True)) as conn:
        conn.row_factory = sqlite3.Row
        conn.execute("BEGIN")
        if conn.execute("PRAGMA quick_check").fetchone()[0] != "ok":
            raise MigrationError("SQLite integrity check failed.")
        if conn.execute("PRAGMA foreign_key_check").fetchone():
            raise MigrationError("SQLite has broken foreign-key references.")
        tables = {
            row["name"]
            for row in conn.execute("SELECT name FROM sqlite_schema WHERE type = 'table'")
            if not row["name"].startswith("sqlite_")
        }
        if not REQUIRED_TABLES <= tables:
            raise MigrationError("The source is missing required Shalom Reserve tables.")

        keys = {}
        for table in sorted(tables - SKIPPED_TABLES):
            if table == MANIFEST or table.startswith("system.") or "$" in table:
                raise MigrationError("A source table uses a reserved MongoDB collection name.")
            columns = conn.execute(f"PRAGMA table_info({identifier(table)})").fetchall()
            primary_key = [column["name"] for column in columns if column["pk"]]
            if len(primary_key) != 1 or any(column["name"] == "_id" for column in columns):
                raise MigrationError(f"Unsupported primary key or reserved column in {table}.")
            keys[table] = primary_key[0]

        if target.list_collection_names():
            raise MigrationError("Choose a new, empty MongoDB database.")
        manifest = target.create_collection(MANIFEST)
        manifest.insert_one({"_id": "sqlite-rehearsal", "status": "copying"})
        counts = {}
        for table, key in keys.items():
            collection = target.create_collection(table)
            rows = conn.execute(f"SELECT * FROM {identifier(table)}")
            copied = 0
            while batch := rows.fetchmany(BATCH_SIZE):
                docs = [dict(row, _id=row[key]) for row in batch]
                collection.insert_many(docs)
                stored = {
                    doc["_id"]: doc
                    for doc in collection.find({"_id": {"$in": [doc["_id"] for doc in docs]}})
                }
                for doc in docs:
                    if stored.get(doc["_id"]) != doc:
                        raise MigrationError(f"Document verification failed in {table}.")
                copied += len(docs)
            if collection.count_documents({}) != copied:
                raise MigrationError(f"Document count verification failed in {table}.")
            counts[table] = copied

        manifest.update_one(
            {"_id": "sqlite-rehearsal"},
            {"$set": {
                "status": "verified",
                "collections": counts,
                "skipped": sorted(tables & SKIPPED_TABLES),
            }},
        )
        return counts


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path, help="Path to a SQLite snapshot")
    parser.add_argument("database", help="Name of a new, empty MongoDB test database")
    args = parser.parse_args()
    uri = os.environ.get("MONGODB_URI")
    if not uri:
        parser.error("Set MONGODB_URI in the environment.")

    try:
        with MongoClient(uri, serverSelectionTimeoutMS=10000) as client:
            target = client.get_database(args.database, write_concern=WriteConcern("majority"))
            counts = rehearse(args.source, target)
    except MigrationError as error:
        parser.exit(1, f"{error}\n")
    except (OSError, ValueError, sqlite3.Error, PyMongoError) as error:
        parser.exit(1, f"Rehearsal stopped ({type(error).__name__}). Check the source and "
                    "the target connection. If a partial import exists, use a fresh target.\n")

    print(json.dumps(counts, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
