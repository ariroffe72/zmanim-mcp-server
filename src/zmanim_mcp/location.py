"""Resolve where to calculate zmanim for: coordinates, a place name, or the user's default location.

Coordinates are used as given and never leave the machine. Place names are looked up with a
Nominatim-compatible geocoder (OpenStreetMap by default), cached, and rate limited to the
public service's policy of one request per second. Time zones are inferred offline.
"""

import asyncio
import os
import re
import time
from collections import OrderedDict
from dataclasses import dataclass
from enum import Enum
from typing import Optional

import httpx2
from dateutil import tz
from fastmcp.exceptions import ToolError
from fastmcp.server.dependencies import get_http_headers
from tzfpy import get_tz

try:
    from zmanim_mcp._version import __version__
except ImportError:  # loaded by file path, e.g. a host running `server.py:mcp` without installing the package
    from _version import __version__

DEFAULT_LOCATION_ENV = "ZMANIM_DEFAULT_LOCATION"
DEFAULT_LOCATION_HEADER = "x-zmanim-default-location"
GEOCODER_URL_ENV = "ZMANIM_GEOCODER_URL"
DEFAULT_GEOCODER_URL = "https://nominatim.openstreetmap.org/search"
_MIN_REQUEST_INTERVAL = 1.0  # seconds; Nominatim public usage policy
_CACHE_SIZE = 1024


class LocationSource(str, Enum):
    COORDINATES = "coordinates"
    PLACE_LOOKUP = "place_lookup"
    DEFAULT_LOCATION = "default_location"


@dataclass(frozen=True)
class ResolvedLocation:
    name: str
    latitude: float
    longitude: float
    time_zone: str
    source: LocationSource
    note: Optional[str] = None


# ---------------------------------------------------------------------------
# Coordinates
# ---------------------------------------------------------------------------

_DECIMAL_PAIR = re.compile(r"^\s*([+-]?\d{1,3}(?:\.\d+)?)\s*[,;\s]\s*([+-]?\d{1,3}(?:\.\d+)?)\s*$")
# One component: degrees, optional minutes and seconds, e.g. 42°00'31.1", 42.0086°, 42 0 31.1
_DMS = r"""(?P<deg>\d{1,3}(?:\.\d+)?)\s*(?:°|º|deg|d)?\s*
           (?:(?P<min>\d{1,2}(?:\.\d+)?)\s*(?:'|′|’|m)?\s*)?
           (?:(?P<sec>\d{1,2}(?:\.\d+)?)\s*(?:"|″|”|''|s)?\s*)?"""
# Hemisphere after the number (42°00'31"N) or before it (N 42.0086)
_COMPONENT_SUFFIX = re.compile(_DMS + r"(?P<hemi>[NSEW])\b", re.IGNORECASE | re.VERBOSE)
_COMPONENT_PREFIX = re.compile(r"(?P<hemi>[NSEW])\s*" + _DMS, re.IGNORECASE | re.VERBOSE)


def parse_coordinates(text: str) -> Optional[tuple[float, float]]:
    """Parse 'lat, lon' in decimal degrees or degrees/minutes/seconds with N/S/E/W.

    Returns (latitude, longitude), or None if the text does not look like coordinates.
    Raises ToolError if it looks like coordinates but is out of range.
    """
    m = _DECIMAL_PAIR.match(text)
    if m:
        return _check_range(float(m.group(1)), float(m.group(2)), text)

    stripped = text.strip()
    if not re.search(r"\d", stripped):
        return None
    if re.search(r"\d\s*[°º\"″”'’′]*\s*[NSEW]\s*$", stripped, re.IGNORECASE):
        components = _COMPONENT_SUFFIX
    elif re.match(r"[NSEW]\s*\d", stripped, re.IGNORECASE):
        components = _COMPONENT_PREFIX
    else:
        return None
    lat = lon = None
    for c in components.finditer(stripped):
        hemi = c.group("hemi").upper()
        value = float(c.group("deg")) + float(c.group("min") or 0) / 60 + float(c.group("sec") or 0) / 3600
        if hemi in "SW":
            value = -value
        if hemi in "NS" and lat is None:
            lat = value
        elif hemi in "EW" and lon is None:
            lon = value
    if lat is None or lon is None:
        return None
    return _check_range(lat, lon, text)


def _check_range(lat: float, lon: float, text: str) -> tuple[float, float]:
    if not (-90 <= lat <= 90 and -180 <= lon <= 180):
        raise ToolError(f"Coordinates {text!r} are out of range: latitude must be -90..90 and longitude -180..180.")
    return lat, lon


# ---------------------------------------------------------------------------
# Time zones
# ---------------------------------------------------------------------------

def infer_time_zone(latitude: float, longitude: float) -> str:
    """IANA time zone for a point, computed offline."""
    zone = get_tz(longitude, latitude)
    if not zone or tz.gettz(zone) is None:
        raise ToolError(f"Could not determine the time zone at {latitude}, {longitude}; pass time_zone explicitly.")
    return zone


# ---------------------------------------------------------------------------
# Place lookup
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class Match:
    name: str
    latitude: float
    longitude: float
    country_code: Optional[str]
    other_countries: tuple[str, ...] = ()  # same postal code elsewhere, when the query was a bare code


_cache: "OrderedDict[str, list[dict]]" = OrderedDict()
_rate_lock = asyncio.Lock()
_last_request = 0.0


def _user_agent() -> str:
    return f"zmanim-mcp-server/{__version__}"


async def _lookup(query: str) -> list[dict]:
    """Geocoder results for a query, cached (keys ignore case and spacing)."""
    key = " ".join(query.lower().split())
    if key in _cache:
        _cache.move_to_end(key)
        return _cache[key]
    results = await _request(query)
    _cache[key] = results
    if len(_cache) > _CACHE_SIZE:
        _cache.popitem(last=False)
    return results


async def geocode(query: str, preferred_country: Optional[str] = None) -> Match:
    """Look up a place name, postal code or address and return the best match.

    A bare postal code often exists in several countries. Rather than stop to ask, take the
    match in the preferred country (the user's default location's country) if there is one,
    else the geocoder's top match, and report the other countries so the agent can confirm.
    """
    results = await _lookup(query)
    if not results:
        raise ToolError(
            f"Could not find a place matching {query!r}. Ask the user for a more specific place: "
            "a city with its state or country, or a postal code with its country."
        )

    def cc(r: dict) -> Optional[str]:
        return (r.get("address") or {}).get("country_code")

    best = results[0]
    if preferred_country:
        best = next((r for r in results if cc(r) == preferred_country), best)

    others: list[str] = []
    if best.get("addresstype") == "postcode":
        for r in results:
            country = (r.get("address") or {}).get("country")
            if r.get("addresstype") == "postcode" and cc(r) != cc(best) and country and country not in others:
                others.append(country)

    return Match(best["display_name"], float(best["lat"]), float(best["lon"]), cc(best), tuple(others))


async def _request(query: str) -> list[dict]:
    global _last_request
    url = os.environ.get(GEOCODER_URL_ENV) or DEFAULT_GEOCODER_URL
    params = {"q": query, "format": "jsonv2", "limit": 5, "addressdetails": 1, "accept-language": "en"}
    async with _rate_lock:
        wait = _MIN_REQUEST_INTERVAL - (time.monotonic() - _last_request)
        if wait > 0:
            await asyncio.sleep(wait)
        try:
            async with httpx2.AsyncClient(timeout=10, headers={"User-Agent": _user_agent()}) as client:
                response = await client.get(url, params=params)
                response.raise_for_status()
                return response.json()
        except Exception as exc:
            raise ToolError(
                "Place lookup is unavailable right now. Pass latitude and longitude instead "
                f"(the agent may know them for well-known places). Detail: {type(exc).__name__}."
            ) from exc
        finally:
            _last_request = time.monotonic()


# ---------------------------------------------------------------------------
# Resolution
# ---------------------------------------------------------------------------

def default_location() -> Optional[str]:
    """The user's default location: the HTTP header (hosted, per user) or the environment variable (local)."""
    header = get_http_headers(include={DEFAULT_LOCATION_HEADER}).get(DEFAULT_LOCATION_HEADER, "").strip()
    return header or os.environ.get(DEFAULT_LOCATION_ENV, "").strip() or None


async def _country_of_default() -> Optional[str]:
    """Country of the user's default location, used to settle ambiguous postal codes.

    Only for a default given as a place name (already looked up and cached); a default given
    as coordinates is never sent to the geocoder.
    """
    default = default_location()
    if not default or parse_coordinates(default):
        return None
    try:
        return (await geocode(default)).country_code
    except ToolError:
        return None


async def _resolve_text(
    text: str, source: LocationSource
) -> tuple[str, float, float, LocationSource, Optional[str]]:
    coords = parse_coordinates(text)
    if coords:
        return f"{coords[0]:.4f}, {coords[1]:.4f}", coords[0], coords[1], (
            LocationSource.COORDINATES if source is LocationSource.PLACE_LOOKUP else source
        ), None
    match = await geocode(text)
    note = None
    if match.other_countries:
        preferred = await _country_of_default() if source is LocationSource.PLACE_LOOKUP else None
        if preferred and preferred != match.country_code:
            match = await geocode(text, preferred)
        if match.other_countries:
            note = (
                f"{text!r} is also a postal code in {', '.join(match.other_countries)}. Tell the user "
                "which place these times are for; if they meant another country, call again with "
                f"'{text}, <country>'."
            )
    return match.name, match.latitude, match.longitude, source, note


async def resolve_location(
    place: Optional[str],
    latitude: Optional[float],
    longitude: Optional[float],
    time_zone: Optional[str],
) -> ResolvedLocation:
    """Decide where to calculate for. Order: explicit coordinates, place, default location."""
    if (latitude is None) != (longitude is None):
        raise ToolError("Give both latitude and longitude, or neither (use place instead).")

    if latitude is not None and longitude is not None:
        name = place.strip() if place and place.strip() else f"{latitude:.4f}, {longitude:.4f}"
        lat, lon, source, note = latitude, longitude, LocationSource.COORDINATES, None
    elif place and place.strip():
        name, lat, lon, source, note = await _resolve_text(place.strip(), LocationSource.PLACE_LOOKUP)
    elif (default := default_location()):
        name, lat, lon, source, note = await _resolve_text(default, LocationSource.DEFAULT_LOCATION)
    else:
        raise ToolError(
            "No location given and the user has no default location set. Ask the user where they are: "
            "a city or a postal code is enough. Do not ask for coordinates or a time zone."
        )

    return ResolvedLocation(
        name=name,
        latitude=lat,
        longitude=lon,
        time_zone=time_zone or infer_time_zone(lat, lon),
        source=source,
        note=note,
    )
