"""Layout profiles for Veasy's vertical (9:16) and horizontal (16:9) films.

The vertical profile is the existing 1080x1920 layout, unchanged. The horizontal profile is a
separate layout with its own bands/safe zones, not a scaled vertical frame. Consumers should take
an explicit profile (or `for_format(fmt)`) instead of reading fixed module constants.
"""
from __future__ import annotations

import copy

DEFAULT = "vertical"

PROFILES = {
    "vertical": {
        "aspect": "9:16", "W": 1080, "H": 1920, "FPS": 30,
        "SIDE": 64, "SCENE_TOP": 248, "SCENE_BOTTOM": 1380,
        "CAPTION_BOTTOM": 1552, "CAPTION_LEFT": 140, "CAPTION_RIGHT": 908,
        "RAIL_X": 940, "RAIL_Y": 1100, "HAS_RAIL": True,
    },
    "horizontal": {
        "aspect": "16:9", "W": 1920, "H": 1080, "FPS": 30,
        "SIDE": 96, "SCENE_TOP": 160, "SCENE_BOTTOM": 800,
        "CAPTION_BOTTOM": 920, "CAPTION_LEFT": 96, "CAPTION_RIGHT": 1824,
        "RAIL_X": None, "RAIL_Y": None, "HAS_RAIL": False,
    },
}

ALIASES = {"9:16": "vertical", "portrait": "vertical", "16:9": "horizontal", "landscape": "horizontal"}


def names():
    return tuple(PROFILES)


def get(name=None):
    """Return a copy of a named profile; empty/None is the existing vertical profile."""
    key = name if name not in (None, "") else DEFAULT
    if isinstance(key, dict):
        key = key.get("name") or key.get("profile") or key.get("aspect") or DEFAULT
    key = ALIASES.get(str(key), str(key))
    if key not in PROFILES:
        raise ValueError(f"unknown layout profile {name!r} (has: {', '.join(PROFILES)})")
    return copy.deepcopy(PROFILES[key])


def from_format(fmt=None):
    """The profile a resolved format asks for; an old format without `aspect` stays vertical."""
    if fmt is None:
        return get(DEFAULT)
    if isinstance(fmt, str):
        return get(fmt)
    return get(fmt.get("aspect") or fmt.get("profile") or DEFAULT)


def problems(p):
    """Static sanity checks for a profile dict (used by formats validation/tests)."""
    out = []
    need = ("aspect", "W", "H", "FPS", "SIDE", "SCENE_TOP", "SCENE_BOTTOM",
            "CAPTION_BOTTOM", "CAPTION_LEFT", "CAPTION_RIGHT")
    for k in need:
        if k not in p:
            out.append(f"profile missing {k}")
    if out:
        return out
    if not (0 < p["SIDE"] < p["W"] / 2):
        out.append("SIDE must be inside the frame")
    if not (0 < p["SCENE_TOP"] < p["SCENE_BOTTOM"] < p["CAPTION_BOTTOM"] <= p["H"]):
        out.append("bands must be ordered SCENE_TOP < SCENE_BOTTOM < CAPTION_BOTTOM <= H")
    if not (0 <= p["CAPTION_LEFT"] < p["CAPTION_RIGHT"] <= p["W"]):
        out.append("caption box must be inside the frame")
    if p.get("HAS_RAIL"):
        if p.get("RAIL_X") is None or p.get("RAIL_Y") is None:
            out.append("rail profile needs RAIL_X and RAIL_Y")
        elif not (0 < p["RAIL_X"] < p["W"] and 0 < p["RAIL_Y"] < p["H"]):
            out.append("rail must be inside the frame")
    return out
