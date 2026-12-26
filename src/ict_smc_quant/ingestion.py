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
