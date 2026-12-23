#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Riot Client presence: the Riot Client tells friends it is open on its own,
apart from League, so hiding only League still shows the player online.
"""

import os
from pathlib import Path
from typing import Optional

import requests

PRODUCT = "riot_client"
TIMEOUT_S = 2.0


def _lockfile() -> Path:
    return Path(os.environ.get("LOCALAPPDATA", "")) / "Riot Games" / "Riot Client" / "Config" / "lockfile"


def _request(method: str, path: str, body: Optional[dict] = None) -> requests.Response:
    _name, _pid, port, password, _protocol = _lockfile().read_text(encoding="utf-8").split(":")
    response = requests.request(method, f"https://127.0.0.1:{port}{path}", auth=("riot", password),
                                json=body, verify=False, timeout=TIMEOUT_S)
    response.raise_for_status()
    return response


def set_state(puuid: str, state: str) -> bool:
    """Show the Riot Client as *state* to friends. False when it could not be changed."""
    if not _lockfile().exists():
        return True  # no Riot Client, nothing to show
    try:
        presences = _request("GET", "/chat/v4/presences").json().get("presences") or []
        mine = next((p for p in presences if p.get("puuid") == puuid and p.get("product") == PRODUCT), None)
        if mine is None or mine.get("state") == state:
            return True
        # Everything else of the presence stays as the Riot Client wrote it
        body = {key: mine.get(key) for key in ("msg", "private", "packedData", "parties")}
        body["shared"] = {key: mine.get(key)
                          for key in ("actor", "details", "location", "patchline", "platform", "product", "time")}
        _request("PUT", "/chat/v3/me", {**body, "state": state})
        return True
    except (OSError, ValueError, requests.RequestException):
        return False
