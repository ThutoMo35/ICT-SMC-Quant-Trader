import sqlite3
import unittest
from datetime import datetime, timezone

from ict_smc_quant.storage import CanonicalStore


class LinkedEventGraphTests(unittest.TestCase):
    def setUp(self):
        self.store = CanonicalStore(":memory:")
        self.stamp = datetime(2026, 1, 1, tzinfo=timezone.utc)
        self.store.add_graph_node("file:abc", "source_file", "filehash", "sourcehash",
                                  external_id="report.pdf", created_at=self.stamp)
        self.store.add_graph_node("artifact:abc", "decoded_artifact", "texthash", "filehash",
                                  created_at=self.stamp)

    def tearDown(self):
        self.store.close()

    def test_typed_edges_and_neighbors(self):
        self.assertTrue(self.store.link_graph_nodes("file:abc", "artifact:abc",
                                                    "decoded_into", created_at=self.stamp))
        self.assertFalse(self.store.link_graph_nodes("file:abc", "artifact:abc",
                                                     "decoded_into"))
        neighbors = self.store.graph_neighbors("file:abc", direction="out")
        self.assertEqual(len(neighbors), 1)
        self.assertEqual(neighbors[0]["node_id"], "artifact:abc")
        self.assertEqual(neighbors[0]["relation"], "decoded_into")

    def test_nodes_and_edges_are_immutable(self):
        self.store.link_graph_nodes("file:abc", "artifact:abc", "decoded_into", created_at=self.stamp)
        with self.assertRaises(sqlite3.IntegrityError):
            self.store._connection.execute(
                "UPDATE graph_nodes SET node_type='changed' WHERE node_id='file:abc'")
        with self.assertRaises(sqlite3.IntegrityError):
            self.store._connection.execute(
                "DELETE FROM graph_edges WHERE source_node_id='file:abc'")

    def test_conflicting_node_id_rejected(self):
        with self.assertRaisesRegex(ValueError, "conflicting graph node"):
            self.store.add_graph_node("file:abc", "source_file", "different", "sourcehash",
                                      external_id="report.pdf", created_at=self.stamp)

    def test_missing_endpoint_rejected_by_foreign_key(self):
        with self.assertRaises(sqlite3.IntegrityError):
            self.store.link_graph_nodes("file:abc", "missing", "decoded_into")

    def test_graph_counts(self):
        self.store.link_graph_nodes("file:abc", "artifact:abc", "decoded_into",
                                    created_at=self.stamp)
        self.assertEqual(self.store.count_graph_nodes(), 2)
        self.assertEqual(self.store.count_graph_edges(), 1)


if __name__ == "__main__":
    unittest.main()
