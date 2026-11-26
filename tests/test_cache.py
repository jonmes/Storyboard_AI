import tempfile
from pathlib import Path

from pipeline.common.cache import hash_inputs, is_cached, write_meta


def test_cache_roundtrip():
    with tempfile.TemporaryDirectory() as d:
        p = Path(d) / "a.png"
        p.write_bytes(b"x")
        h = hash_inputs({"a": 1})
        assert not is_cached(p, h)
        write_meta(p, h, {"stage": "keyframes"})
        assert is_cached(p, h)
        assert not is_cached(p, hash_inputs({"a": 2}))