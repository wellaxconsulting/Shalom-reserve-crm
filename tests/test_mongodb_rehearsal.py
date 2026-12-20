"""Integration tests for the SQLite to MongoDB rehearsal."""

from __future__ import annotations

import os
import tempfile
import unittest
from contextlib import closing
from pathlib import Path
from unittest.mock import patch
from uuid import uuid4

from backend.config import Settings
from backend.db import get_connection, run_migrations, seed_demo_data


@unittest.skipUnless(os.getenv("SHALOM_TEST_MONGODB_URI"), "requires a MongoDB test server")
class MongoRehearsalTest(unittest.TestCase):
    def setUp(self):
        from pymongo import MongoClient

        self.client = MongoClient(os.environ["SHALOM_TEST_MONGODB_URI"], serverSelectionTimeoutMS=5000)
        self.addCleanup(self.client.close)
        self.target = self.client.get_database(f"shalom_rehearsal_test_{uuid4().hex}")
        self.addCleanup(self.client.drop_database, self.target.name)
        tempdir = tempfile.TemporaryDirectory()
        self.addCleanup(tempdir.cleanup)
        self.source = Path(tempdir.name) / "demo.sqlite"
        run_migrations(self.source)
        with patch.object(Settings, "APP_ENV", "test"):
            seed_demo_data(self.source)

    def test_copies_crm_data_and_preserves_relationships(self):
        from scripts.rehearse_mongodb_migration import MigrationError, rehearse

        with closing(get_connection(self.source)) as conn:
            conn.execute("INSERT INTO rate_limits VALUES ('synthetic-client', 0, 1)")
            bookings = conn.execute("SELECT COUNT(*) FROM bookings").fetchone()[0]
        counts = rehearse(self.source, self.target)
        self.assertGreater(bookings, 0)
        self.assertEqual(counts["bookings"], bookings)
        booking = self.target.bookings.find_one()
        self.assertIsNotNone(self.target.contacts.find_one({"_id": booking["contact_id"]}))
        self.assertIsNotNone(self.target.users.find_one({"_id": booking["owner_resource_id"]}))
        self.assertEqual(self.target["_migration_manifest"].find_one()["status"], "verified")
        self.assertFalse({"sessions", "quick_action_tokens", "rate_limits"} &
                         set(self.target.list_collection_names()))
        with self.assertRaisesRegex(MigrationError, "new, empty"):
            rehearse(self.source, self.target)
        self.assertEqual(self.target.bookings.count_documents({}), bookings)

    def test_rejects_non_crm_source_before_writing(self):
        from scripts.rehearse_mongodb_migration import MigrationError, rehearse

        unrelated = self.source.with_name("unrelated.sqlite")
        with closing(get_connection(unrelated)) as conn:
            conn.execute("CREATE TABLE unrelated (id INTEGER PRIMARY KEY)")
        with self.assertRaisesRegex(MigrationError, "missing required"):
            rehearse(unrelated, self.target)
        self.assertEqual(self.target.list_collection_names(), [])
