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

### Key Features

- ✅ Support for multiple halachic opinions (GR"A, MG"A)
- ✅ Accurate NOAA-based astronomical calculations
- ✅ Support for any global location with latitude/longitude
- ✅ Timezone-aware calculations
- ✅ Optional date specification (defaults to today)
- ✅ Typed structured output (MCP `outputSchema`) on every tool, plus Markdown or JSON text
- ✅ Customizable candle lighting offset
- ✅ Clear validation errors for bad time zones, dates and coordinates
- ✅ Pure local calculation: no network access, no API keys

## Installation

Requires Python 3.11+ (FastMCP 4.2).

### Via PyPI (Recommended)
```bash
# For use with Claude Desktop or other MCP clients
uvx zmanim-mcp-server
```

### Claude Desktop Configuration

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

## Usage Examples

### Get Sunrise and Sunset

```
Get sunrise and sunset times for New York City today:
- Location: New York, NY
- Latitude: 40.7128
- Longitude: -74.0060
- Time Zone: America/New_York
```

### Get Latest Shema Times

```
What time is the latest I can say Shema in Jerusalem?
- Location: Jerusalem
- Latitude: 31.7683
- Longitude: 35.2137
- Time Zone: Asia/Jerusalem
```

### Get Shabbat Times

```
Get Shabbat candle lighting and Havdalah times for Chicago this Friday:
- Location: Chicago, IL
- Latitude: 41.8781
- Longitude: -87.6298
- Time Zone: America/Chicago
- Candle lighting offset: 18 minutes (can be customized)
```

### Get Complete Daily Schedule

```
Give me all the prayer times for London today:
- Location: London
- Latitude: 51.5074
- Longitude: -0.1278
- Time Zone: Europe/London
```

## Zmanim Explained

### Morning Times

- **Alos HaShachar (Dawn)**: First light, 72 minutes before sunrise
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
- **Tzeis HaKochavim**: Nightfall, when stars appear (72 minutes after sunset)

### Shabbat & Holidays

- **Candle Lighting**: Typically 18-40 minutes before sunset (varies by community)
- **Havdalah**: When Shabbat ends, typically at Tzeis (72 minutes after sunset)

## Halachic Opinions

The server supports calculations according to different halachic authorities:

- **GR"A (Vilna Gaon)**: Calculates day from sunrise to sunset
- **MG"A (Magen Avraham)**: Calculates day from dawn (72 minutes before sunrise) to nightfall

## Response Formats

### Markdown Format (default)
Human-readable format with clear headers and organized sections, perfect for display.

### JSON Format
The same data as the structured content, as JSON text.

### Structured content
Every tool always returns MCP structured content matching its declared `outputSchema`. Times are ISO 8601 strings with the location's UTC offset (e.g. `2026-12-25T16:16:04-05:00`), or `null` when the time does not occur on that date (polar day or night).

## Input Parameters

All tools accept the following parameters:

- **location** (required): Display label for the place (e.g., "New York, NY"). It is not geocoded; the calculation uses latitude and longitude
- **latitude** (required): Latitude in decimal degrees (-90 to 90)
- **longitude** (required): Longitude in decimal degrees (-180 to 180)
- **time_zone** (required): IANA timezone identifier (e.g., "America/New_York")
- **date** (optional): Date in YYYY-MM-DD format (defaults to today in the location's time zone)
- **response_format** (optional): "markdown" or "json" (defaults to markdown)

For Shabbat times:
- **date** is any day of the week wanted: the tool returns the Shabbat starting on the Friday on or after it (or the current Shabbat if the date is a Saturday)
- **candle_lighting_offset** (optional): Minutes before Friday sunset (1-60, default 18)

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
- **python-dateutil**: Time zone resolution

## Common Location Examples

| Location | Latitude | Longitude | Timezone |
|----------|----------|-----------|----------|
| Jerusalem | 31.7683 | 35.2137 | Asia/Jerusalem |
| New York | 40.7128 | -74.0060 | America/New_York |
| Los Angeles | 34.0522 | -118.2437 | America/Los_Angeles |
| London | 51.5074 | -0.1278 | Europe/London |
| Paris | 48.8566 | 2.3522 | Europe/Paris |
| Sydney | -33.8688 | 151.2093 | Australia/Sydney |
| Toronto | 43.6532 | -79.3832 | America/Toronto |
| Miami | 25.7617 | -80.1918 | America/New_York |

## Troubleshooting

### Server not appearing in MCP client
1. Check that the path in your configuration is correct
2. Ensure Python and all dependencies are installed
3. Verify the configuration file syntax is valid JSON
4. Restart your MCP client after configuration changes

### Times showing as "N/A"
This occurs for locations near the poles where the sun doesn't rise or set on certain days. Markdown shows "N/A" and structured content returns `null` for those times.

### Timezone errors
Ensure you're using valid IANA timezone identifiers. You can find a list at: https://en.wikipedia.org/wiki/List_of_tz_database_time_zones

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
