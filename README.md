# Zmanim MCP Server

<!-- mcp-name: io.github.ariroffe72/zmanim-mcp-server -->

[![PyPI version](https://badge.fury.io/py/zmanim-mcp-server.svg)](https://pypi.org/project/zmanim-mcp-server/)
[![Downloads](https://pepy.tech/badge/zmanim-mcp-server)](https://pepy.tech/project/zmanim-mcp-server)
[![MCP Registry](https://img.shields.io/badge/MCP-Registry-blue)](https://registry.modelcontextprotocol.io/v0/servers?search=zmanim)
[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](https://opensource.org/licenses/MIT)

[![GitHub Stars](https://img.shields.io/github/stars/ariroffe72/zmanim-mcp-server)](https://github.com/ariroffe72/zmanim-mcp-server/stargazers)
[![Last Commit](https://img.shields.io/github/last-commit/ariroffe72/zmanim-mcp-server)](https://github.com/ariroffe72/zmanim-mcp-server/commits/main)

A comprehensive MCP server for calculating Jewish prayer times (zmanim).

A comprehensive Model Context Protocol (MCP) server for calculating Jewish prayer times (zmanim) using the python-zmanim library.

## Overview

This MCP server provides tools to calculate various Jewish prayer times and astronomical times for any location worldwide. It uses the python-zmanim library, which is a Python port of the KosherJava project, implementing accurate astronomical calculations based on the NOAA algorithm.

## Features

### Available Tools

1. **zmanim_get_sunrise_sunset** - Get sunrise and sunset times
2. **zmanim_get_shema_times** - Get latest times for reciting the morning Shema (GR"A and MG"A opinions)
3. **zmanim_get_tefila_times** - Get latest times for morning prayer/Shacharis (GR"A and MG"A opinions)
4. **zmanim_get_mincha_times** - Get times for afternoon prayer including Mincha Gedola, Mincha Ketana, and Plag HaMincha
5. **zmanim_get_shabbat_times** - Get Friday candle lighting and Saturday-night Havdalah for the Shabbat of a given week
6. **zmanim_get_daily_times** - Get a comprehensive set of all daily zmanim
7. **zmanim_get_bein_hashmashos** - Get the start and end of bein hashmashos (twilight) per each opinion

### Key Features

- ✅ Support for multiple halachic opinions (GR"A, MG"A)
- ✅ Accurate NOAA-based astronomical calculations
- ✅ Any place on Earth: say it the way you would (city, postal code, address) or give coordinates
- ✅ Optional default location, so everyday questions need no location at all
- ✅ Time zone inferred automatically from the location
- ✅ Optional date specification (defaults to today)
- ✅ Typed structured output (MCP `outputSchema`) on every tool, plus Markdown or JSON text
- ✅ Customizable candle lighting offset
- ✅ Clear validation errors for bad time zones, dates and coordinates
- ✅ Run it locally for privacy and offline use, or use the hosted server with no install
- ✅ No API keys; with coordinates, the local server makes no network calls

## Two ways to use it: local or hosted

The same server runs in two places. Pick the one that fits you:

| | **Local** (runs on your machine) | **Hosted** (remote URL) |
|---|---|---|
| **Privacy** | With coordinates, your location never leaves your computer | Your location is sent to the hosted server to compute times |
| **Works offline** | Yes, with coordinates | No, needs internet |
| **Setup** | Needs Python 3.11+ and `uvx` | Nothing to install: paste a URL |
| **Updates** | Update the package yourself | Always the latest version |
| **Best for** | Privacy, offline use, developers | Quick setup, web and mobile clients |

Both expose the same tools and return the same times.

### Option 1: Local (private, offline)

Requires Python 3.11+.

```bash
uvx zmanim-mcp-server
```

Add to your `claude_desktop_config.json`:
```json
{
  "mcpServers": {
    "zmanim": {
      "command": "uvx",
      "args": ["zmanim-mcp-server"]
    }
  }
}
```

### Option 2: Hosted (no install)

Connect any MCP client that supports remote servers (streamable HTTP) to:

```
https://principal-maroon-koi.fastmcp.app/mcp
```

In Claude, add it as a custom connector with that URL. In clients configured by JSON:
```json
{
  "mcpServers": {
    "zmanim": {
      "type": "http",
      "url": "https://principal-maroon-koi.fastmcp.app/mcp"
    }
  }
}
```

The hosted server publishes an [MCP Server Card](https://github.com/modelcontextprotocol/experimental-ext-server-card) at `https://principal-maroon-koi.fastmcp.app/mcp/server-card` for client discovery.

## Your location

Just ask naturally. The assistant passes your place to the server as you said it:

- A city: `Chicago, IL`, `Bnei Brak`, `Golders Green, London`
- A postal code **with its country**: `10001, USA`, `M5V 3L9, Canada` or on its own (`11598`). The same code often exists in several countries, so the server picks the most likely one (the country of your default location, if set) and the answer names the place it used, so you can correct it
- An address
- Coordinates, in decimal (`41.88, -87.62`) or degrees/minutes/seconds (`42°00'31"N 87°42'04"W`)

The time zone is worked out from the location; you never need to give it.

**How place names are looked up:** coordinates are used as given and never leave the server. Place names are looked up with [OpenStreetMap's Nominatim](https://nominatim.org/) (only the place name is sent), then cached. For the most privacy, use coordinates.

### Set a default location

Most questions are about home. Set a default once and you can just ask "When does the fast end today?" The default can be a place name or coordinates (coordinates keep it fully private). A place named in the question always takes priority.

**Local:** set the `ZMANIM_DEFAULT_LOCATION` environment variable:
```json
{
  "mcpServers": {
    "zmanim": {
      "command": "uvx",
      "args": ["zmanim-mcp-server"],
      "env": { "ZMANIM_DEFAULT_LOCATION": "41.88, -87.62" }
    }
  }
}
```

**Hosted:** send the `X-Zmanim-Default-Location` header, if your client supports custom headers:
```json
{
  "mcpServers": {
    "zmanim": {
      "type": "http",
      "url": "https://principal-maroon-koi.fastmcp.app/mcp",
      "headers": { "X-Zmanim-Default-Location": "Chicago, IL" }
    }
  }
}
```

**Advanced:** `ZMANIM_GEOCODER_URL` points place lookup at any Nominatim-compatible service (for example a self-hosted Nominatim, or a commercial provider with your key in the URL).

## Usage Examples

```
What time is the latest I can say Shema in Jerusalem tomorrow?
```
```
When are candle lighting and Havdalah this week in Golders Green?
```
```
Give me all the zmanim for 10001, USA today.
```
```
When is nightfall tonight? (uses your default location)
```

## Zmanim Explained

### Morning Times

- **Alos HaShachar (Dawn)**: First light. Given per each opinion (degrees or minutes before sunrise)
- **Sunrise (Hanetz HaChama)**: When the sun rises above the horizon
- **Sof Zman Krias Shema**: Latest time to recite the morning Shema
  - **GR"A**: 3 hours after sunrise
  - **MG"A**: 3 temporal hours from dawn (typically earlier)
- **Sof Zman Tefila**: Latest time for morning prayer (Shacharis)
  - **GR"A**: 4 hours after sunrise
  - **MG"A**: 4 temporal hours from dawn (typically earlier)

### Afternoon Times

- **Chatzos**: Solar noon, midpoint between sunrise and sunset
- **Mincha Gedola**: Earliest time for afternoon prayer (30 minutes after midday)
- **Mincha Ketana**: Preferred earliest time for Mincha (2.5 hours before sunset)
- **Plag HaMincha**: 1.25 hours before sunset (latest time according to some opinions)

### Evening Times

- **Sunset (Shkiah)**: When the sun sets below the horizon
- **Bein HaShmashos**: Twilight, the period of doubt between day and night. When it begins and ends is debated; each opinion is given
- **Tzeis HaKochavim**: Nightfall, when stars appear. Given per each opinion (degrees or minutes after sunset)

### Shabbat & Holidays

- **Candle Lighting**: Typically 18-40 minutes before sunset (varies by community)
- **Havdalah**: When Shabbat ends, at Saturday-night Tzeis. Given per each nightfall opinion; follow your community's custom

## Halachic Opinions

The server supports calculations according to different halachic authorities:

- **GR"A (Vilna Gaon)**: Calculates day from sunrise to sunset
- **MG"A (Magen Avraham)**: Calculates day from dawn (72 minutes before sunrise) to nightfall (72 minutes after sunset)

Dawn, nightfall (and Havdalah) and bein hashmashos are given once per opinion. Opinions differ in how they measure:

- **Degrees**: when the sun is a given number of degrees below the horizon (e.g. 8.5°)
- **Fixed minutes**: clock minutes before sunrise or after sunset (e.g. 72 minutes)
- **Proportional (zmaniyos) minutes**: minutes that scale with the length of the day (1/60 of a seasonal hour)

Every result lists each opinion with its rule and, where sourced, who holds it and the citation, so you (or your AI assistant) can follow your own custom.

### Adding or correcting an opinion

The opinions live in one data file, [`src/zmanim_mcp/opinions.toml`](src/zmanim_mcp/opinions.toml). Each entry gives the zman, the method, the value, and who holds it with a citation. Contributions with sources are welcome. No code changes are needed, and the server checks the file when it starts.

## Response Formats

### Markdown Format (default)
Human-readable format with clear headers and organized sections, perfect for display.

### JSON Format
The same data as the structured content, as JSON text.

### Structured content
Every tool always returns MCP structured content matching its declared `outputSchema`. Times are ISO 8601 strings with the location's UTC offset (e.g. `2026-12-25T16:16:04-05:00`), or `null` when the time does not occur on that date (polar day or night).

## Input Parameters

All tools accept the following parameters, all optional:

- **place**: Where to calculate for: a city, a postal code with its country, an address, or coordinates. Omit to use the default location
- **latitude** / **longitude**: Alternative to `place`, in decimal degrees (give both)
- **time_zone**: IANA time zone; normally omitted, since it is inferred from the location
- **date**: Date in YYYY-MM-DD format (defaults to today at the location)
- **response_format**: "markdown" or "json" (defaults to markdown)

For Shabbat times:
- **date** is any day of the week wanted: the tool returns the Shabbat starting on the Friday on or after it (or the current Shabbat if the date is a Saturday)
- **candle_lighting_offset**: Minutes before Friday sunset (1-60, default 18)

Every result includes the resolved `location`, `latitude`, `longitude`, `time_zone` and `location_source` (`coordinates`, `place_lookup` or `default_location`), so you can confirm which place the times are for.

## Technical Details

### Calculations
- Uses the NOAA (National Oceanic and Atmospheric Administration) algorithm
- Accounts for atmospheric refraction
- Timezone-aware using IANA timezone database
- Elevation can be incorporated in calculations

### Dependencies
- **fastmcp** (4.2+): Standalone FastMCP framework
- **zmanim**: Python port of KosherJava zmanim library
- **pydantic** (2.12+): Input validation and output schemas
- **python-dateutil**: Time zone handling
- **tzfpy**: Offline time zone lookup from coordinates
- **httpx2**: Place lookup requests

## Troubleshooting

### Server not appearing in MCP client
1. Check that the path in your configuration is correct
2. Ensure Python and all dependencies are installed
3. Verify the configuration file syntax is valid JSON
4. Restart your MCP client after configuration changes

### Times showing as "N/A"
This occurs for locations near the poles where the sun doesn't rise or set on certain days. Markdown shows "N/A" and structured content returns `null` for those times.

### Times are for the wrong place
Every result names the place it used (`location`). If it's wrong, be more specific: add the state or country (`Springfield, MA`, `75004, France`), or give coordinates.

### "Place lookup is unavailable"
The place-name lookup service couldn't be reached. Coordinates (and places looked up before) still work.

## License

This MCP server uses the python-zmanim library, which is licensed under the GNU Lesser General Public License v2 or later (LGPLv2+), ported from the KosherJava project.

## Credits

- Based on the [python-zmanim](https://github.com/pinnymz/python-zmanim) library by pinnymz
- Original Java library: [KosherJava](https://github.com/KosherJava/zmanim) by Eliyahu Hershfeld
- NOAA astronomical calculations

## Support

For issues related to:
- **This MCP server**: Please open an issue with details about your configuration and the problem
- **Zmanim calculations**: Refer to the [python-zmanim repository](https://github.com/pinnymz/python-zmanim)
- **Halachic questions**: Consult your local rabbi or posek

## Future Enhancements

Potential additions to consider:
- Hebrew date calculations
- Fast day times
- Molad calculations
- Holiday determination
- Custom opinion configurations
- Multi-day range queries
- Export to calendar formats (iCal)

---

**Note**: This server is for informational purposes. For practical halachic decisions, please consult a qualified rabbi.
