"""The halachic opinions table (opinions.toml): load, validate, and compute times from it.

Each opinion is data, not code: a zman, a method (degrees, fixed minutes or proportional
minutes) and a value, plus who holds it and the source. The tools return every opinion for
the zman asked about, so adding or correcting one is an edit to opinions.toml.
"""

import datetime
import re
import tomllib
from dataclasses import dataclass
from pathlib import Path
from typing import Optional

from zmanim.zmanim_calendar import ZmanimCalendar

ZMANIM = ("alos", "tzeis", "bein_hashmashos_start")
METHODS = ("degrees", "minutes", "zmaniyos_minutes")
_ID = re.compile(r"^[a-z0-9_]+$")


@dataclass(frozen=True)
class Opinion:
    id: str
    zman: str
    method: str
    value: float
    attributed_to: str = ""
    citation: str = ""
    notes: str = ""
    ends_with: str = ""

    @property
    def rule(self) -> str:
        """The opinion's rule in words, e.g. 'sun 8.5° below the horizon'."""
        before_after = "before sunrise" if self.zman == "alos" else "after sunset"
        value = f"{self.value:g}"
        if self.method == "degrees":
            return f"sun {value}° below the horizon"
        if self.method == "minutes":
            return "at sunset" if self.value == 0 else f"{value} minutes {before_after}"
        return f"{value} proportional (zmaniyos) minutes {before_after}"

    @property
    def label(self) -> str:
        """How to show it to a user: the attribution if sourced, otherwise the rule alone."""
        return f"{self.attributed_to} ({self.rule})" if self.attributed_to else self.rule

    def time(self, cal: ZmanimCalendar) -> Optional[datetime.datetime]:
        opts = {
            "degrees": {"degrees": self.value},
            "minutes": {"offset": self.value},
            "zmaniyos_minutes": {"zmanis_offset": self.value},
        }[self.method]
        if self.method == "minutes" and self.value == 0:
            return cal.sunset() if self.zman != "alos" else cal.sunrise()
        return cal.alos(opts) if self.zman == "alos" else cal.tzais(opts)


def load(path: Optional[Path] = None) -> dict[str, Opinion]:
    """Load and validate the table. Raises ValueError naming the bad entry."""
    path = path or Path(__file__).with_name("opinions.toml")
    raw = tomllib.loads(path.read_text(encoding="utf-8")).get("opinion", [])

    table: dict[str, Opinion] = {}
    for n, entry in enumerate(raw, 1):
        where = f"opinions.toml entry {n} ({entry.get('id', 'no id')})"
        unknown = set(entry) - set(Opinion.__dataclass_fields__)
        if unknown:
            raise ValueError(f"{where}: unknown field(s) {sorted(unknown)}")
        try:
            op = Opinion(**{**entry, "value": float(entry["value"])})
        except (KeyError, TypeError) as exc:
            raise ValueError(f"{where}: {exc}") from exc
        if not _ID.match(op.id):
            raise ValueError(f"{where}: id must be lowercase letters, digits and underscores")
        if op.id in table:
            raise ValueError(f"{where}: duplicate id")
        if op.zman not in ZMANIM:
            raise ValueError(f"{where}: zman must be one of {ZMANIM}")
        if op.method not in METHODS:
            raise ValueError(f"{where}: method must be one of {METHODS}")
        if op.value < 0 or (op.method == "degrees" and op.value > 25):
            raise ValueError(f"{where}: value out of range")
        if (op.zman == "bein_hashmashos_start") != bool(op.ends_with):
            raise ValueError(f"{where}: ends_with is required for bein_hashmashos_start and only there")
        table[op.id] = op

    for op in table.values():
        if op.ends_with and (op.ends_with not in table or table[op.ends_with].zman != "tzeis"):
            raise ValueError(f"opinions.toml {op.id}: ends_with must name a tzeis opinion")
    return table


OPINIONS = load()


def for_zman(zman: str) -> list[Opinion]:
    return [op for op in OPINIONS.values() if op.zman == zman]
