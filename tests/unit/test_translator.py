"""Unit tests for the localization catalog loader and Accept-Language negotiator."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from app.i18n.translator import LOCALES_DIR, Translator, translator


@pytest.mark.unit
def test_catalog_key_parity_across_all_languages() -> None:
    catalogs = translator.catalogs
    assert set(catalogs.keys()) == {"en", "hi", "gu"}

    en_keys = set(catalogs["en"].keys())
    assert en_keys, "English catalog must not be empty"
    for lang, entries in catalogs.items():
        assert set(entries.keys()) == en_keys, f"Key mismatch in locale '{lang}'"
        for key, value in entries.items():
            assert value.strip(), f"Empty translation for '{key}' in locale '{lang}'"


@pytest.mark.unit
@pytest.mark.parametrize(
    ("header", "expected"),
    [
        (None, "en"),
        ("", "en"),
        ("en", "en"),
        ("hi", "hi"),
        ("gu", "gu"),
        ("en-US", "en"),
        ("hi-IN", "hi"),
        ("gu-IN", "gu"),
        ("fr-FR", "en"),
        ("de, fr;q=0.8, gu-IN;q=0.6", "gu"),
        ("hi;q=0.4, gu;q=0.9, en;q=0.5", "gu"),
        ("hi;q=0, en;q=0.5", "en"),
        ("*", "en"),
        ("es;q=invalid, hi;q=0.7", "hi"),
        ("jp;q=1.5, gu;q=0.6", "gu"),
    ],
)
def test_negotiate_language(header: str | None, expected: str) -> None:
    assert translator.negotiate_language(header) == expected


@pytest.mark.unit
def test_translate_supports_all_three_languages() -> None:
    en_msg = translator.translate("reservation.created", language="en")
    hi_msg = translator.translate("reservation.created", language="hi")
    gu_msg = translator.translate("reservation.created", language="gu")

    assert en_msg == "Reservation created successfully."
    assert hi_msg == "आरक्षण सफलतापूर्वक बनाया गया।"
    assert gu_msg == "અનામત સફળતાપૂર્વક બનાવવામાં આવી છે."


@pytest.mark.unit
def test_translate_interpolates_dynamic_parameters() -> None:
    msg = translator.translate(
        "inventory.insufficient_stock",
        language="en",
        params={"requested_quantity": 6, "available_quantity": 3},
    )
    assert "6" in msg
    assert "3" in msg


@pytest.mark.unit
def test_translate_leaves_missing_placeholder_intact() -> None:
    msg = translator.translate("inventory.duplicate_sku", language="en", params={})
    assert "{sku}" in msg


@pytest.mark.unit
def test_translate_falls_back_to_english_and_key_for_missing_entries(tmp_path: Path) -> None:
    (tmp_path / "en.json").write_text(
        json.dumps({"only.en": "English only message."}), encoding="utf-8"
    )
    (tmp_path / "hi.json").write_text(json.dumps({}), encoding="utf-8")
    (tmp_path / "gu.json").write_text(json.dumps({}), encoding="utf-8")

    custom = Translator(locales_dir=tmp_path)
    assert custom.translate("only.en", language="hi") == "English only message."
    assert custom.translate("nonexistent.key", language="gu") == "nonexistent.key"


@pytest.mark.unit
def test_translator_raises_for_missing_catalog_file(tmp_path: Path) -> None:
    with pytest.raises(FileNotFoundError):
        Translator(locales_dir=tmp_path)


@pytest.mark.unit
def test_translator_rejects_non_object_catalog(tmp_path: Path) -> None:
    for lang in ("en", "hi", "gu"):
        (tmp_path / f"{lang}.json").write_text('["not", "a", "dict"]', encoding="utf-8")
    with pytest.raises(ValueError, match="JSON object"):
        Translator(locales_dir=tmp_path)


@pytest.mark.unit
def test_locales_directory_uses_utf8() -> None:
    for lang in ("en", "hi", "gu"):
        path = LOCALES_DIR / f"{lang}.json"
        data = json.loads(path.read_text(encoding="utf-8"))
        assert isinstance(data, dict)
