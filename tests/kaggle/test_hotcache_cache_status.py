"""Unit tests for the cache-hit logic in kaggle/hotcache_runner.py (no network)."""
import importlib.util
import sys
from pathlib import Path

RUNNER = Path(__file__).resolve().parents[2] / "kaggle" / "hotcache_runner.py"


def load_runner(shm):
    spec = importlib.util.spec_from_file_location("hotcache_runner", RUNNER)
    mod = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = mod
    spec.loader.exec_module(mod)
    mod.SHM = shm
    return mod


def make_shards(mod):
    return [mod.Shard("a-00001.gguf", 10, "x", "q/a-00001.gguf"),
            mod.Shard("a-00002.gguf", 20, "y", "q/a-00002.gguf")]


def test_empty_cache_is_not_runnable(tmp_path):
    mod = load_runner(tmp_path / "missing")
    st = mod.cache_status(make_shards(mod), 30)
    assert st.hit_ratio == 0.0
    assert not st.runnable
    assert st.bytes_missing == 30


def test_partial_and_size_mismatch(tmp_path):
    mod = load_runner(tmp_path)
    (tmp_path / "a-00001.gguf").write_bytes(b"0" * 10)
    (tmp_path / "a-00002.gguf").write_bytes(b"0" * 5)  # truncated download
    st = mod.cache_status(make_shards(mod), 30)
    assert st.shard_status == {"a-00001.gguf": "PRESENT", "a-00002.gguf": "SIZE_MISMATCH"}
    assert abs(st.hit_ratio - 10 / 30) < 1e-9
    assert [s.name for s in st.missing] == ["a-00002.gguf"]
    assert not st.runnable


def test_full_cache_is_runnable_and_eta_zero(tmp_path):
    mod = load_runner(tmp_path)
    (tmp_path / "a-00001.gguf").write_bytes(b"0" * 10)
    (tmp_path / "a-00002.gguf").write_bytes(b"0" * 20)
    st = mod.cache_status(make_shards(mod), 30)
    assert st.runnable and st.hit_ratio == 1.0
    assert st.eta_seconds(100) == 0
