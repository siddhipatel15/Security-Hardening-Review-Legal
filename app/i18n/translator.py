"""Centralized UTF-8 localization catalog loader and Accept-Language negotiator."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

LOCALES_DIR = Path(__file__).resolve().parent / "locales"
DEFAULT_SUPPORTED_LANGUAGES: tuple[str, ...] = ("en", "hi", "gu")


class _SafeFormatDict(dict[str, Any]):
    """Leaves unknown placeholders untouched instead of raising KeyError."""

    def __missing__(self, key: str) -> str:
        return "{" + key + "}"


class Translator:
    """Loads locale catalogs and resolves localized messages with fallback."""

    def __init__(
        self,
        locales_dir: Path = LOCALES_DIR,
        default_language: str = "en",
        supported_languages: tuple[str, ...] = DEFAULT_SUPPORTED_LANGUAGES,
    ) -> None:
        self.locales_dir = locales_dir
        self.default_language = default_language.lower()
        self.supported_languages = tuple(lang.lower() for lang in supported_languages)
        self._catalogs: dict[str, dict[str, str]] = {}
        self._load_catalogs()

    def _load_catalogs(self) -> None:
        for lang in self.supported_languages:
            catalog_path = self.locales_dir / f"{lang}.json"
            if not catalog_path.exists():
                raise FileNotFoundError(f"Missing locale catalog: {catalog_path}")
            with catalog_path.open("r", encoding="utf-8") as handle:
                data = json.load(handle)
            if not isinstance(data, dict):
                raise ValueError(f"Locale catalog must be a JSON object: {catalog_path}")
            self._catalogs[lang] = {str(k): str(v) for k, v in data.items()}

    @property
    def catalogs(self) -> dict[str, dict[str, str]]:
        """Expose a shallow copy of loaded catalogs for inspection and tests."""
        return {lang: dict(entries) for lang, entries in self._catalogs.items()}

    def negotiate_language(self, accept_language: str | None) -> str:
        """Resolve best supported language from an HTTP Accept-Language header."""
        if not accept_language or not accept_language.strip():
            return self.default_language

        candidates: list[tuple[float, int, str]] = []
        for index, raw_item in enumerate(accept_language.split(",")):
            item = raw_item.strip()
            if not item:
                continue
            parts = [part.strip() for part in item.split(";")]
            tag = parts[0].lower()
            quality = 1.0
            for param in parts[1:]:
                if param.lower().startswith("q="):
                    try:
                        quality = float(param[2:].strip())
                    except ValueError:
                        quality = 0.0
                    break
            if quality <= 0.0 or quality > 1.0:
                continue
            candidates.append((quality, -index, tag))

        # Higher quality first; preserve header order on ties.
        candidates.sort(reverse=True)

        for _, _, tag in candidates:
            if tag == "*":
                return self.default_language
            if tag in self.supported_languages:
                return tag
            base = tag.split("-", 1)[0]
            if base in self.supported_languages:
                return base

        return self.default_language

    def translate(
        self,
        key: str,
        language: str | None = None,
        params: dict[str, Any] | None = None,
    ) -> str:
        """Translate a message key into the requested language with English fallback."""
        lang = self.negotiate_language(language) if language else self.default_language
        template = self._catalogs.get(lang, {}).get(key)
        if template is None:
            template = self._catalogs.get(self.default_language, {}).get(key, key)
        if params:
            return template.format_map(_SafeFormatDict(params))
        return template


translator = Translator()
