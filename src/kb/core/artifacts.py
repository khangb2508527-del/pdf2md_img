"""Backward-compatible imports; provenance is the single implementation."""
from .provenance import artifact_fingerprint, merge_page_scoped_rows

__all__ = ["artifact_fingerprint", "merge_page_scoped_rows"]
