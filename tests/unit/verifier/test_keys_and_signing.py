import stat
from pathlib import Path

import pytest

from orderwitness.verifier.keys import (
    PRIVATE_KEY_FILE,
    PUBLIC_KEY_FILE,
    generate_key,
    load_private_key,
)
from orderwitness.verifier.signing import is_valid, key_id, load_public_key, sign

PAYLOAD = {"verdict": "mechanism_supported", "arms": [1, 2, 3], "nested": {"b": 1, "a": 2}}


@pytest.fixture
def key_dir(tmp_path: Path) -> Path:
    directory = tmp_path / "verifier"
    generate_key(directory)
    return directory


def mode(path: Path) -> int:
    return stat.S_IMODE(path.stat().st_mode)


def test_key_files_are_private(key_dir: Path) -> None:
    assert mode(key_dir) == 0o700
    assert mode(key_dir / PRIVATE_KEY_FILE) == 0o600
    assert (key_dir / PUBLIC_KEY_FILE).read_bytes().startswith(b"-----BEGIN PUBLIC KEY-----")


def test_an_existing_key_is_never_overwritten(key_dir: Path) -> None:
    before = (key_dir / PRIVATE_KEY_FILE).read_bytes()
    with pytest.raises(FileExistsError):
        generate_key(key_dir)
    assert (key_dir / PRIVATE_KEY_FILE).read_bytes() == before


def test_a_readable_private_key_is_refused(key_dir: Path) -> None:
    (key_dir / PRIVATE_KEY_FILE).chmod(0o644)
    with pytest.raises(PermissionError, match="readable"):
        load_private_key(key_dir)


def test_signatures_verify_and_ignore_key_order(key_dir: Path) -> None:
    private = load_private_key(key_dir)
    public = load_public_key((key_dir / PUBLIC_KEY_FILE).read_bytes())
    signature = sign(private, PAYLOAD)
    reordered = {"nested": {"a": 2, "b": 1}, "arms": [1, 2, 3], "verdict": "mechanism_supported"}
    assert is_valid(public, reordered, signature)
    assert key_id(public) == key_id(private.public_key())


@pytest.mark.parametrize(
    "tampered",
    [
        {**PAYLOAD, "verdict": "order_witness_only"},
        {**PAYLOAD, "arms": [1, 2]},
        {**PAYLOAD, "extra": True},
    ],
)
def test_any_change_to_the_payload_breaks_the_signature(key_dir: Path, tampered: dict) -> None:  # type: ignore[type-arg]
    private = load_private_key(key_dir)
    public = load_public_key((key_dir / PUBLIC_KEY_FILE).read_bytes())
    assert not is_valid(public, tampered, sign(private, PAYLOAD))


def test_another_key_or_a_garbled_signature_fails(key_dir: Path, tmp_path: Path) -> None:
    other = tmp_path / "other"
    generate_key(other)
    signature = sign(load_private_key(key_dir), PAYLOAD)
    other_public = load_public_key((other / PUBLIC_KEY_FILE).read_bytes())
    assert not is_valid(other_public, PAYLOAD, signature)
    own_public = load_public_key((key_dir / PUBLIC_KEY_FILE).read_bytes())
    assert not is_valid(own_public, PAYLOAD, "not base64!")
    assert not is_valid(own_public, PAYLOAD, signature[:-4] + "AAAA")
