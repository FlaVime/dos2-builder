"""Links to the Divinity: Original Sin 2 wiki on Fextralife, the most complete one for the Definitive Edition.

The wiki is in English, so skills and talents use their English names from the game files, and items use
data/game/item_names_en.json (Russian name -> English, paired through the game's localization handles).
A page link goes straight to the article; when the wiki names a page differently, "search" finds it.
Nothing is downloaded: the links open in the browser.
"""
from __future__ import annotations

import json
import os
from functools import lru_cache
from urllib.parse import quote, quote_plus

from .gamedata import data_dir

SITE = "divinityoriginalsin2.wiki.fextralife.com"


@lru_cache(maxsize=1)
def _item_names() -> dict[str, str]:
    path = os.path.join(data_dir(), "item_names_en.json")
    if not os.path.exists(path):
        return {}
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def item_english(name_ru: str) -> str:
    return _item_names().get(name_ru, "")


def page(english: str) -> str:
    return f"https://{SITE}/{quote(english.replace(' ', '+'), safe='+()')}"


def search(english: str) -> str:
    return "https://www.google.com/search?q=" + quote_plus(f'site:{SITE} "{english}"')


def links_html(english: str, color: str) -> str:
    if not english:
        return ""
    return (f"<a href='{page(english)}' style='color:{color}'>Страница в вики</a>"
            f"&nbsp;&nbsp;&nbsp;<a href='{search(english)}' style='color:{color}'>Найти в вики</a>")


def open_page(english: str) -> None:
    from PySide6.QtCore import QUrl
    from PySide6.QtGui import QDesktopServices
    QDesktopServices.openUrl(QUrl(page(english)))


def open_search(english: str) -> None:
    from PySide6.QtCore import QUrl
    from PySide6.QtGui import QDesktopServices
    QDesktopServices.openUrl(QUrl(search(english)))
