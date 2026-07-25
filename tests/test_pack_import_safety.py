"""Path-traversal protection for pack import, which takes a caller-supplied filename."""

import pytest

from api.services.discovery import import_company_pack


@pytest.mark.parametrize(
    "pack_name",
    [
        "../../config.yaml",
        "../.env",
        "/etc/passwd",
        "subdir/pack.yaml",
        "..\\..\\config.yaml",
    ],
)
def test_rejects_paths_outside_packs_dir(pack_name):
    with pytest.raises(ValueError):
        import_company_pack(pack_name)


@pytest.mark.parametrize("pack_name", ["notes.txt", "config", "pack.json"])
def test_rejects_non_yaml_extensions(pack_name):
    with pytest.raises(ValueError):
        import_company_pack(pack_name)


def test_missing_pack_raises_not_found():
    with pytest.raises(FileNotFoundError):
        import_company_pack("definitely_missing_pack.yaml")
