#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Interface language
The language of Dalia's menus: the
League client's, else English. The texts live in the DALIA-I18n plugin
(locales/<language>.json, keyed by their English text); Dalia serves the
language's texts to the plugins at /i18n.
"""

import json
from functools import lru_cache
from pathlib import Path
from typing import Dict, Optional

from utils.core.logging import get_logger

log = get_logger()

ENGLISH = "en"

# Every language the League client ships, by the name it gives itself
LANGUAGES: Dict[str, str] = {
    "en": "English",
    "fr": "Français",
    "de": "Deutsch",
    "es_ES": "Español (España)",
    "es_MX": "Español (Latinoamérica)",
    "pt_BR": "Português (Brasil)",
    "it": "Italiano",
    "pl": "Polski",
    "ro": "Română",
    "hu": "Magyar",
    "cs": "Čeština",
    "el": "Ελληνικά",
    "ru": "Русский",
    "tr": "Türkçe",
    "ar": "العربية",
    "ja": "日本語",
    "ko": "한국어",
    "zh_CN": "简体中文",
    "zh_TW": "繁體中文",
    "th": "ไทย",
    "vi": "Tiếng Việt",
    "id": "Bahasa Indonesia",
}

RIGHT_TO_LEFT = {"ar"}

# Client locales whose language comes in more than one variant
_LOCALE_LANGUAGES = {
    "es_AR": "es_MX",
    "es_MX": "es_MX",
    "es_ES": "es_ES",
    "pt_BR": "pt_BR",
    "zh_CN": "zh_CN",
    "zh_MY": "zh_CN",
    "zh_TW": "zh_TW",
    "zh_HK": "zh_TW",
}


def language_for_locale(locale: Optional[str]) -> str:
    """The language Dalia uses for a client locale (fr_FR -> fr), English if none fits."""
    if not locale:
        return ENGLISH
    locale = locale.replace("-", "_")
    if locale in _LOCALE_LANGUAGES:
        return _LOCALE_LANGUAGES[locale]
    language = locale.split("_")[0].lower()
    return language if language in LANGUAGES else ENGLISH


def locales_dir() -> Path:
    from utils.integration.pengu_loader import PENGU_DIR
    return Path(PENGU_DIR) / "plugins" / "DALIA-I18n" / "locales"


@lru_cache(maxsize=32)
def _read_strings(path: Path, mtime_ns: int, ctime_ns: int, size: int, inode: int) -> Dict[str, str]:
    strings = json.loads(path.read_text(encoding="utf-8"))
    return {k: v for k, v in strings.items() if isinstance(k, str) and isinstance(v, str) and v}


def load_strings(language: str, directory: Optional[Path] = None) -> Dict[str, str]:
    """English text -> translation for a language ({} for English or a missing file)."""
    if language == ENGLISH:
        return {}
    path = (directory or locales_dir()) / f"{language}.json"
    try:
        stat = path.stat()
        strings = _read_strings(path, stat.st_mtime_ns, stat.st_ctime_ns, stat.st_size, stat.st_ino)
    except FileNotFoundError:
        log.warning(f"[I18N] No texts for {language} ({path})")
        return {}
    except (OSError, ValueError) as e:
        log.warning(f"[I18N] Could not read {path}: {e}")
        return {}
    return dict(strings)


def current_language(shared_state=None) -> str:
    """The language Dalia's menus use right now."""
    client_locale = getattr(shared_state, "current_locale", None) if shared_state else None
    return language_for_locale(client_locale)


def i18n_payload(shared_state=None) -> dict:
    """What the plugins load: the language, its direction and its texts."""
    language = current_language(shared_state)
    return {
        "language": language,
        "direction": "rtl" if language in RIGHT_TO_LEFT else "ltr",
        "strings": load_strings(language),
    }
