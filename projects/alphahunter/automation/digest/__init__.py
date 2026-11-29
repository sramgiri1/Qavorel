"""Polished HTML email digest for AlphaHunter automation."""

from .digest_builder import DigestBuilder, build_digest
from .digest_config import DEFAULT_DIGEST_CONFIG_PATH, load_digest_config

__all__ = ["DEFAULT_DIGEST_CONFIG_PATH", "DigestBuilder", "build_digest", "load_digest_config"]
