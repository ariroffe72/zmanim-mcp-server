"""Zmanim MCP server: Jewish prayer times (zmanim) for any location."""

import datetime
import hashlib
import json
from enum import Enum
from typing import Annotated, Optional

import fastmcp
from dateutil import tz
from fastmcp import FastMCP
from fastmcp.tools import ToolResult
from mcp.types import ToolAnnotations
from mcp_types.version import HANDSHAKE_PROTOCOL_VERSIONS, MODERN_PROTOCOL_VERSIONS
from starlette.requests import Request
from starlette.responses import Response
from pydantic import AfterValidator, BaseModel, Field
from zmanim.util.geo_location import GeoLocation
from zmanim.zmanim_calendar import ZmanimCalendar

try:
    from zmanim_mcp._version import __version__
    from zmanim_mcp.location import (
        LocationSource, ResolvedLocation, resolve_location,
    )
    from zmanim_mcp import opinions
except ImportError:  # loaded by file path, e.g. a host running `server.py:mcp` without installing the package
    from _version import __version__
    from location import (
        LocationSource, ResolvedLocation, resolve_location,
    )
    import opinions

mcp = FastMCP(
    "zmanim_mcp",
    version=__version__,
    instructions=(
        "Calculates Jewish prayer times (zmanim) for any place. Pass the place as the user said it "
        "(city, postal code, address or coordinates) in `place`, adding the country when you can "
        "infer it; the server looks it up and infers the time zone. Prefer a reasonable guess over "
        "a clarifying question: the result names the place used, so state it in your answer. If the user's location is already known from the conversation, use it. If "
        "no place is given, the user's configured default location is used; if there is none, the "
        "tool says so: then ask the user for a city or postal code, never for coordinates or a time "
        "zone. Check that the resolved `location` in the result is the place the user meant. "
        "Use zmanim_get_daily_times for a full day's schedule, "
        "zmanim_get_shabbat_times for candle lighting and Havdalah, zmanim_get_bein_hashmashos "
        "for twilight, and the narrower tools when only one kind of time is asked for. "
        "Where halachic opinions differ, results list each one with its rule (e.g. '72 minutes "
        "after sunset') and, where sourced, who holds it and the citation. Present the opinion "
        "matching the user's custom, or all of them if it is unknown, and name each by its "
        "`label`. Do not choose an opinion for the user or attribute one that has no attribution."
    ),
)


# ============================================================================
# Shared parameter types
# ============================================================================

class ResponseFormat(str, Enum):
    """Format of the text content. Structured content is returned either way."""
    MARKDOWN = "markdown"
    JSON = "json"


def _validate_time_zone(value: str) -> str:
    if tz.gettz(value) is None:
        raise ValueError(
            f"Unknown time zone {value!r}. Use an IANA identifier such as "
            "'America/New_York', 'Asia/Jerusalem' or 'Europe/London'."
        )
    return value


Place = Annotated[
    Optional[str],
    Field(
        description=(
            "Where to calculate for, as the user said it: a city ('Chicago, IL'), a postal code with "
            "its country ('10001, USA'), an address, or coordinates ('41.88, -87.62' or "
            "'42°00'31\"N 87°42'04\"W'). Add the country you can infer: a bare postal code exists in "
            "many countries, so pass '11598, USA', not '11598'. Don't ask the user just to confirm "
            "the country; the result names the place used. Omit to use the user's default location, if one is configured. Coordinates "
            "are used as given; names are looked up via OpenStreetMap."
        ),
        min_length=1,
        max_length=200,
    ),
]
Latitude = Annotated[
    Optional[float],
    Field(description="Alternative to place: latitude in decimal degrees, north positive. Give with longitude.", ge=-90.0, le=90.0),
]
Longitude = Annotated[
    Optional[float],
    Field(description="Alternative to place: longitude in decimal degrees, east positive. Give with latitude.", ge=-180.0, le=180.0),
]
TimeZone = Annotated[
    Optional[str],
    Field(
        description="IANA time zone (e.g. 'America/Chicago'). Usually omit: it is inferred from the location.",
        min_length=1,
    ),
    AfterValidator(lambda v: v if v is None else _validate_time_zone(v)),
]
CalculationDate = Annotated[
    Optional[datetime.date],
    Field(description="Date to calculate for, YYYY-MM-DD. Defaults to today's date at the location."),
]
OutputFormat = Annotated[
    ResponseFormat,
    Field(description="Format of the text content: 'markdown' for display (default) or 'json' for the same data as the structured content."),
]
CandleLightingOffset = Annotated[
    int,
    Field(
        description="Minutes before Friday sunset to light candles. 18 is common; Jerusalem uses 40.",
        ge=1,
        le=60,
    ),
]

# open_world_hint: place names are looked up with an external geocoder.
READ_ONLY = dict(read_only_hint=True, destructive_hint=False, idempotent_hint=True, open_world_hint=True)

ZmanTime = Optional[datetime.datetime]


def _time_field(description: str):
    return Field(
        default=None,
        description=f"{description} ISO 8601 with UTC offset; null if it does not occur on this date at this latitude.",
    )


# ============================================================================
# Output models
# ============================================================================

class PlaceResult(BaseModel):
    location: str = Field(description="The place the times are for, as resolved. Check it is what the user meant.")
    latitude: float = Field(description="Latitude used for the calculation.")
    longitude: float = Field(description="Longitude used for the calculation.")
    time_zone: str = Field(description="IANA time zone the times are expressed in.")
    location_source: LocationSource = Field(
        description="How the location was determined: given coordinates, a place lookup, or the user's default location."
    )
    location_note: Optional[str] = Field(
        default=None,
        description="Set when the place was ambiguous and a best guess was used; tell the user which place it is.",
    )


class LocationResult(PlaceResult):
    date: datetime.date = Field(description="Date the times were calculated for.")


class SunriseSunsetResult(LocationResult):
    sunrise: ZmanTime = _time_field("Sea-level sunrise (hanetz hachama).")
    sunset: ZmanTime = _time_field("Sea-level sunset (shkiah).")


class ShemaResult(LocationResult):
    sof_zman_shema_gra: ZmanTime = _time_field("Latest time for the morning Shema per the GR\"A: 3 seasonal hours after sunrise.")
    sof_zman_shema_mga: ZmanTime = _time_field("Latest time for the morning Shema per the Magen Avraham: 3 seasonal hours after dawn (72 min before sunrise). Earlier than GR\"A.")


class TefilaResult(LocationResult):
    sof_zman_tefila_gra: ZmanTime = _time_field("Latest time for the morning Amidah per the GR\"A: 4 seasonal hours after sunrise.")
    sof_zman_tefila_mga: ZmanTime = _time_field("Latest time for the morning Amidah per the Magen Avraham: 4 seasonal hours after dawn. Earlier than GR\"A.")


class MinchaResult(LocationResult):
    chatzos: ZmanTime = _time_field("Midday (chatzos), halfway between sunrise and sunset.")
    mincha_gedola: ZmanTime = _time_field("Earliest Mincha: half a seasonal hour after chatzos.")
    mincha_ketana: ZmanTime = _time_field("Mincha ketana: 2.5 seasonal hours before sunset, the preferred earliest time.")
    plag_hamincha: ZmanTime = _time_field("Plag hamincha: 1.25 seasonal hours before sunset.")
    sunset: ZmanTime = _time_field("Sunset, the usual latest time for Mincha.")


class OpinionTime(BaseModel):
    id: str = Field(description="Stable id of the opinion, e.g. 'tzeis_8_5_degrees'.")
    label: str = Field(description="How to name it to the user: who holds it and the rule, or the rule alone if unattributed.")
    rule: str = Field(description="How the time is computed, e.g. 'sun 8.5° below the horizon'.")
    time: ZmanTime = _time_field("The time per this opinion.")
    attributed_to: Optional[str] = Field(default=None, description="Who holds this opinion; null if not yet sourced.")
    citation: Optional[str] = Field(default=None, description="Where it is stated; null if not yet sourced.")
    notes: Optional[str] = Field(default=None, description="Custom or usage notes, if any.")


class BeinHashmashosPeriod(BaseModel):
    id: str = Field(description="Stable id of the opinion.")
    label: str = Field(description="How to name it to the user.")
    start: ZmanTime = _time_field("When bein hashmashos begins per this opinion.")
    start_rule: str = Field(description="How the start is computed.")
    end: ZmanTime = _time_field("When it ends (nightfall) per this opinion.")
    end_rule: str = Field(description="How the end is computed.")
    attributed_to: Optional[str] = Field(default=None, description="Who holds this opinion; null if not yet sourced.")
    citation: Optional[str] = Field(default=None, description="Where it is stated; null if not yet sourced.")
    notes: Optional[str] = Field(default=None, description="Custom or usage notes, if any.")


class ShabbatResult(PlaceResult):
    friday: datetime.date = Field(description="Friday on which this Shabbat begins.")
    saturday: datetime.date = Field(description="Saturday on which this Shabbat ends.")
    candle_lighting_offset_minutes: int = Field(description="Minutes before Friday sunset used for candle lighting.")
    candle_lighting: ZmanTime = _time_field("Friday candle lighting time.")
    friday_sunset: ZmanTime = _time_field("Friday sunset, when Shabbat begins.")
    havdalah: list[OpinionTime] = Field(description="When Shabbat ends: Saturday nightfall, one entry per opinion.")


class BeinHashmashosResult(LocationResult):
    sunset: ZmanTime = _time_field("Sea-level sunset (shkiah).")
    periods: list[BeinHashmashosPeriod] = Field(description="Start and end of bein hashmashos, one entry per opinion.")


class DailyResult(LocationResult):
    alos: list[OpinionTime] = Field(description="Dawn (alos hashachar), one entry per opinion.")
    sunrise: ZmanTime = _time_field("Sea-level sunrise.")
    sof_zman_shema_mga: ZmanTime = _time_field("Latest Shema per the Magen Avraham (day from 72 minutes before sunrise to 72 after sunset).")
    sof_zman_shema_gra: ZmanTime = _time_field("Latest Shema per the GR\"A.")
    sof_zman_tefila_mga: ZmanTime = _time_field("Latest morning Amidah per the Magen Avraham.")
    sof_zman_tefila_gra: ZmanTime = _time_field("Latest morning Amidah per the GR\"A.")
    chatzos: ZmanTime = _time_field("Midday (chatzos).")
    mincha_gedola: ZmanTime = _time_field("Earliest Mincha.")
    mincha_ketana: ZmanTime = _time_field("Mincha ketana.")
    plag_hamincha: ZmanTime = _time_field("Plag hamincha.")
    sunset: ZmanTime = _time_field("Sea-level sunset.")
    tzeis: list[OpinionTime] = Field(description="Nightfall (tzeis hakochavim), one entry per opinion.")


# ============================================================================
# Helpers
# ============================================================================

def resolve_date(date: Optional[datetime.date], time_zone: str) -> datetime.date:
    """The requested date, or today's date in the location's time zone."""
    return date or datetime.datetime.now(tz.gettz(time_zone)).date()


def make_calendar(loc: ResolvedLocation, date: datetime.date, candle_lighting_offset: int = 18) -> ZmanimCalendar:
    geo = GeoLocation(name=loc.name, latitude=loc.latitude, longitude=loc.longitude, time_zone=loc.time_zone)
    return ZmanimCalendar(candle_lighting_offset=candle_lighting_offset, geo_location=geo, date=date)


def opinion_times(zman: str, cal: ZmanimCalendar) -> list[OpinionTime]:
    """Every opinion for a zman, earliest first (times that do not occur go last)."""
    items = [
        OpinionTime(id=op.id, label=op.label, rule=op.rule, time=op.time(cal),
                    attributed_to=op.attributed_to or None, citation=op.citation or None, notes=op.notes or None)
        for op in opinions.for_zman(zman)
    ]
    return sorted(items, key=lambda o: (o.time is None, o.time.timestamp() if o.time else 0))


def md_opinions(items: list[OpinionTime]) -> str:
    return "".join(
        f"- **{o.label}:** {fmt(o.time)}" + (f" ({o.citation})" if o.citation else "") + "\n" for o in items
    )


def fmt(dt: Optional[datetime.datetime]) -> str:
    return dt.strftime("%I:%M %p").lstrip("0") if dt else "N/A"


def place_fields(loc: ResolvedLocation) -> dict:
    return dict(location=loc.name, latitude=loc.latitude, longitude=loc.longitude,
                time_zone=loc.time_zone, location_source=loc.source, location_note=loc.note)


SOURCE_NOTE = {
    LocationSource.DEFAULT_LOCATION: " (your default location)",
    LocationSource.PLACE_LOOKUP: "",
    LocationSource.COORDINATES: "",
}


def header(title: str, loc: ResolvedLocation, date_text: str) -> str:
    return (f"# {title}\n\n**Location:** {loc.name}{SOURCE_NOTE[loc.source]}  \n"
            f"**Date:** {date_text}  \n**Time zone:** {loc.time_zone}\n"
            + (f"\n> {loc.note}\n" if loc.note else ""))


def respond(result: BaseModel, markdown: str, response_format: ResponseFormat) -> ToolResult:
    data = result.model_dump(mode="json")
    text = result.model_dump_json(indent=2) if response_format == ResponseFormat.JSON else markdown
    return ToolResult(content=text, structured_content=data)


POLAR_NOTE = "\n*N/A means the time does not occur on this date at this latitude (polar day or night).*\n"


def polar_note(*times: Optional[datetime.datetime]) -> str:
    return POLAR_NOTE if any(t is None for t in times) else ""


# ============================================================================
# Tools
# ============================================================================

@mcp.tool(
    name="zmanim_get_sunrise_sunset",
    annotations=ToolAnnotations(title="Get Sunrise and Sunset Times", **READ_ONLY),
    output_schema=SunriseSunsetResult.model_json_schema(),
)
async def get_sunrise_sunset(
    place: Place = None,
    latitude: Latitude = None,
    longitude: Longitude = None,
    time_zone: TimeZone = None,
    date: CalculationDate = None,
    response_format: OutputFormat = ResponseFormat.MARKDOWN,
) -> ToolResult:
    """Get sea-level sunrise and sunset for one location and date.

    Use this when only sunrise or sunset is asked for. For the halachic times built on them
    (dawn, Shema, chatzos, nightfall) use zmanim_get_daily_times instead.
    Calculated with the NOAA algorithm.
    """
    loc = await resolve_location(place, latitude, longitude, time_zone)
    day = resolve_date(date, loc.time_zone)
    cal = make_calendar(loc, day)
    r = SunriseSunsetResult(**place_fields(loc), date=day,
                            sunrise=cal.sunrise(), sunset=cal.sunset())
    md = header("Sunrise and Sunset", loc, day.strftime("%B %d, %Y")) + (
        f"\n- **Sunrise:** {fmt(r.sunrise)}\n- **Sunset:** {fmt(r.sunset)}\n"
    ) + polar_note(r.sunrise, r.sunset)
    return respond(r, md, response_format)


@mcp.tool(
    name="zmanim_get_shema_times",
    annotations=ToolAnnotations(title="Get Latest Time for Morning Shema", **READ_ONLY),
    output_schema=ShemaResult.model_json_schema(),
)
async def get_shema_times(
    place: Place = None,
    latitude: Latitude = None,
    longitude: Longitude = None,
    time_zone: TimeZone = None,
    date: CalculationDate = None,
    response_format: OutputFormat = ResponseFormat.MARKDOWN,
) -> ToolResult:
    """Get the latest time to recite the morning Shema (sof zman krias Shema) for one location and date.

    Returns both the Magen Avraham time (earlier, more stringent) and the GR"A time.
    Use this when the question is only about Shema; for the latest Amidah use
    zmanim_get_tefila_times, and for a full day's schedule use zmanim_get_daily_times.
    """
    loc = await resolve_location(place, latitude, longitude, time_zone)
    day = resolve_date(date, loc.time_zone)
    cal = make_calendar(loc, day)
    r = ShemaResult(**place_fields(loc), date=day,
                    sof_zman_shema_gra=cal.sof_zman_shma_gra(), sof_zman_shema_mga=cal.sof_zman_shma_mga())
    md = header("Latest Time for Shema", loc, day.strftime("%B %d, %Y")) + (
        f"\n- **Magen Avraham (MG\"A):** {fmt(r.sof_zman_shema_mga)}\n"
        f"- **Vilna Gaon (GR\"A):** {fmt(r.sof_zman_shema_gra)}\n\n"
        "*The MG\"A time is earlier and more stringent.*\n"
    ) + polar_note(r.sof_zman_shema_gra, r.sof_zman_shema_mga)
    return respond(r, md, response_format)


@mcp.tool(
    name="zmanim_get_tefila_times",
    annotations=ToolAnnotations(title="Get Latest Time for Morning Amidah", **READ_ONLY),
    output_schema=TefilaResult.model_json_schema(),
)
async def get_tefila_times(
    place: Place = None,
    latitude: Latitude = None,
    longitude: Longitude = None,
    time_zone: TimeZone = None,
    date: CalculationDate = None,
    response_format: OutputFormat = ResponseFormat.MARKDOWN,
) -> ToolResult:
    """Get the latest time for the morning Amidah of Shacharis (sof zman tefila) for one location and date.

    Returns both the Magen Avraham time (earlier) and the GR"A time. Use this when the question
    is only about Shacharis; for Shema use zmanim_get_shema_times, and for a full day's
    schedule use zmanim_get_daily_times.
    """
    loc = await resolve_location(place, latitude, longitude, time_zone)
    day = resolve_date(date, loc.time_zone)
    cal = make_calendar(loc, day)
    r = TefilaResult(**place_fields(loc), date=day,
                     sof_zman_tefila_gra=cal.sof_zman_tfila_gra(), sof_zman_tefila_mga=cal.sof_zman_tfila_mga())
    md = header("Latest Time for Shacharis (Tefila)", loc, day.strftime("%B %d, %Y")) + (
        f"\n- **Magen Avraham (MG\"A):** {fmt(r.sof_zman_tefila_mga)}\n"
        f"- **Vilna Gaon (GR\"A):** {fmt(r.sof_zman_tefila_gra)}\n\n"
        "*The MG\"A time is earlier and more stringent.*\n"
    ) + polar_note(r.sof_zman_tefila_gra, r.sof_zman_tefila_mga)
    return respond(r, md, response_format)


@mcp.tool(
    name="zmanim_get_mincha_times",
    annotations=ToolAnnotations(title="Get Mincha (Afternoon Prayer) Times", **READ_ONLY),
    output_schema=MinchaResult.model_json_schema(),
)
async def get_mincha_times(
    place: Place = None,
    latitude: Latitude = None,
    longitude: Longitude = None,
    time_zone: TimeZone = None,
    date: CalculationDate = None,
    response_format: OutputFormat = ResponseFormat.MARKDOWN,
) -> ToolResult:
    """Get the afternoon (Mincha) times for one location and date: chatzos, mincha gedola, mincha ketana, plag hamincha and sunset.

    Use this when the question is about when Mincha can be prayed. Seasonal hours follow
    the GR"A (sunrise to sunset). For a full day's schedule use zmanim_get_daily_times.
    """
    loc = await resolve_location(place, latitude, longitude, time_zone)
    day = resolve_date(date, loc.time_zone)
    cal = make_calendar(loc, day)
    r = MinchaResult(**place_fields(loc), date=day,
                     chatzos=cal.chatzos(), mincha_gedola=cal.mincha_gedola(),
                     mincha_ketana=cal.mincha_ketana(), plag_hamincha=cal.plag_hamincha(),
                     sunset=cal.sunset())
    md = header("Mincha (Afternoon Prayer) Times", loc, day.strftime("%B %d, %Y")) + (
        f"\n- **Chatzos (midday):** {fmt(r.chatzos)}\n"
        f"- **Mincha Gedola (earliest):** {fmt(r.mincha_gedola)}\n"
        f"- **Mincha Ketana (preferred earliest):** {fmt(r.mincha_ketana)}\n"
        f"- **Plag HaMincha:** {fmt(r.plag_hamincha)}\n"
        f"- **Sunset:** {fmt(r.sunset)}\n"
    ) + polar_note(r.chatzos, r.sunset)
    return respond(r, md, response_format)


@mcp.tool(
    name="zmanim_get_shabbat_times",
    annotations=ToolAnnotations(title="Get Shabbat Candle Lighting and Havdalah Times", **READ_ONLY),
    output_schema=ShabbatResult.model_json_schema(),
)
async def get_shabbat_times(
    place: Place = None,
    latitude: Latitude = None,
    longitude: Longitude = None,
    time_zone: TimeZone = None,
    date: Annotated[
        Optional[datetime.date],
        Field(description=(
            "Any date in the week wanted, YYYY-MM-DD. The Shabbat returned is the one starting on the "
            "Friday on or after this date, or the current one if it is a Saturday. Defaults to today "
            "in the given time zone."
        )),
    ] = None,
    response_format: OutputFormat = ResponseFormat.MARKDOWN,
    candle_lighting_offset: CandleLightingOffset = 18,
) -> ToolResult:
    """Get Friday candle lighting and Saturday-night Havdalah times for one Shabbat at a location.

    Finds the Shabbat for the given date (see the date parameter), so the caller need not work
    out which Friday is meant. Havdalah is given once per nightfall opinion, each labeled
    with its rule and, where sourced, who holds it. Present the one the user follows, or all.
    Does not cover Yom Tov.
    """
    loc = await resolve_location(place, latitude, longitude, time_zone)
    start = resolve_date(date, loc.time_zone)
    # weekday(): Friday == 4, Saturday == 5
    friday = start - datetime.timedelta(days=1) if start.weekday() == 5 else start + datetime.timedelta(days=(4 - start.weekday()) % 7)
    saturday = friday + datetime.timedelta(days=1)
    fri = make_calendar(loc, friday, candle_lighting_offset)
    sat = make_calendar(loc, saturday)
    r = ShabbatResult(**place_fields(loc), friday=friday, saturday=saturday,
                      candle_lighting_offset_minutes=candle_lighting_offset,
                      candle_lighting=fri.candle_lighting(), friday_sunset=fri.sunset(),
                      havdalah=opinion_times("tzeis", sat))
    md = header("Shabbat Times", loc,
                f"{friday.strftime('%A, %B %d')} to {saturday.strftime('%A, %B %d, %Y')}") + (
        f"\n- **Candle lighting (Friday):** {fmt(r.candle_lighting)} ({candle_lighting_offset} minutes before sunset)\n"
        f"- **Sunset (Shabbat begins):** {fmt(r.friday_sunset)}\n"
        "\n## Havdalah (Saturday night)\n\n" + md_opinions(r.havdalah) +
        "\n*Candle lighting customs vary by community; Jerusalem uses 40 minutes. "
        "Follow your community's custom for which Havdalah time to keep.*\n"
    ) + polar_note(r.candle_lighting, *(o.time for o in r.havdalah))
    return respond(r, md, response_format)


@mcp.tool(
    name="zmanim_get_daily_times",
    annotations=ToolAnnotations(title="Get All Daily Zmanim", **READ_ONLY),
    output_schema=DailyResult.model_json_schema(),
)
async def get_daily_times(
    place: Place = None,
    latitude: Latitude = None,
    longitude: Longitude = None,
    time_zone: TimeZone = None,
    date: CalculationDate = None,
    response_format: OutputFormat = ResponseFormat.MARKDOWN,
) -> ToolResult:
    """Get the full day's zmanim for one location and date, from dawn to nightfall.

    Includes dawn, sunrise, latest Shema and Amidah (MG"A and GR"A), chatzos, the Mincha
    times, sunset, and dawn and nightfall per each opinion. Use this for a day's schedule or
    when several times are needed; it is a superset of the sunrise/sunset, Shema, tefila and
    Mincha tools. For candle lighting and Havdalah use zmanim_get_shabbat_times; for the span
    of twilight use zmanim_get_bein_hashmashos.
    """
    loc = await resolve_location(place, latitude, longitude, time_zone)
    day = resolve_date(date, loc.time_zone)
    cal = make_calendar(loc, day)
    r = DailyResult(
        **place_fields(loc), date=day,
        alos=opinion_times("alos", cal), sunrise=cal.sunrise(),
        sof_zman_shema_mga=cal.sof_zman_shma_mga(), sof_zman_shema_gra=cal.sof_zman_shma_gra(),
        sof_zman_tefila_mga=cal.sof_zman_tfila_mga(), sof_zman_tefila_gra=cal.sof_zman_tfila_gra(),
        chatzos=cal.chatzos(), mincha_gedola=cal.mincha_gedola(), mincha_ketana=cal.mincha_ketana(),
        plag_hamincha=cal.plag_hamincha(), sunset=cal.sunset(),
        tzeis=opinion_times("tzeis", cal),
    )
    md = header("Daily Zmanim", loc, day.strftime("%B %d, %Y")) + (
        "\n## Morning\n\n"
        "### Alos HaShachar (dawn)\n\n" + md_opinions(r.alos) + "\n"
        f"- **Sunrise:** {fmt(r.sunrise)}\n"
        f"- **Latest Shema (MG\"A):** {fmt(r.sof_zman_shema_mga)}\n"
        f"- **Latest Shema (GR\"A):** {fmt(r.sof_zman_shema_gra)}\n"
        f"- **Latest Shacharis (MG\"A):** {fmt(r.sof_zman_tefila_mga)}\n"
        f"- **Latest Shacharis (GR\"A):** {fmt(r.sof_zman_tefila_gra)}\n"
        "\n## Afternoon\n\n"
        f"- **Chatzos (midday):** {fmt(r.chatzos)}\n"
        f"- **Mincha Gedola:** {fmt(r.mincha_gedola)}\n"
        f"- **Mincha Ketana:** {fmt(r.mincha_ketana)}\n"
        f"- **Plag HaMincha:** {fmt(r.plag_hamincha)}\n"
        "\n## Evening\n\n"
        f"- **Sunset:** {fmt(r.sunset)}\n"
        "\n### Tzeis HaKochavim (nightfall)\n\n" + md_opinions(r.tzeis)
    ) + polar_note(r.sunrise, r.sunset, *(o.time for o in r.alos + r.tzeis))
    return respond(r, md, response_format)


@mcp.tool(
    name="zmanim_get_bein_hashmashos",
    annotations=ToolAnnotations(title="Get Bein Hashmashos (Twilight) Times", **READ_ONLY),
    output_schema=BeinHashmashosResult.model_json_schema(),
)
async def get_bein_hashmashos(
    place: Place = None,
    latitude: Latitude = None,
    longitude: Longitude = None,
    time_zone: TimeZone = None,
    date: CalculationDate = None,
    response_format: OutputFormat = ResponseFormat.MARKDOWN,
) -> ToolResult:
    """Get the start and end of bein hashmashos (halachic twilight) after sunset, per each opinion.

    Use this when the question is about twilight itself: when a day ends for a mitzvah, a
    bris or a yahrzeit, or when the period of doubt begins and ends. Opinions can differ by
    an hour, so return all of them unless the user's custom is known. For nightfall alongside
    the rest of the day use zmanim_get_daily_times; for the end of Shabbat use
    zmanim_get_shabbat_times.
    """
    loc = await resolve_location(place, latitude, longitude, time_zone)
    day = resolve_date(date, loc.time_zone)
    cal = make_calendar(loc, day)
    periods = []
    for op in opinions.for_zman("bein_hashmashos_start"):
        end = opinions.OPINIONS[op.ends_with]
        attribution = op.attributed_to or end.attributed_to
        label = f"{attribution} ({op.rule} until {end.rule})" if attribution else f"{op.rule} until {end.rule}"
        periods.append(BeinHashmashosPeriod(
            id=op.id, label=label, start=op.time(cal), start_rule=op.rule, end=end.time(cal), end_rule=end.rule,
            attributed_to=attribution or None, citation=op.citation or None, notes=op.notes or None,
        ))
    r = BeinHashmashosResult(**place_fields(loc), date=day, sunset=cal.sunset(), periods=periods)
    md = header("Bein Hashmashos (Twilight)", loc, day.strftime("%B %d, %Y")) + (
        f"\n**Sunset:** {fmt(r.sunset)}\n\n" + "".join(
            f"- **{p.label}:** {fmt(p.start)} to {fmt(p.end)}" + (f" ({p.citation})" if p.citation else "") + "\n"
            for p in r.periods
        ) + "\n*Which opinion to follow depends on your community's custom; ask your rabbi.*\n"
    ) + polar_note(r.sunset, *(t for p in r.periods for t in (p.start, p.end)))
    return respond(r, md, response_format)


# ============================================================================
# Server Card (MCP extension io.modelcontextprotocol/server-card, SEP-2127)
# Served at <streamable-http-url>/server-card when running over HTTP.
# ============================================================================

SERVER_CARD_MEDIA_TYPE = "application/mcp-server-card+json"
SERVER_CARD_CORS = {
    "Access-Control-Allow-Origin": "*",
    "Access-Control-Allow-Methods": "GET",
    "Access-Control-Allow-Headers": "Content-Type, If-None-Match",
    "Access-Control-Expose-Headers": "ETag",
}


def build_server_card(mcp_url: str) -> dict:
    """The Server Card for this server, pointing at the given streamable-HTTP URL."""
    return {
        "$schema": "https://static.modelcontextprotocol.io/schemas/v1/server-card.schema.json",
        "name": "io.github.ariroffe72/zmanim-mcp-server",
        "title": "Zmanim MCP Server",
        "version": __version__,
        "description": "Jewish prayer times (zmanim) for any location, with each halachic opinion labeled.",
        "websiteUrl": "https://github.com/ariroffe72/zmanim-mcp-server",
        "repository": {"url": "https://github.com/ariroffe72/zmanim-mcp-server", "source": "github"},
        "remotes": [{
            "type": "streamable-http",
            "url": mcp_url,
            "headers": [{
                "name": "X-Zmanim-Default-Location",
                "description": (
                    "Optional default location used when a question names no place: a city or "
                    "postal code, or coordinates."
                ),
                "isRequired": False,
                "isSecret": False,
            }],
            "supportedProtocolVersions": [*HANDSHAKE_PROTOCOL_VERSIONS, *MODERN_PROTOCOL_VERSIONS],
        }],
    }


def _public_mcp_url(request: Request) -> str:
    """The streamable-HTTP URL as the client sees it, honoring proxy headers."""
    scheme = request.headers.get("x-forwarded-proto", request.url.scheme).split(",")[0].strip()
    host = request.headers.get("x-forwarded-host", request.headers.get("host", request.url.netloc)).split(",")[0].strip()
    path = request.url.path.removesuffix("/server-card")
    return f"{scheme}://{host}{path}"


@mcp.custom_route(f"{fastmcp.settings.streamable_http_path.rstrip('/')}/server-card", methods=["GET", "OPTIONS"])
async def server_card(request: Request) -> Response:
    if request.method == "OPTIONS":
        return Response(status_code=204, headers=SERVER_CARD_CORS)
    body = json.dumps(build_server_card(_public_mcp_url(request)), indent=2).encode()
    etag = '"' + hashlib.sha256(body).hexdigest()[:32] + '"'
    headers = {**SERVER_CARD_CORS, "ETag": etag, "Cache-Control": "public, max-age=3600"}
    if request.headers.get("if-none-match") == etag:
        return Response(status_code=304, headers=headers)
    return Response(body, media_type=SERVER_CARD_MEDIA_TYPE, headers=headers)


def main():
    """Entry point for the package."""
    mcp.run(transport="stdio", show_banner=False)


if __name__ == "__main__":
    main()
