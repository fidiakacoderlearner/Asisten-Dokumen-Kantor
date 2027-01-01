"""Smoke test for embedding – demonstrates 768-dim vectors without printing keys."""

import sys
import os

# Add the backend directory to the path
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..'))

from app.agents.search_utils import extract_and_chunk, embed_chunks

# Sample text (simulating a chunk produced by extract_and_chunk)
sample_chunks = [
    {
        "filename": "sample.pdf",
        "page": 1,
        "index": 0,
        "text": "This is a sample document for testing the embedding pipeline.",
    },
]

vectors = embed_chunks(sample_chunks)
print(len(vectors[0]))