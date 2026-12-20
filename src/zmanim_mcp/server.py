"""Zmanim MCP server: Jewish prayer times (zmanim) for any location, computed locally."""

import datetime
from importlib.metadata import PackageNotFoundError, version as _pkg_version
from enum import Enum
from typing import Annotated, Optional

from dateutil import tz
from fastmcp import FastMCP
from fastmcp.tools import ToolResult
from mcp.types import ToolAnnotations
from pydantic import AfterValidator, BaseModel, Field
from zmanim.util.geo_location import GeoLocation
from zmanim.zmanim_calendar import ZmanimCalendar


try:
    __version__ = _pkg_version("zmanim-mcp-server")
except PackageNotFoundError:  # running from a source checkout
    __version__ = "0.0.0"

mcp = FastMCP(
    "zmanim_mcp",
    version=__version__,
    instructions=(
        "Calculates Jewish prayer times (zmanim) locally from coordinates; no network access. "
        "Every tool needs latitude, longitude and an IANA time zone: resolve a place name to "
        "these yourself before calling. Use zmanim_get_daily_times for a full day's schedule, "
        "zmanim_get_shabbat_times for candle lighting and Havdalah, and the narrower tools "
        "when only one kind of time is asked for."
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


LocationName = Annotated[
    str,
    Field(
        description=(
            "Display label for the place, echoed back in the result (e.g. 'Jerusalem', "
            "'New York, NY'). Not geocoded: the calculation uses latitude and longitude only."
        ),
        min_length=1,
        max_length=100,
    ),
]
Latitude = Annotated[
    float,
    Field(description="Latitude in decimal degrees, north positive (e.g. 40.7128 for New York).", ge=-90.0, le=90.0),
]
Longitude = Annotated[
    float,
    Field(description="Longitude in decimal degrees, east positive (e.g. -74.0060 for New York).", ge=-180.0, le=180.0),
]
TimeZone = Annotated[
    str,
    Field(
        description="IANA time zone of the location (e.g. 'America/New_York', 'Asia/Jerusalem'). Times are returned in this zone.",
        min_length=1,
    ),
    AfterValidator(_validate_time_zone),
]
CalculationDate = Annotated[
    Optional[datetime.date],
    Field(description="Date to calculate for, YYYY-MM-DD. Defaults to today's date in the given time zone."),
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

READ_ONLY = dict(read_only_hint=True, destructive_hint=False, idempotent_hint=True, open_world_hint=False)

ZmanTime = Optional[datetime.datetime]


def _time_field(description: str):
    return Field(
        default=None,
        description=f"{description} ISO 8601 with UTC offset; null if it does not occur on this date at this latitude.",
    )


# ============================================================================
# Output models
# ============================================================================

class LocationResult(BaseModel):
    location: str = Field(description="The location label that was passed in.")
    date: datetime.date = Field(description="Date the times were calculated for.")
    time_zone: str = Field(description="IANA time zone the times are expressed in.")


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


class ShabbatResult(BaseModel):
    location: str = Field(description="The location label that was passed in.")
    time_zone: str = Field(description="IANA time zone the times are expressed in.")
    friday: datetime.date = Field(description="Friday on which this Shabbat begins.")
    saturday: datetime.date = Field(description="Saturday on which this Shabbat ends.")
    candle_lighting_offset_minutes: int = Field(description="Minutes before Friday sunset used for candle lighting.")
    candle_lighting: ZmanTime = _time_field("Friday candle lighting time.")
    friday_sunset: ZmanTime = _time_field("Friday sunset, when Shabbat begins.")
    havdalah: ZmanTime = _time_field("Saturday nightfall (tzeis, 72 minutes after sunset), when Shabbat ends.")


class DailyResult(LocationResult):
    alos_hashachar: ZmanTime = _time_field("Dawn (alos hashachar), 72 minutes before sunrise.")
    sunrise: ZmanTime = _time_field("Sea-level sunrise.")
    sof_zman_shema_mga: ZmanTime = _time_field("Latest Shema per the Magen Avraham.")
    sof_zman_shema_gra: ZmanTime = _time_field("Latest Shema per the GR\"A.")
    sof_zman_tefila_mga: ZmanTime = _time_field("Latest morning Amidah per the Magen Avraham.")
    sof_zman_tefila_gra: ZmanTime = _time_field("Latest morning Amidah per the GR\"A.")
    chatzos: ZmanTime = _time_field("Midday (chatzos).")
    mincha_gedola: ZmanTime = _time_field("Earliest Mincha.")
    mincha_ketana: ZmanTime = _time_field("Mincha ketana.")
    plag_hamincha: ZmanTime = _time_field("Plag hamincha.")
    sunset: ZmanTime = _time_field("Sea-level sunset.")
    tzeis_hakochavim: ZmanTime = _time_field("Nightfall (tzeis), 72 minutes after sunset.")


# ============================================================================
# Helpers
# ============================================================================

def resolve_date(date: Optional[datetime.date], time_zone: str) -> datetime.date:
    """The requested date, or today's date in the location's time zone."""
    return date or datetime.datetime.now(tz.gettz(time_zone)).date()


def make_calendar(location: str, latitude: float, longitude: float, time_zone: str,
                  date: datetime.date, candle_lighting_offset: int = 18) -> ZmanimCalendar:
    geo = GeoLocation(name=location, latitude=latitude, longitude=longitude, time_zone=time_zone)
    return ZmanimCalendar(candle_lighting_offset=candle_lighting_offset, geo_location=geo, date=date)


def fmt(dt: Optional[datetime.datetime]) -> str:
    return dt.strftime("%I:%M %p").lstrip("0") if dt else "N/A"


def header(title: str, location: str, date_text: str, time_zone: str) -> str:
    return f"# {title}\n\n**Location:** {location}  \n**Date:** {date_text}  \n**Time zone:** {time_zone}\n"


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
    location: LocationName,
    latitude: Latitude,
    longitude: Longitude,
    time_zone: TimeZone,
    date: CalculationDate = None,
    response_format: OutputFormat = ResponseFormat.MARKDOWN,
) -> ToolResult:
    """Get sea-level sunrise and sunset for one location and date.

    Use this when only sunrise or sunset is asked for. For the halachic times built on them
    (dawn, Shema, chatzos, nightfall) use zmanim_get_daily_times instead.
    Calculated locally with the NOAA algorithm; no network calls.
    """
    day = resolve_date(date, time_zone)
    cal = make_calendar(location, latitude, longitude, time_zone, day)
    r = SunriseSunsetResult(location=location, date=day, time_zone=time_zone,
                            sunrise=cal.sunrise(), sunset=cal.sunset())
    md = header("Sunrise and Sunset", location, day.strftime("%B %d, %Y"), time_zone) + (
        f"\n- **Sunrise:** {fmt(r.sunrise)}\n- **Sunset:** {fmt(r.sunset)}\n"
    ) + polar_note(r.sunrise, r.sunset)
    return respond(r, md, response_format)


@mcp.tool(
    name="zmanim_get_shema_times",
    annotations=ToolAnnotations(title="Get Latest Time for Morning Shema", **READ_ONLY),
    output_schema=ShemaResult.model_json_schema(),
)
async def get_shema_times(
    location: LocationName,
    latitude: Latitude,
    longitude: Longitude,
    time_zone: TimeZone,
    date: CalculationDate = None,
    response_format: OutputFormat = ResponseFormat.MARKDOWN,
) -> ToolResult:
    """Get the latest time to recite the morning Shema (sof zman krias Shema) for one location and date.

    Returns both the Magen Avraham time (earlier, more stringent) and the GR"A time.
    Use this when the question is only about Shema; for the latest Amidah use
    zmanim_get_tefila_times, and for a full day's schedule use zmanim_get_daily_times.
    """
    day = resolve_date(date, time_zone)
    cal = make_calendar(location, latitude, longitude, time_zone, day)
    r = ShemaResult(location=location, date=day, time_zone=time_zone,
                    sof_zman_shema_gra=cal.sof_zman_shma_gra(), sof_zman_shema_mga=cal.sof_zman_shma_mga())
    md = header("Latest Time for Shema", location, day.strftime("%B %d, %Y"), time_zone) + (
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
    location: LocationName,
    latitude: Latitude,
    longitude: Longitude,
    time_zone: TimeZone,
    date: CalculationDate = None,
    response_format: OutputFormat = ResponseFormat.MARKDOWN,
) -> ToolResult:
    """Get the latest time for the morning Amidah of Shacharis (sof zman tefila) for one location and date.

    Returns both the Magen Avraham time (earlier) and the GR"A time. Use this when the question
    is only about Shacharis; for Shema use zmanim_get_shema_times, and for a full day's
    schedule use zmanim_get_daily_times.
    """
    day = resolve_date(date, time_zone)
    cal = make_calendar(location, latitude, longitude, time_zone, day)
    r = TefilaResult(location=location, date=day, time_zone=time_zone,
                     sof_zman_tefila_gra=cal.sof_zman_tfila_gra(), sof_zman_tefila_mga=cal.sof_zman_tfila_mga())
    md = header("Latest Time for Shacharis (Tefila)", location, day.strftime("%B %d, %Y"), time_zone) + (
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
    location: LocationName,
    latitude: Latitude,
    longitude: Longitude,
    time_zone: TimeZone,
    date: CalculationDate = None,
    response_format: OutputFormat = ResponseFormat.MARKDOWN,
) -> ToolResult:
    """Get the afternoon (Mincha) times for one location and date: chatzos, mincha gedola, mincha ketana, plag hamincha and sunset.

    Use this when the question is about when Mincha can be prayed. Seasonal hours follow
    the GR"A (sunrise to sunset). For a full day's schedule use zmanim_get_daily_times.
    """
    day = resolve_date(date, time_zone)
    cal = make_calendar(location, latitude, longitude, time_zone, day)
    r = MinchaResult(location=location, date=day, time_zone=time_zone,
                     chatzos=cal.chatzos(), mincha_gedola=cal.mincha_gedola(),
                     mincha_ketana=cal.mincha_ketana(), plag_hamincha=cal.plag_hamincha(),
                     sunset=cal.sunset())
    md = header("Mincha (Afternoon Prayer) Times", location, day.strftime("%B %d, %Y"), time_zone) + (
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
    location: LocationName,
    latitude: Latitude,
    longitude: Longitude,
    time_zone: TimeZone,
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
    out which Friday is meant. Havdalah is nightfall 72 minutes after Saturday sunset; some
    communities end Shabbat earlier. Does not cover Yom Tov.
    """
    start = resolve_date(date, time_zone)
    # weekday(): Friday == 4, Saturday == 5
    friday = start - datetime.timedelta(days=1) if start.weekday() == 5 else start + datetime.timedelta(days=(4 - start.weekday()) % 7)
    saturday = friday + datetime.timedelta(days=1)
    fri = make_calendar(location, latitude, longitude, time_zone, friday, candle_lighting_offset)
    sat = make_calendar(location, latitude, longitude, time_zone, saturday)
    r = ShabbatResult(location=location, time_zone=time_zone, friday=friday, saturday=saturday,
                      candle_lighting_offset_minutes=candle_lighting_offset,
                      candle_lighting=fri.candle_lighting(), friday_sunset=fri.sunset(),
                      havdalah=sat.tzais_72())
    md = header("Shabbat Times", location,
                f"{friday.strftime('%A, %B %d')} to {saturday.strftime('%A, %B %d, %Y')}", time_zone) + (
        f"\n- **Candle lighting (Friday):** {fmt(r.candle_lighting)} ({candle_lighting_offset} minutes before sunset)\n"
        f"- **Sunset (Shabbat begins):** {fmt(r.friday_sunset)}\n"
        f"- **Havdalah (Saturday night):** {fmt(r.havdalah)} (72 minutes after sunset)\n\n"
        "*Candle lighting customs vary by community; Jerusalem uses 40 minutes.*\n"
    ) + polar_note(r.candle_lighting, r.havdalah)
    return respond(r, md, response_format)


@mcp.tool(
    name="zmanim_get_daily_times",
    annotations=ToolAnnotations(title="Get All Daily Zmanim", **READ_ONLY),
    output_schema=DailyResult.model_json_schema(),
)
async def get_daily_times(
    location: LocationName,
    latitude: Latitude,
    longitude: Longitude,
    time_zone: TimeZone,
    date: CalculationDate = None,
    response_format: OutputFormat = ResponseFormat.MARKDOWN,
) -> ToolResult:
    """Get the full day's zmanim for one location and date, from dawn to nightfall.

    Includes dawn, sunrise, latest Shema and Amidah (MG"A and GR"A), chatzos, the Mincha
    times, sunset and nightfall. Use this for a day's schedule or when several times are
    needed; it is a superset of the sunrise/sunset, Shema, tefila and Mincha tools. For
    candle lighting and Havdalah use zmanim_get_shabbat_times.
    """
    day = resolve_date(date, time_zone)
    cal = make_calendar(location, latitude, longitude, time_zone, day)
    r = DailyResult(
        location=location, date=day, time_zone=time_zone,
        alos_hashachar=cal.alos_72(), sunrise=cal.sunrise(),
        sof_zman_shema_mga=cal.sof_zman_shma_mga(), sof_zman_shema_gra=cal.sof_zman_shma_gra(),
        sof_zman_tefila_mga=cal.sof_zman_tfila_mga(), sof_zman_tefila_gra=cal.sof_zman_tfila_gra(),
        chatzos=cal.chatzos(), mincha_gedola=cal.mincha_gedola(), mincha_ketana=cal.mincha_ketana(),
        plag_hamincha=cal.plag_hamincha(), sunset=cal.sunset(), tzeis_hakochavim=cal.tzais_72(),
    )
    md = header("Daily Zmanim", location, day.strftime("%B %d, %Y"), time_zone) + (
        "\n## Morning\n\n"
        f"- **Alos HaShachar (dawn):** {fmt(r.alos_hashachar)} (72 minutes before sunrise)\n"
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
        f"- **Tzeis HaKochavim (nightfall):** {fmt(r.tzeis_hakochavim)} (72 minutes after sunset)\n"
    ) + polar_note(r.alos_hashachar, r.sunrise, r.sunset, r.tzeis_hakochavim)
    return respond(r, md, response_format)


def main():
    """Entry point for the package."""
    mcp.run(transport="stdio", show_banner=False)


if __name__ == "__main__":
    main()
