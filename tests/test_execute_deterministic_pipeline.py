from pathlib import Path

from scripts.execute_deterministic_pipeline import sha256


def test_sha256_reads_exact_source(tmp_path: Path):
    source = tmp_path / "source.bin"
    source.write_bytes(b"deterministic")
    assert sha256(source) == "0badac3c6df445ad3aea62da1350683923aba37c685978afed96a515d12921a3"
