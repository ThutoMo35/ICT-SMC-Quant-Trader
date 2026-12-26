"""Provenance-aware registration of decoded files in the canonical event graph."""
from __future__ import annotations

from hashlib import sha256
import json

from .multimedia import DecodedFile
from .storage import CanonicalStore


def register_decoded_file(store: CanonicalStore, decoded: DecodedFile) -> tuple[str, str]:
    """Register source and decoded artifact nodes and link them immutably.

    The raw bytes and extracted text are not copied into SQLite; only digests,
    metadata references and provenance links are persisted.
    """
    source_id = f"file:{decoded.sha256}"
    artifact_payload = json.dumps(
        {"text": decoded.text, "metadata": decoded.metadata,
         "media_type": decoded.media_type, "decoder": decoded.decoder},
        sort_keys=True, separators=(",", ":"), default=str,
    )
    artifact_digest = sha256(artifact_payload.encode("utf-8")).hexdigest()
    artifact_id = f"decoded:{artifact_digest}"
    store.add_graph_node(
        source_id, "source_file", decoded.sha256, decoded.sha256,
        external_id=decoded.filename,
    )
    store.add_graph_node(
        artifact_id, "decoded_artifact", artifact_digest, decoded.sha256,
        external_id=f"{decoded.decoder}:{decoded.filename}",
    )
    store.link_graph_nodes(source_id, artifact_id, "decoded_into")
    return source_id, artifact_id


def register_research_event(store: CanonicalStore, event) -> str:
    """Register a persisted research event and its source-snapshot relationship."""
    store.append_events([event])
    snapshot_id = f"snapshot:{event.source_digest}"
    event_node_id = f"event:{event.event_id}"
    store.add_graph_node(
        snapshot_id, "market_data_snapshot", event.source_digest,
        event.source_digest, external_id=event.pipeline_version,
    )
    store.add_graph_node(
        event_node_id, "research_event", event.payload_digest,
        event.source_digest, external_id=event.event_type,
        created_at=event.occurred_at,
    )
    store.link_graph_nodes(snapshot_id, event_node_id, "produced_event",
                           event_id=event.event_id, created_at=event.occurred_at)
    return event_node_id
