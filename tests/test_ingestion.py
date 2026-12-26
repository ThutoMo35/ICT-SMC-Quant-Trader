import unittest
from datetime import datetime, timezone

from ict_smc_quant.ingestion import register_decoded_file, register_research_event
from ict_smc_quant.multimedia import decode_bytes
from ict_smc_quant.research_pipeline import ResearchEvent
from ict_smc_quant.storage import CanonicalStore


class DecodedArtifactGraphTests(unittest.TestCase):
    def test_research_event_links_to_source_snapshot(self):
        event = ResearchEvent(
            "event-1",
            "forecast_issued",
            datetime(2026, 1, 1, tzinfo=timezone.utc),
            "BTCUSDT",
            "BINANCE_FUTURES",
            "M5",
            "source-digest",
            "research-cycle-v1",
            "payload-digest",
        )
        with CanonicalStore(":memory:") as store:
            node_id = register_research_event(store, event)
            self.assertEqual(store.count_events(), 1)
            neighbors = store.graph_neighbors("snapshot:source-digest", direction="out")
            self.assertEqual(neighbors[0]["node_id"], node_id)
            self.assertEqual(neighbors[0]["relation"], "produced_event")

    def test_file_decode_creates_provenance_link(self):
        decoded = decode_bytes("notes.txt", b"research evidence")
        with CanonicalStore(":memory:") as store:
            source_id, artifact_id = register_decoded_file(store, decoded)
            self.assertEqual(store.count_graph_nodes(), 2)
            self.assertEqual(store.count_graph_edges(), 1)
            neighbors = store.graph_neighbors(source_id, direction="out")
            self.assertEqual(neighbors[0]["node_id"], artifact_id)
            self.assertEqual(neighbors[0]["relation"], "decoded_into")
            self.assertEqual(register_decoded_file(store, decoded), (source_id, artifact_id))
            self.assertEqual(store.count_graph_nodes(), 2)
            self.assertEqual(store.count_graph_edges(), 1)


if __name__ == "__main__":
    unittest.main()
