"""Extraordinary Digital Clock.

A desktop clock application built with Python and Tkinter. It goes well
beyond a basic ``datetime`` + ``Label`` tutorial project into a small
multi-feature desktop app with real UI/UX and software design decisions
behind it.

Features:

- Custom window chrome: borderless, draggable window with its own
  minimize and close controls instead of relying on the OS title bar.
- Time of day reactive background: the palette shifts between day and
  night tones depending on the current hour, recalculated every 30 seconds.
- Digital plus analog display: a live analog clock face drawn on a Canvas
  using trigonometry for the hour, minute, and second hands, alongside
  the standard digital readout and full date.
- World clock panel: six configurable timezones shown with real IANA
  zone names via ``zoneinfo``, updating live alongside the local clock.
  Half hour zones such as Kolkata work too, and daylight saving time
  is followed automatically.
- Theme switcher: three built-in themes swappable instantly via a click,
  no restart required.
- Stopwatch: start, stop, lap, and reset, with a scrolling lap history.
  Each lap shows its split time since the previous lap.
- Alarms: multiple labeled alarms with repeat days (daily, weekdays,
  weekends, or chosen days), edit, delete, and a five minute snooze.
  Alarms persist across restarts.
- Countdown timer: hours/minutes/seconds entry plus one-click presets,
  with a beep and popup at zero.
- Pomodoro mode: configurable focus, break, and long break lengths,
  a long break after every fourth focus session, and a persisted
  session history by day.
- Display options: 12 or 24 hour format, seconds on or off, and an
  always-on-top pin, all persisted.
- Persistent settings: theme, window position, active mode, alarms,
  world clock cities, display options, and Pomodoro state are saved
  to ``settings.json`` and restored on the next launch.

Only the Python standard library is used. World clock times use
``zoneinfo`` with IANA zone names, so each city follows its real local
time, including daylight saving time: Berlin and Dublin are no longer
off by an hour in summer. ``zoneinfo`` reads the system timezone
database; on platforms without one, such as Windows, install the
``tzdata`` package.

Run it with::

    python Digital_Clock.py

The pure helper functions at the top of this file (time formatting,
world clock zones, stopwatch formatting and lap splits, alarm parsing
and toggling, hand geometry, Pomodoro countdown and phases, and settings
load/save) are deliberately independent of Tkinter so they
can be unit tested without a display. See ``tests/test_clock.py``.
"""

import copy
import json
import math
import os
import re
import sys
import time
from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo

__version__ = "2.1.0"

try:
    import tkinter as tk
    from tkinter import messagebox
except ImportError:  # pragma: no cover - Tkinter missing on minimal installs
    tk = None
    messagebox = None

try:
    import winsound
except ImportError:  # winsound only exists on Windows
    winsound = None


# ---------------------------------------------------------------------------
# Configuration
# ---------------------------------------------------------------------------

#: City name to IANA timezone name. Using real zone names instead of
#: fixed UTC offsets means daylight saving time is handled correctly:
#: Berlin moves between UTC+01:00 and UTC+02:00 on its own, and Dublin
#: between UTC+00:00 and UTC+01:00. Edit these values to add a city.
WORLD_CLOCK_ZONES = {
    "Dhaka": "Asia/Dhaka",
    "Seoul": "Asia/Seoul",
    "Riyadh": "Asia/Riyadh",
    "Berlin": "Europe/Berlin",
    "Dublin": "Europe/Dublin",
    "Kolkata": "Asia/Kolkata",
}

#: Built-in themes. Each theme maps a role name to a hex colour.
THEMES = {
    "Cyberpunk": {
        "bg": "#0d0221",
        "bg_day": "#1b0a3d",
        "bg_night": "#0d0221",
        "fg": "#00f0ff",
        "accent": "#ff2a6d",
        "muted": "#8a7fb8",
        "button": "#2a1a4a",
        "button_fg": "#00f0ff",
    },
    "Minimal Light": {
        "bg": "#f5f5f0",
        "bg_day": "#ffffff",
        "bg_night": "#e8e8e2",
        "fg": "#1a1a1a",
        "accent": "#1d4ed8",
        "muted": "#565d68",
        "button": "#e5e7eb",
        "button_fg": "#1a1a1a",
    },
    "Old Money": {
        "bg": "#1c1a16",
        "bg_day": "#2a251c",
        "bg_night": "#1c1a16",
        "fg": "#d4af37",
        "accent": "#c9a44a",
        "muted": "#a89f8d",
        "button": "#3a3226",
        "button_fg": "#d4af37",
    },
}

THEME_ORDER = ["Cyberpunk", "Minimal Light", "Old Money"]

#: Hour at which day tones start, and hour at which night tones start.
DAY_START_HOUR = 6
NIGHT_START_HOUR = 18

#: Smallest window that shows every header control and tab content
#: without clipping. Older saved geometries below this are grown to
#: fit on load instead of reopening with controls off-window.
MIN_WINDOW_WIDTH = 540
MIN_WINDOW_HEIGHT = 740

DEFAULT_SETTINGS = {
    "theme": "Cyberpunk",
    "geometry": "560x760+100+100",
    "mode": "Clock",
    "alarms": [],
    "world_zones": dict(WORLD_CLOCK_ZONES),
    "hour_format": 24,
    "show_seconds": True,
    "always_on_top": False,
    "pomodoro": {"focus_minutes": 25, "break_minutes": 5,
                 "long_break_minutes": 15},
    "pomodoro_history": {},
}

SETTINGS_FILENAME = "settings.json"

#: A saved window geometry must look like ``WIDTHxHEIGHT+X+Y``. Anything
#: else is treated as corrupt and replaced with the default, instead of
#: crashing the app inside ``root.geometry()`` on the next launch.
GEOMETRY_PATTERN = re.compile(r"^\d+x\d+[+-]\d+[+-]\d+$")


def clamp_geometry(geometry):
    """Grow a saved geometry to the minimum window size, keeping place.

    Anything that is not a valid geometry string returns the default.
    Position signs are preserved, so a window anchored to the right
    or bottom edge stays anchored there.
    """
    if not isinstance(geometry, str):
        return DEFAULT_SETTINGS["geometry"]
    match = re.match(r"^(\d+)x(\d+)([+-]\d+[+-]\d+)$", geometry)
    if not match:
        return DEFAULT_SETTINGS["geometry"]
    width = max(int(match.group(1)), MIN_WINDOW_WIDTH)
    height = max(int(match.group(2)), MIN_WINDOW_HEIGHT)
    return "%dx%d%s" % (width, height, match.group(3))

def settings_path():
    """Return the path of the settings file, next to this script."""
    here = os.path.dirname(os.path.abspath(__file__))
    return os.path.join(here, SETTINGS_FILENAME)


# ---------------------------------------------------------------------------
# Pure helpers (no Tkinter, unit tested in tests/test_clock.py)
# ---------------------------------------------------------------------------

def format_time(moment, hour_format=24, show_seconds=True):
    """Format a datetime as a clock string.

    Default is 24 hour ``HH:MM:SS``. With ``hour_format=12`` the
    result looks like ``08:05:03 PM``, and ``show_seconds=False``
    drops the seconds in either format.
    """
    if hour_format == 12:
        pattern = "%I:%M:%S %p" if show_seconds else "%I:%M %p"
    else:
        pattern = "%H:%M:%S" if show_seconds else "%H:%M"
    return moment.strftime(pattern)


def format_date(moment):
    """Format a datetime as a full date, for example ``Monday, 09 November 2026``."""
    return moment.strftime("%A, %d %B %Y")


def format_stopwatch(elapsed_seconds):
    """Format an elapsed time as ``MM:SS.cc`` or ``HH:MM:SS.cc``.

    ``cc`` is hundredths of a second. Hours are shown only once the
    elapsed time reaches one hour.
    """
    if elapsed_seconds < 0:
        raise ValueError("elapsed time cannot be negative")
    total_centiseconds = int(round(elapsed_seconds * 100))
    hours, remainder = divmod(total_centiseconds, 360000)
    minutes, remainder = divmod(remainder, 6000)
    seconds, centiseconds = divmod(remainder, 100)
    if hours:
        return "%02d:%02d:%02d.%02d" % (hours, minutes, seconds, centiseconds)
    return "%02d:%02d.%02d" % (minutes, seconds, centiseconds)


def format_countdown(remaining_seconds):
    """Format a countdown as ``MM:SS`` or ``HH:MM:SS`` once it reaches an hour.

    A negative value is clamped to zero: a countdown never shows a
    negative time.
    """
    if remaining_seconds < 0:
        remaining_seconds = 0
    total_seconds = int(remaining_seconds)
    hours, remainder = divmod(total_seconds, 3600)
    minutes, seconds = divmod(remainder, 60)
    if hours:
        return "%02d:%02d:%02d" % (hours, minutes, seconds)
    return "%02d:%02d" % (minutes, seconds)


#: Countdown timer presets, in seconds, offered as one-click buttons.
TIMER_PRESETS = {"1 min": 60, "5 min": 300, "10 min": 600,
                 "15 min": 900, "30 min": 1800, "1 hour": 3600}

#: Longest countdown the timer accepts: 24 hours.
TIMER_MAX_SECONDS = 24 * 3600


def parse_timer_input(hours_text, minutes_text, seconds_text):
    """Parse timer entry fields into a total number of seconds.

    Empty fields count as zero. Raises ``ValueError`` with a plain
    message for non-numeric input, negative values, a zero total, or
    a total over 24 hours.
    """
    values = []
    for text, name in ((hours_text, "hours"), (minutes_text, "minutes"),
                       (seconds_text, "seconds")):
        text = (text or "").strip()
        if not text:
            values.append(0)
            continue
        try:
            value = int(text)
        except ValueError:
            raise ValueError("%s must be a whole number" % name) from None
        if value < 0:
            raise ValueError("%s cannot be negative" % name)
        values.append(value)
    total = values[0] * 3600 + values[1] * 60 + values[2]
    if total <= 0:
        raise ValueError("set a time longer than zero")
    if total > TIMER_MAX_SECONDS:
        raise ValueError("timer is limited to 24 hours")
    return total


def countdown_remaining(end_monotonic, now_monotonic):
    """Seconds left until ``end_monotonic``, clamped at zero."""
    return max(0.0, end_monotonic - now_monotonic)


def countdown_finished(end_monotonic, now_monotonic):
    """True once a countdown end time has been reached."""
    return now_monotonic >= end_monotonic


#: Pomodoro phase lengths, in seconds: 25 minutes of focus, 5 of break.
POMODORO_FOCUS_SECONDS = 25 * 60
POMODORO_BREAK_SECONDS = 5 * 60


#: Default Pomodoro lengths in minutes, and the long break rule:
#: after every fourth completed focus session the break is long.
POMODORO_DEFAULTS = {"focus_minutes": 25, "break_minutes": 5,
                     "long_break_minutes": 15}
POMODORO_LONG_BREAK_EVERY = 4


def sanitize_pomodoro_config(stored):
    """Clean a stored Pomodoro config, falling back per key.

    Each length must be a whole number of minutes from 1 to 180.
    Never raises.
    """
    config = dict(POMODORO_DEFAULTS)
    if isinstance(stored, dict):
        for key in config:
            value = stored.get(key)
            if isinstance(value, int) and 1 <= value <= 180:
                config[key] = value
    return config


def pomodoro_next_phase(phase, completed_focus=0):
    """Return the phase that follows ``phase``.

    Focus is followed by a Break, or a Long Break after every fourth
    completed focus session. ``completed_focus`` counts the session
    that just finished. Any break is followed by Focus.
    """
    if phase == "Focus":
        if (completed_focus > 0
                and completed_focus % POMODORO_LONG_BREAK_EVERY == 0):
            return "Long Break"
        return "Break"
    return "Focus"


def pomodoro_phase_seconds(phase, config=None):
    """Return the length of a Pomodoro ``phase`` in seconds."""
    config = sanitize_pomodoro_config(config)
    if phase == "Long Break":
        return config["long_break_minutes"] * 60
    if phase == "Break":
        return config["break_minutes"] * 60
    return config["focus_minutes"] * 60


def record_pomodoro_session(history, date_iso):
    """Return history with one more completed session on ``date_iso``.

    History maps an ISO date to a completed focus count. Malformed
    stored values count as zero. The input is not mutated.
    """
    updated = {}
    if isinstance(history, dict):
        for key, value in history.items():
            if isinstance(value, int) and value > 0:
                updated[str(key)] = value
    updated[date_iso] = updated.get(date_iso, 0) + 1
    return updated


def pomodoro_history_total(history):
    """Total completed focus sessions across a stored history."""
    if not isinstance(history, dict):
        return 0
    return sum(value for value in history.values()
               if isinstance(value, int) and not isinstance(value, bool)
               and value > 0)


def pomodoro_recent_total(history, today, days=7):
    """Completed focus sessions in the last ``days`` days, today included.

    ``today`` is a ``datetime.date``. Stored keys that are not ISO
    dates, counts that are not positive whole numbers, and future
    dates are ignored, so a hand edited history cannot inflate the
    weekly number the tab shows.
    """
    if not isinstance(history, dict) or days < 1:
        return 0
    earliest = today - timedelta(days=days - 1)
    total = 0
    for key, value in history.items():
        if (not isinstance(value, int) or isinstance(value, bool)
                or value <= 0):
            continue
        try:
            day = datetime.strptime(str(key), "%Y-%m-%d").date()
        except ValueError:
            continue
        if earliest <= day <= today:
            total += value
    return total


def lap_split_seconds(lap_times, index):
    """Return the split for lap ``index``: the time since the previous lap.

    The first lap has no previous lap, so its split is the lap time itself.
    Raises ``IndexError`` for an index outside the list.
    """
    if index < 0 or index >= len(lap_times):
        raise IndexError("lap index out of range")
    if index == 0:
        return lap_times[0]
    return lap_times[index] - lap_times[index - 1]


def lap_summary(lap_times):
    """Fastest and slowest lap splits as ``(fastest, slowest)`` indexes.

    Indexes are zero based into ``lap_times`` and compare split
    times, not cumulative times. Returns None until at least two
    laps exist, since one lap is neither fastest nor slowest. Ties
    keep the earlier lap.
    """
    if not lap_times or len(lap_times) < 2:
        return None
    splits = [lap_split_seconds(lap_times, index)
              for index in range(len(lap_times))]
    fastest = min(range(len(splits)), key=lambda index: splits[index])
    slowest = max(range(len(splits)), key=lambda index: splits[index])
    return fastest, slowest


def world_clock_time(now, zone_name):
    """Return the moment ``now`` expressed in the IANA zone ``zone_name``.

    A naive ``now`` is read as UTC. The result is timezone aware, and
    its UTC offset follows the zone's real rules, including daylight
    saving time, so Berlin is UTC+02:00 in summer and UTC+01:00 in
    winter rather than one fixed offset all year.
    """
    if now.tzinfo is None:
        now = now.replace(tzinfo=timezone.utc)
    return now.astimezone(ZoneInfo(zone_name))


def world_day_offset(local_now, city_time):
    """Whole days ``city_time`` is ahead of the local date, or behind.

    Returns 0 on the same calendar day, 1 when the city is already
    into tomorrow, and -1 when it is still on yesterday, so the
    panel can mark times that are not today instead of leaving the
    reader to guess which day a far away time belongs to.
    """
    return (city_time.date() - local_now.date()).days


def format_day_offset(offset):
    """Short suffix for a day offset: ``""``, ``" (+1d)"``, ``" (-1d)"``."""
    if offset == 0:
        return ""
    return " (%+dd)" % offset


def validate_zone_name(zone_name):
    """Return the cleaned IANA zone name, or raise ``ValueError``."""
    cleaned = (zone_name or "").strip()
    if not cleaned:
        raise ValueError("enter an IANA zone name, like Europe/Paris")
    try:
        ZoneInfo(cleaned)
    except Exception:
        raise ValueError("unknown timezone: %s" % cleaned) from None
    return cleaned


def add_world_zone(zones, city, zone_name):
    """Return a new zones dict with ``city`` added.

    Raises ``ValueError`` for a blank or duplicate city, an unknown
    zone, or a panel that already holds twelve cities.
    """
    city = (city or "").strip()
    if not city:
        raise ValueError("enter a city name")
    if city in zones:
        raise ValueError("%s is already on the panel" % city)
    if len(zones) >= 12:
        raise ValueError("the panel holds at most twelve cities")
    updated = dict(zones)
    updated[city] = validate_zone_name(zone_name)
    return updated


def remove_world_zone(zones, city):
    """Return a new zones dict without ``city``.

    Raises ``ValueError`` when the city is not on the panel or it is
    the last one left.
    """
    if city not in zones:
        raise ValueError("%s is not on the panel" % city)
    if len(zones) <= 1:
        raise ValueError("keep at least one city on the panel")
    updated = dict(zones)
    del updated[city]
    return updated


def sanitize_world_zones(stored):
    """Clean a stored zones dict, falling back to the defaults.

    Entries with blank cities or unknown zones are dropped. When
    nothing valid remains, the built-in panel is used. Never raises.
    """
    if not isinstance(stored, dict):
        return dict(WORLD_CLOCK_ZONES)
    zones = {}
    for city, zone_name in stored.items():
        city = str(city).strip()
        if not city or city in zones or len(zones) >= 12:
            continue
        try:
            zones[city] = validate_zone_name(str(zone_name))
        except ValueError:
            continue
    return zones or dict(WORLD_CLOCK_ZONES)


def parse_alarm_time(text):
    """Parse and normalise an alarm time to 24 hour ``HH:MM``.

    Accepts 24 hour input like ``19:30`` and 12 hour input with a
    suffix like ``7:30 pm`` or ``12:05 AM``, since the display can
    itself be switched to 12 hour format. Raises ``ValueError`` with
    a plain message for anything else.
    """
    cleaned = (text or "").strip().lower()
    suffix = None
    for marker in ("am", "pm"):
        if cleaned.endswith(marker):
            suffix = marker
            cleaned = cleaned[:-2].strip()
            break
    parts = cleaned.split(":")
    if len(parts) != 2:
        raise ValueError("use HH:MM, or H:MM am/pm")
    try:
        hour = int(parts[0])
        minute = int(parts[1])
    except ValueError:
        raise ValueError("use HH:MM, or H:MM am/pm") from None
    if suffix is not None:
        if not 1 <= hour <= 12:
            raise ValueError("hour must be 1 to 12 with am/pm")
        if suffix == "am":
            hour = 0 if hour == 12 else hour
        else:
            hour = 12 if hour == 12 else hour + 12
    elif not 0 <= hour <= 23:
        raise ValueError("hour must be 00 to 23")
    if not 0 <= minute <= 59:
        raise ValueError("minute must be 00 to 59")
    return "%02d:%02d" % (hour, minute)


#: Weekday names in ``datetime.weekday()`` order, Monday first.
WEEKDAY_NAMES = ("Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun")


def parse_alarm_days(text):
    """Parse repeat days into a sorted list of weekday numbers.

    Accepts ``daily``, ``weekdays``, ``weekends``, an empty string
    (one-off alarm), or comma separated names like ``Mon, Wed, Fri``.
    Raises ``ValueError`` for anything else.
    """
    cleaned = (text or "").strip().lower()
    if cleaned in ("", "once", "one-off", "one off"):
        return []
    if cleaned in ("daily", "every day", "all"):
        return list(range(7))
    if cleaned == "weekdays":
        return list(range(5))
    if cleaned == "weekends":
        return [5, 6]
    days = []
    for part in cleaned.split(","):
        word = part.strip()
        name = word[:3].title()
        full_names = ("monday", "tuesday", "wednesday", "thursday",
                      "friday", "saturday", "sunday")
        if name not in WEEKDAY_NAMES or word not in (
                name.lower(), full_names[WEEKDAY_NAMES.index(name)]):
            raise ValueError(
                "days must be daily, weekdays, weekends, or Mon, Tue, ...")
        days.append(WEEKDAY_NAMES.index(name))
    return sorted(set(days))


def normalize_alarm_days(days):
    """Return repeat days as sorted weekday numbers, dropping junk.

    Accepts weekday numbers (the stored format), day names like
    ``"Mon"`` or ``"monday"`` (hand-edited or older settings), a
    comma separated string, or keywords like ``"weekdays"``.
    Anything unrecognised is dropped, never raised on.
    """
    if isinstance(days, str):
        try:
            return parse_alarm_days(days)
        except ValueError:
            return []
    if isinstance(days, dict):
        return []
    try:
        days = list(days)
    except TypeError:
        return []
    full_names = ("monday", "tuesday", "wednesday", "thursday",
                  "friday", "saturday", "sunday")
    numbers = set()
    for day in days:
        if isinstance(day, bool):
            continue
        if isinstance(day, int) and 0 <= day <= 6:
            numbers.add(day)
        elif isinstance(day, str):
            word = day.strip().lower()
            if word in full_names:
                numbers.add(full_names.index(word))
            elif word[:3].title() in WEEKDAY_NAMES and len(word) == 3:
                numbers.add(WEEKDAY_NAMES.index(word[:3].title()))
    return sorted(numbers)


def format_alarm_days(days):
    """Short label for repeat days: ``Once``, ``Daily``, ``Weekdays``..."""
    days = normalize_alarm_days(days)
    if not days:
        return "Once"
    if days == list(range(7)):
        return "Daily"
    if days == list(range(5)):
        return "Weekdays"
    if days == [5, 6]:
        return "Weekends"
    return ", ".join(WEEKDAY_NAMES[day] for day in days)


def alarm_due(alarm, now):
    """Return True when an enabled alarm should fire at ``now``.

    ``alarm`` is a dict with ``time`` (``HH:MM``), ``label``, and
    ``enabled`` keys. An alarm fires during the whole minute it names;
    the app records which minute it already fired in so it rings once.
    """
    if not alarm.get("enabled", True):
        return False
    snooze_until = alarm.get("snooze_until")
    if snooze_until:
        try:
            target = datetime.fromisoformat(snooze_until)
        except ValueError:
            return False
        return target <= now < target + timedelta(seconds=60)
    days = normalize_alarm_days(alarm.get("days"))
    if days and now.weekday() not in days:
        return False
    return now.strftime("%H:%M") == alarm.get("time")


def update_alarm(alarms, index, alarm_time, label, days):
    """Replace alarm ``index`` fields in place, keeping its on/off state.

    ``alarm_time`` and ``days`` must already be parsed. Raises
    ``IndexError`` for an index outside the list. Editing clears any
    pending snooze, since the new time is the one that matters.
    """
    if index < 0 or index >= len(alarms):
        raise IndexError("alarm index out of range")
    alarm = alarms[index]
    alarm["time"] = alarm_time
    alarm["label"] = label.strip() or "Alarm"
    alarm["days"] = normalize_alarm_days(days)
    alarm.pop("snooze_until", None)
    return alarm


def snooze_alarm(alarm, now, minutes=5):
    """Return a snoozed copy of ``alarm`` firing ``minutes`` after ``now``.

    The copy keeps the label, is enabled, and carries an exact
    ``snooze_until`` moment, so snoozing past midnight still fires on
    the right day. The original alarm is left unchanged.
    """
    if minutes <= 0:
        raise ValueError("snooze minutes must be positive")
    snoozed = dict(alarm)
    target = now + timedelta(minutes=minutes)
    snoozed["time"] = target.strftime("%H:%M")
    snoozed["days"] = []
    snoozed["enabled"] = True
    snoozed["snooze_until"] = target.replace(second=0, microsecond=0).isoformat()
    if not snoozed.get("label", "").endswith("(snooze)"):
        snoozed["label"] = (snoozed.get("label") or "Alarm") + " (snooze)"
    return snoozed


def toggle_alarm_enabled(alarms, index):
    """Flip the ``enabled`` flag of alarm ``index`` and return its new value.

    An alarm without an ``enabled`` key counts as enabled, so toggling it
    disables it. Raises ``IndexError`` for an index outside the list.
    """
    if index < 0 or index >= len(alarms):
        raise IndexError("alarm index out of range")
    alarm = alarms[index]
    alarm["enabled"] = not alarm.get("enabled", True)
    return alarm["enabled"]


def next_alarm(alarms, now):
    """Return ``(alarm, moment)`` for the next enabled alarm, or None.

    Repeat days, one-off alarms, and pending snoozes are all honoured
    the same way :func:`alarm_due` honours them. An alarm whose
    minute is already under way counts as due now, not tomorrow.
    The search covers eight days, so a weekly alarm always resolves.
    """
    best = None
    for alarm in alarms or []:
        if not isinstance(alarm, dict) or not alarm.get("enabled", True):
            continue
        snooze_until = alarm.get("snooze_until")
        if snooze_until:
            try:
                moment = datetime.fromisoformat(snooze_until)
            except ValueError:
                continue
            if moment + timedelta(seconds=60) <= now:
                continue
            moment = max(moment, now.replace(second=0, microsecond=0))
        else:
            try:
                alarm_time = parse_alarm_time(str(alarm.get("time", "")))
            except ValueError:
                continue
            hour, minute = (int(part) for part in alarm_time.split(":"))
            days = normalize_alarm_days(alarm.get("days"))
            moment = None
            for ahead in range(8):
                day = now.date() + timedelta(days=ahead)
                if days and day.weekday() not in days:
                    continue
                candidate = datetime(day.year, day.month, day.day,
                                     hour, minute)
                if candidate + timedelta(seconds=60) > now:
                    moment = candidate
                    break
            if moment is None:
                continue
        if best is None or moment < best[1]:
            best = (alarm, moment)
    return best


def format_time_until(moment, now):
    """Plain words for the wait until ``moment``: ``in 2h 15m``.

    Under a minute reads ``now``, under an hour ``in 12m``, and a
    wait past a day includes the days, for example ``in 2d 3h``.
    """
    seconds = int((moment - now).total_seconds())
    if seconds < 60:
        return "now"
    minutes = seconds // 60
    if minutes < 60:
        return "in %dm" % minutes
    hours, minutes = divmod(minutes, 60)
    if hours < 24:
        return "in %dh %02dm" % (hours, minutes)
    days, hours = divmod(hours, 24)
    return "in %dd %dh" % (days, hours)


def hand_angles(moment):
    """Return the (hour, minute, second) hand angles in degrees.

    Angles are measured clockwise from 12 o'clock, so 3 o'clock is
    90 degrees and 6 o'clock is 180 degrees.
    """
    second = (moment.second + moment.microsecond / 1000000.0) * 6
    minute = (moment.minute + moment.second / 60.0) * 6
    hour = ((moment.hour % 12) + moment.minute / 60.0) * 30
    return hour, minute, second


def hand_endpoint(center_x, center_y, length, angle_degrees):
    """Return the (x, y) endpoint of a clock hand at a given angle.

    The angle is measured clockwise from 12 o'clock, matching
    :func:`hand_angles`. Canvas y grows downwards, hence the minus sign.
    """
    radians = math.radians(angle_degrees)
    x = center_x + length * math.sin(radians)
    y = center_y - length * math.cos(radians)
    return x, y


def palette_for_hour(hour):
    """Return ``"day"`` for daytime hours and ``"night"`` otherwise.

    Day runs from 06:00 up to, but not including, 18:00.
    """
    if DAY_START_HOUR <= hour < NIGHT_START_HOUR:
        return "day"
    return "night"


def _relative_luminance(hex_colour):
    channels = [int(hex_colour[index:index + 2], 16) / 255.0
                for index in (1, 3, 5)]
    linear = [channel / 12.92 if channel <= 0.03928
              else ((channel + 0.055) / 1.055) ** 2.4
              for channel in channels]
    return 0.2126 * linear[0] + 0.7152 * linear[1] + 0.0722 * linear[2]


def contrast_ratio(first, second):
    """WCAG contrast ratio between two ``#rrggbb`` colours, 1.0 to 21.0."""
    first_lum = _relative_luminance(first)
    second_lum = _relative_luminance(second)
    lighter = max(first_lum, second_lum)
    darker = min(first_lum, second_lum)
    return (lighter + 0.05) / (darker + 0.05)


def next_theme(current):
    """Return the next theme name after ``current``, cycling the list."""
    if current not in THEME_ORDER:
        return THEME_ORDER[0]
    index = THEME_ORDER.index(current)
    return THEME_ORDER[(index + 1) % len(THEME_ORDER)]


def sanitize_alarms(stored):
    """Clean a stored alarm list, dropping anything malformed.

    Each kept alarm has a valid ``HH:MM`` time, a label, an enabled
    flag, and repeat days. A pending snooze moment is kept only when
    it still parses. Never raises.
    """
    if not isinstance(stored, list):
        return []
    alarms = []
    for entry in stored:
        if not isinstance(entry, dict):
            continue
        try:
            alarm_time = parse_alarm_time(str(entry.get("time", "")))
        except ValueError:
            continue
        days = normalize_alarm_days(entry.get("days"))
        alarm = {"time": alarm_time,
                 "label": str(entry.get("label") or "Alarm"),
                 "enabled": bool(entry.get("enabled", True)),
                 "days": days}
        snooze_until = entry.get("snooze_until")
        if isinstance(snooze_until, str):
            try:
                datetime.fromisoformat(snooze_until)
            except ValueError:
                pass
            else:
                alarm["snooze_until"] = snooze_until
        alarms.append(alarm)
    return alarms


#: Number keys switch tabs, in tab bar order.
MODE_SHORTCUTS = {"1": "Clock", "2": "Stopwatch", "3": "Alarms",
                  "4": "Timer", "5": "Pomodoro"}


def mode_for_shortcut(key):
    """Mode for a number key press, or None for any other key."""
    return MODE_SHORTCUTS.get(key)


def load_settings(path):
    """Load settings from ``path``, falling back to defaults.

    A missing file, a corrupt file, or unknown keys all fall back to
    :data:`DEFAULT_SETTINGS` for the affected values, never raising.
    """
    settings = copy.deepcopy(DEFAULT_SETTINGS)
    try:
        with open(path, "r", encoding="utf-8") as handle:
            stored = json.load(handle)
    except (OSError, ValueError):
        return settings
    if not isinstance(stored, dict):
        return settings
    for key in DEFAULT_SETTINGS:
        if key in stored:
            settings[key] = stored[key]
    if (not isinstance(settings["theme"], str)
            or settings["theme"] not in THEMES):
        settings["theme"] = DEFAULT_SETTINGS["theme"]
    if settings["mode"] not in ("Clock", "Stopwatch", "Alarms", "Timer", "Pomodoro"):
        settings["mode"] = DEFAULT_SETTINGS["mode"]
    settings["geometry"] = clamp_geometry(settings["geometry"])
    settings["alarms"] = sanitize_alarms(settings["alarms"])
    settings["world_zones"] = sanitize_world_zones(settings["world_zones"])
    settings["pomodoro"] = sanitize_pomodoro_config(settings["pomodoro"])
    if not isinstance(settings["pomodoro_history"], dict):
        settings["pomodoro_history"] = {}
    if settings["hour_format"] not in (12, 24):
        settings["hour_format"] = DEFAULT_SETTINGS["hour_format"]
    for key in ("show_seconds", "always_on_top"):
        if not isinstance(settings[key], bool):
            settings[key] = DEFAULT_SETTINGS[key]
    return settings


def save_settings(path, settings):
    """Save ``settings`` as JSON to ``path``. Returns True on success.

    The write goes to a temporary file in the same directory and is
    then moved over ``path`` with ``os.replace``, so a crash or a
    full disk mid-write cannot leave a half written settings file
    behind: the previous settings stay intact until the new ones
    are complete.
    """
    directory = os.path.dirname(os.path.abspath(path))
    temporary = os.path.join(directory, ".settings-%d.tmp" % os.getpid())
    try:
        with open(temporary, "w", encoding="utf-8") as handle:
            json.dump(settings, handle, indent=2, sort_keys=True)
            handle.write("\n")
        os.replace(temporary, path)
    except (OSError, TypeError, ValueError):
        try:
            os.unlink(temporary)
        except OSError:
            pass
        return False
    return True


def beep():
    """Sound the alarm beep: ``winsound`` on Windows, terminal bell elsewhere."""
    if winsound is not None:
        try:
            winsound.Beep(880, 500)
        except RuntimeError:
            print("\a", end="", flush=True)
    else:
        print("\a", end="", flush=True)


# ---------------------------------------------------------------------------
# Application
# ---------------------------------------------------------------------------

if tk is not None:

    class DigitalClockApp:
        """The Tkinter application: window chrome, clock, themes."""

        def __init__(self, root, settings):
            self.root = root
            self.settings = settings
            self.theme_name = settings["theme"]
            self.mode = settings["mode"]
            self.alarms = sanitize_alarms(settings.get("alarms"))
            self._fired_alarms = set()
            self._sw_running = False
            self._sw_start = 0.0
            self._sw_elapsed = 0.0
            self._sw_lap_times = []
            self._pomo_phase = "Focus"
            self._pomo_remaining = float(pomodoro_phase_seconds(
                "Focus", settings["pomodoro"]))
            self._pomo_running = False
            self._pomo_end = 0.0
            self._pomo_completed = 0
            self._timer_total = 300.0
            self._timer_remaining = 300.0
            self._timer_running = False
            self._timer_end = 0.0
            self._drag_offset = (0, 0)
            self._palette = palette_for_hour(datetime.now().hour)

            self.root.overrideredirect(True)
            self.root.attributes("-topmost", settings["always_on_top"])
            self.root.minsize(MIN_WINDOW_WIDTH, MIN_WINDOW_HEIGHT)
            self.root.geometry(clamp_geometry(settings["geometry"]))
            self.root.protocol("WM_DELETE_WINDOW", self.close)
            self.root.bind("<Escape>", lambda event: self.close())
            for key in MODE_SHORTCUTS:
                self.root.bind(key, self._shortcut_mode)
            self.root.bind("<Control-t>", lambda event: self.cycle_theme())

            self._build_title_bar()
            self._build_tab_bar()
            self._build_clock_tab()
            self._build_stopwatch_tab()
            self._build_alarms_tab()
            self._build_timer_tab()
            self._build_pomodoro_tab()
            self._polish_controls(self.root)
            self.show_mode(self.mode)

            self.apply_theme()
            self._tick()

        # -- window chrome -------------------------------------------------

        def _build_title_bar(self):
            self.title_bar = tk.Frame(self.root, height=36)
            self.title_bar.pack(fill="x")
            self.title_bar.pack_propagate(False)
            self.title_label = tk.Label(
                self.title_bar, text="Extraordinary Digital Clock",
                font=("Segoe UI", 11, "bold"))
            self.title_label.pack(side="left", padx=10)
            self.min_button = tk.Button(
                self.title_bar, text="\u2013", font=("Segoe UI", 12),
                bd=0, command=self.root.iconify)
            self.min_button.pack(side="right", padx=2)
            self.close_button = tk.Button(
                self.title_bar, text="\u2715", font=("Segoe UI", 11),
                bd=0, command=self.close)
            self.close_button.pack(side="right", padx=2)
            for widget in (self.title_bar, self.title_label):
                widget.bind("<Button-1>", self._drag_start)
                widget.bind("<B1-Motion>", self._drag_move)

        def _drag_start(self, event):
            self._drag_offset = (event.x_root, event.y_root)

        def _drag_move(self, event):
            dx = event.x_root - self._drag_offset[0]
            dy = event.y_root - self._drag_offset[1]
            x = self.root.winfo_x() + dx
            y = self.root.winfo_y() + dy
            self.root.geometry("+%d+%d" % (x, y))
            self._drag_offset = (event.x_root, event.y_root)

        # -- tabs ----------------------------------------------------------

        def _build_tab_bar(self):
            # Two rows: tabs on the first, display controls on the
            # second. One row cannot hold five tabs plus the theme,
            # hour, seconds, and pin buttons at the minimum width,
            # and the overflow used to clip controls off-window.
            self.tab_bar = tk.Frame(self.root)
            self.tab_bar.pack(fill="x")
            tabs_row = tk.Frame(self.tab_bar)
            tabs_row.pack(fill="x")
            controls_row = tk.Frame(self.tab_bar)
            controls_row.pack(fill="x")
            self.tab_rows = (tabs_row, controls_row)
            self.tab_buttons = {}
            for mode in ("Clock", "Stopwatch", "Alarms", "Timer", "Pomodoro"):
                button = tk.Button(
                    tabs_row, text=mode, font=("Segoe UI", 11),
                    bd=0, command=lambda m=mode: self.show_mode(m))
                button.pack(side="left", padx=2, pady=4)
                self.tab_buttons[mode] = button
            self.theme_button = tk.Button(
                controls_row, text="", font=("Segoe UI", 11),
                bd=0, command=self.cycle_theme)
            self.theme_button.pack(side="left", padx=8, pady=4)
            self.pin_button = tk.Button(
                controls_row, text="", font=("Segoe UI", 11),
                bd=0, command=self._toggle_always_on_top)
            self.pin_button.pack(side="right", padx=8, pady=4)
            self.seconds_button = tk.Button(
                controls_row, text="", font=("Segoe UI", 11),
                bd=0, command=self._toggle_seconds)
            self.seconds_button.pack(side="right", padx=2, pady=4)
            self.hour_button = tk.Button(
                controls_row, text="", font=("Segoe UI", 11),
                bd=0, command=self._toggle_hour_format)
            self.hour_button.pack(side="right", padx=2, pady=4)
            self._refresh_display_buttons()

        def _shortcut_mode(self, event):
            # Typing 1 to 5 inside an entry must not switch tabs.
            if isinstance(event.widget, tk.Entry):
                return
            mode = mode_for_shortcut(event.keysym)
            if mode:
                self.show_mode(mode)

        def _polish_controls(self, widget):
            """Give every button a pointer cursor, hover, and focus ring."""
            for child in widget.winfo_children():
                if isinstance(child, tk.Button):
                    child.configure(cursor="hand2", highlightthickness=1,
                                    padx=10, pady=4)
                    child.bind("<Enter>", self._button_hover)
                    child.bind("<Leave>", lambda event: self.apply_theme())
                elif isinstance(child, tk.Entry):
                    child.configure(highlightthickness=1, relief="flat")
                elif isinstance(child, tk.Listbox):
                    child.configure(activestyle="none",
                                    highlightthickness=1)
                self._polish_controls(child)

        def _button_hover(self, event):
            theme = THEMES[self.theme_name]
            event.widget.configure(bg=theme["accent"],
                                   fg=theme["bg_night"]
                                   if self._palette == "night"
                                   else theme["bg_day"])

        def show_mode(self, mode):
            """Switch the visible tab and remember it in settings."""
            self.mode = mode
            self.settings["mode"] = mode
            for name, frame in (("Clock", self.clock_frame),
                                ("Stopwatch", self.stopwatch_frame),
                                ("Alarms", self.alarms_frame),
                                ("Timer", self.timer_frame),
                                ("Pomodoro", self.pomodoro_frame)):
                if name == mode:
                    frame.pack(fill="both", expand=True)
                else:
                    frame.pack_forget()
            self.apply_theme()
            self._save_settings()

        def _refresh_display_buttons(self):
            self.hour_button.configure(
                text="%dh" % self.settings["hour_format"])
            self.seconds_button.configure(
                text="Sec on" if self.settings["show_seconds"] else "Sec off")
            self.pin_button.configure(
                text="Pinned" if self.settings["always_on_top"] else "Pin")

        def _toggle_hour_format(self):
            self.settings["hour_format"] = (
                12 if self.settings["hour_format"] == 24 else 24)
            self._refresh_display_buttons()
            self._save_settings()

        def _toggle_seconds(self):
            self.settings["show_seconds"] = not self.settings["show_seconds"]
            self._refresh_display_buttons()
            self._save_settings()

        def _toggle_always_on_top(self):
            self.settings["always_on_top"] = (
                not self.settings["always_on_top"])
            self.root.attributes(
                "-topmost", self.settings["always_on_top"])
            self._refresh_display_buttons()
            self._save_settings()

        def cycle_theme(self):
            self.theme_name = next_theme(self.theme_name)
            self.settings["theme"] = self.theme_name
            self.apply_theme()
            self._save_settings()

        def _save_settings(self):
            """Write the current theme, geometry, and mode to disk."""
            self.settings["geometry"] = self.root.geometry()
            self.settings["theme"] = self.theme_name
            self.settings["mode"] = self.mode
            self.settings["alarms"] = self.alarms
            save_settings(settings_path(), self.settings)

        # -- clock tab -----------------------------------------------------

        def _build_clock_tab(self):
            self.clock_frame = tk.Frame(self.root)
            self.time_label = tk.Label(
                self.clock_frame, font=("Segoe UI", 44, "bold"))
            self.time_label.pack(pady=(24, 0))
            self.date_label = tk.Label(
                self.clock_frame, font=("Segoe UI", 14))
            self.date_label.pack(pady=(0, 12))
            self.analog_canvas = tk.Canvas(
                self.clock_frame, width=240, height=240,
                highlightthickness=0)
            self.analog_canvas.pack(pady=8)
            self.world_frame = tk.Frame(self.clock_frame)
            self.world_frame.pack(pady=(4, 4))
            self.world_labels = {}
            self._rebuild_world_rows()
            zone_form = tk.Frame(self.clock_frame)
            zone_form.pack(pady=(4, 12))
            self.zone_city_entry = tk.Entry(zone_form, font=("Segoe UI", 11),
                                            width=12)
            self.zone_city_entry.pack(side="left", padx=(0, 6))
            self.zone_city_entry.insert(0, "Paris")
            self.zone_name_entry = tk.Entry(zone_form, font=("Segoe UI", 11),
                                            width=18)
            self.zone_name_entry.pack(side="left", padx=(0, 6))
            self.zone_name_entry.insert(0, "Europe/Paris")
            self.zone_add_button = tk.Button(
                zone_form, text="Add city", font=("Segoe UI", 11), bd=0,
                command=self._add_zone)
            self.zone_add_button.pack(side="left", padx=(0, 6))
            self.zone_remove_button = tk.Button(
                zone_form, text="Remove city", font=("Segoe UI", 11), bd=0,
                command=self._remove_zone)
            self.zone_remove_button.pack(side="left")
            self.zone_form = zone_form

        def _rebuild_world_rows(self):
            for row in self.world_frame.winfo_children():
                row.destroy()
            self.world_labels = {}
            for city in self.settings["world_zones"]:
                row = tk.Frame(self.world_frame)
                row.pack(fill="x", padx=20)
                name_label = tk.Label(row, text=city,
                                      font=("Segoe UI", 11), width=14,
                                      anchor="w")
                name_label.pack(side="left")
                time_label = tk.Label(row, font=("Segoe UI", 11, "bold"),
                                      anchor="e")
                time_label.pack(side="right")
                self.world_labels[city] = (name_label, time_label)

        def _add_zone(self):
            try:
                self.settings["world_zones"] = add_world_zone(
                    self.settings["world_zones"],
                    self.zone_city_entry.get(), self.zone_name_entry.get())
            except ValueError as exc:
                if messagebox is not None:
                    messagebox.showerror("Invalid city", str(exc))
                return
            self._rebuild_world_rows()
            self.apply_theme()
            self._save_settings()

        def _remove_zone(self):
            try:
                self.settings["world_zones"] = remove_world_zone(
                    self.settings["world_zones"],
                    self.zone_city_entry.get().strip())
            except ValueError as exc:
                if messagebox is not None:
                    messagebox.showerror("Cannot remove", str(exc))
                return
            self._rebuild_world_rows()
            self.apply_theme()
            self._save_settings()

        # -- stopwatch tab -------------------------------------------------

        def _build_stopwatch_tab(self):
            self.stopwatch_frame = tk.Frame(self.root)
            self.sw_label = tk.Label(
                self.stopwatch_frame, font=("Segoe UI", 40, "bold"))
            self.sw_label.pack(pady=(32, 8))
            self.sw_button_row = tk.Frame(self.stopwatch_frame)
            self.sw_button_row.pack(pady=8)
            self.sw_start_button = tk.Button(
                self.sw_button_row, text="Start", font=("Segoe UI", 11),
                bd=0, command=self._sw_toggle, width=10)
            self.sw_start_button.pack(side="left", padx=4)
            self.sw_lap_button = tk.Button(
                self.sw_button_row, text="Lap", font=("Segoe UI", 11),
                bd=0, command=self._sw_lap, width=10)
            self.sw_lap_button.pack(side="left", padx=4)
            self.sw_reset_button = tk.Button(
                self.sw_button_row, text="Reset", font=("Segoe UI", 11),
                bd=0, command=self._sw_reset, width=10)
            self.sw_reset_button.pack(side="left", padx=4)
            self.sw_laps = tk.Listbox(
                self.stopwatch_frame, font=("Segoe UI", 11), height=8,
                bd=0, highlightthickness=0)
            self.sw_laps.pack(fill="both", expand=True, padx=20, pady=12)
            self.sw_summary_label = tk.Label(
                self.stopwatch_frame, font=("Segoe UI", 11))
            self.sw_summary_label.pack(pady=(0, 12))

        def _sw_current_elapsed(self):
            if self._sw_running:
                return self._sw_elapsed + (time.monotonic() - self._sw_start)
            return self._sw_elapsed

        def _sw_toggle(self):
            if self._sw_running:
                self._sw_elapsed = self._sw_current_elapsed()
                self._sw_running = False
                self.sw_start_button.configure(text="Start")
            else:
                self._sw_start = time.monotonic()
                self._sw_running = True
                self.sw_start_button.configure(text="Stop")

        def _sw_lap(self):
            if not self._sw_running:
                return
            lap_time = self._sw_current_elapsed()
            self._sw_lap_times.append(lap_time)
            split = lap_split_seconds(self._sw_lap_times,
                                      len(self._sw_lap_times) - 1)
            self.sw_laps.insert(
                "end", "Lap %d  %s  (+%s)" % (len(self._sw_lap_times),
                                              format_stopwatch(lap_time),
                                              format_stopwatch(split)))
            self.sw_laps.see("end")
            self._refresh_lap_summary()

        def _refresh_lap_summary(self):
            summary = lap_summary(self._sw_lap_times)
            if summary is None:
                self.sw_summary_label.configure(text="")
                return
            fastest, slowest = summary
            self.sw_summary_label.configure(
                text="Fastest lap %d (+%s)   Slowest lap %d (+%s)" % (
                    fastest + 1,
                    format_stopwatch(
                        lap_split_seconds(self._sw_lap_times, fastest)),
                    slowest + 1,
                    format_stopwatch(
                        lap_split_seconds(self._sw_lap_times, slowest))))

        def _sw_reset(self):
            self._sw_running = False
            self._sw_elapsed = 0.0
            self._sw_lap_times = []
            self.sw_start_button.configure(text="Start")
            self.sw_laps.delete(0, "end")
            self._refresh_lap_summary()

        # -- pomodoro tab ----------------------------------------------------

        def _build_pomodoro_tab(self):
            self.pomodoro_frame = tk.Frame(self.root)
            self.pomo_phase_label = tk.Label(
                self.pomodoro_frame, font=("Segoe UI", 14))
            self.pomo_phase_label.pack(pady=(32, 0))
            self.pomo_label = tk.Label(
                self.pomodoro_frame, font=("Segoe UI", 44, "bold"))
            self.pomo_label.pack(pady=(8, 8))
            self.pomo_button_row = tk.Frame(self.pomodoro_frame)
            self.pomo_button_row.pack(pady=8)
            self.pomo_start_button = tk.Button(
                self.pomo_button_row, text="Start", font=("Segoe UI", 11),
                bd=0, command=self._pomo_toggle, width=10)
            self.pomo_start_button.pack(side="left", padx=4)
            self.pomo_reset_button = tk.Button(
                self.pomo_button_row, text="Reset", font=("Segoe UI", 11),
                bd=0, command=self._pomo_reset, width=10)
            self.pomo_reset_button.pack(side="left", padx=4)
            self.pomo_done_label = tk.Label(
                self.pomodoro_frame, font=("Segoe UI", 11))
            self.pomo_done_label.pack(pady=8)
            config_row = tk.Frame(self.pomodoro_frame)
            config_row.pack(pady=8)
            self.pomo_entries = {}
            for key, label_text in (("focus_minutes", "Focus"),
                                    ("break_minutes", "Break"),
                                    ("long_break_minutes", "Long")):
                label = tk.Label(config_row, text=label_text,
                                 font=("Segoe UI", 11))
                label.pack(side="left", padx=(8, 2))
                entry = tk.Entry(config_row, font=("Segoe UI", 11), width=4,
                                 justify="center")
                entry.pack(side="left")
                entry.insert(0, str(self.settings["pomodoro"][key]))
                self.pomo_entries[key] = (entry, label)
            self.pomo_apply_button = tk.Button(
                config_row, text="Apply minutes", font=("Segoe UI", 11),
                bd=0, command=self._pomo_apply_config)
            self.pomo_apply_button.pack(side="left", padx=8)
            self.pomo_config_row = config_row
            self.pomo_history_label = tk.Label(
                self.pomodoro_frame, font=("Segoe UI", 11))
            self.pomo_history_label.pack(pady=4)
            self._refresh_pomodoro_labels()

        def _refresh_pomodoro_labels(self):
            self.pomo_phase_label.configure(text=self._pomo_phase)
            self.pomo_done_label.configure(
                text="Completed focus sessions: %d" % self._pomo_completed)
            today = datetime.now().date()
            history = self.settings["pomodoro_history"]
            self.pomo_history_label.configure(
                text="Today: %d   Last 7 days: %d   All time: %d" % (
                    history.get(today.isoformat(), 0),
                    pomodoro_recent_total(history, today),
                    pomodoro_history_total(history)))

        def _pomo_current_remaining(self):
            if self._pomo_running:
                remaining = self._pomo_end - time.monotonic()
                if remaining <= 0:
                    self._pomo_advance()
                    remaining = self._pomo_end - time.monotonic()
                return max(0.0, remaining)
            return self._pomo_remaining

        def _pomo_advance(self):
            if self._pomo_phase == "Focus":
                self._pomo_completed += 1
                today = datetime.now().date().isoformat()
                self.settings["pomodoro_history"] = record_pomodoro_session(
                    self.settings["pomodoro_history"], today)
                self._save_settings()
            self._pomo_phase = pomodoro_next_phase(
                self._pomo_phase, self._pomo_completed)
            self._pomo_remaining = float(pomodoro_phase_seconds(
                self._pomo_phase, self.settings["pomodoro"]))
            self._pomo_end = time.monotonic() + self._pomo_remaining
            self._refresh_pomodoro_labels()

        def _pomo_toggle(self):
            if self._pomo_running:
                self._pomo_remaining = self._pomo_current_remaining()
                self._pomo_running = False
                self.pomo_start_button.configure(text="Start")
            else:
                self._pomo_end = time.monotonic() + self._pomo_remaining
                self._pomo_running = True
                self.pomo_start_button.configure(text="Pause")

        def _pomo_apply_config(self):
            stored = {}
            for key, (entry, _label) in self.pomo_entries.items():
                try:
                    stored[key] = int(entry.get().strip())
                except ValueError:
                    stored[key] = None
            config = sanitize_pomodoro_config(stored)
            if config != stored:
                if messagebox is not None:
                    messagebox.showerror(
                        "Invalid minutes",
                        "Each length must be 1 to 180 whole minutes.")
                return
            self.settings["pomodoro"] = config
            if not self._pomo_running:
                self._pomo_remaining = float(pomodoro_phase_seconds(
                    self._pomo_phase, config))
            self._save_settings()

        def _pomo_reset(self):
            self._pomo_running = False
            self._pomo_phase = "Focus"
            self._pomo_remaining = float(pomodoro_phase_seconds(
                "Focus", self.settings["pomodoro"]))
            self._pomo_completed = 0
            self.pomo_start_button.configure(text="Start")
            self._refresh_pomodoro_labels()


        # -- timer tab -----------------------------------------------------

        def _build_timer_tab(self):
            self.timer_frame = tk.Frame(self.root)
            self.timer_label = tk.Label(
                self.timer_frame, font=("Segoe UI", 44, "bold"))
            self.timer_label.pack(pady=(32, 8))
            form = tk.Frame(self.timer_frame)
            form.pack(pady=8)
            self.timer_entries = []
            for label_text, default in (("h", "0"), ("m", "5"), ("s", "0")):
                entry = tk.Entry(form, font=("Segoe UI", 12), width=4,
                                 justify="center")
                entry.pack(side="left", padx=(8, 2))
                entry.insert(0, default)
                unit = tk.Label(form, text=label_text, font=("Segoe UI", 11))
                unit.pack(side="left")
                self.timer_entries.append((entry, unit))
            self.timer_set_button = tk.Button(
                form, text="Set", font=("Segoe UI", 11), bd=0,
                command=self._timer_set, width=8)
            self.timer_set_button.pack(side="left", padx=8)
            preset_row = tk.Frame(self.timer_frame)
            preset_row.pack(pady=8)
            self.timer_preset_buttons = []
            for name, seconds in TIMER_PRESETS.items():
                button = tk.Button(
                    preset_row, text=name, font=("Segoe UI", 10), bd=0,
                    command=lambda secs=seconds: self._timer_preset(secs))
                button.pack(side="left", padx=3)
                self.timer_preset_buttons.append(button)
            self.timer_button_row = tk.Frame(self.timer_frame)
            self.timer_button_row.pack(pady=8)
            self.timer_start_button = tk.Button(
                self.timer_button_row, text="Start", font=("Segoe UI", 11),
                bd=0, command=self._timer_toggle, width=10)
            self.timer_start_button.pack(side="left", padx=4)
            self.timer_reset_button = tk.Button(
                self.timer_button_row, text="Reset", font=("Segoe UI", 11),
                bd=0, command=self._timer_reset, width=10)
            self.timer_reset_button.pack(side="left", padx=4)
            self.timer_form = form
            self.timer_preset_row = preset_row
            self._refresh_timer_label()

        def _refresh_timer_label(self):
            self.timer_label.configure(
                text=format_countdown(self._timer_remaining))

        def _timer_set(self):
            try:
                total = parse_timer_input(
                    *[entry.get() for entry, _unit in self.timer_entries])
            except ValueError as exc:
                if messagebox is not None:
                    messagebox.showerror("Invalid timer", str(exc))
                return
            self._timer_total = float(total)
            self._timer_remaining = float(total)
            self._timer_running = False
            self.timer_start_button.configure(text="Start")
            self._refresh_timer_label()

        def _timer_preset(self, seconds):
            self._timer_total = float(seconds)
            self._timer_remaining = float(seconds)
            self._timer_running = False
            self.timer_start_button.configure(text="Start")
            self._refresh_timer_label()

        def _timer_toggle(self):
            if self._timer_running:
                self._timer_remaining = countdown_remaining(
                    self._timer_end, time.monotonic())
                self._timer_running = False
                self.timer_start_button.configure(text="Start")
            elif self._timer_remaining > 0:
                self._timer_end = time.monotonic() + self._timer_remaining
                self._timer_running = True
                self.timer_start_button.configure(text="Pause")

        def _timer_reset(self):
            self._timer_running = False
            self._timer_remaining = self._timer_total
            self.timer_start_button.configure(text="Start")
            self._refresh_timer_label()

        def _timer_tick(self):
            if not self._timer_running:
                return
            now = time.monotonic()
            self._timer_remaining = countdown_remaining(self._timer_end, now)
            if countdown_finished(self._timer_end, now):
                self._timer_running = False
                self._timer_remaining = 0.0
                self.timer_start_button.configure(text="Start")
                beep()
                if messagebox is not None:
                    messagebox.showinfo(
                        "Timer", "Your %s timer is done."
                        % format_countdown(self._timer_total))
            self._refresh_timer_label()

        # -- alarms tab ----------------------------------------------------

        def _build_alarms_tab(self):
            self.alarms_frame = tk.Frame(self.root)
            form = tk.Frame(self.alarms_frame)
            form.pack(fill="x", padx=20, pady=(24, 8))
            self.alarm_time_entry = tk.Entry(form, font=("Segoe UI", 12),
                                             width=8)
            self.alarm_time_entry.pack(side="left", padx=(0, 8))
            self.alarm_time_entry.insert(0, "07:30")
            self.alarm_label_entry = tk.Entry(form, font=("Segoe UI", 12),
                                              width=14)
            self.alarm_label_entry.pack(side="left", fill="x", expand=True,
                                        padx=(0, 8))
            self.alarm_label_entry.insert(0, "Wake up")
            self.alarm_days_entry = tk.Entry(form, font=("Segoe UI", 12),
                                             width=10)
            self.alarm_days_entry.pack(side="left", padx=(0, 8))
            self.alarm_days_entry.insert(0, "daily")
            self.alarm_add_button = tk.Button(
                form, text="Add alarm", font=("Segoe UI", 11), bd=0,
                command=self._add_alarm)
            self.alarm_add_button.pack(side="left")
            self.alarm_form = form
            self.alarm_hint = tk.Label(
                self.alarms_frame,
                text="Time as HH:MM or H:MM am/pm, a label, and repeat "
                     "days: daily, "
                     "weekdays, weekends, Mon, Wed, Fri, or blank for once. "
                     "Double-click an alarm to enable or disable it.",
                font=("Segoe UI", 10), wraplength=480, justify="center")
            self.alarm_hint.pack(fill="x", padx=20, pady=(0, 8))
            self.alarms_frame.bind(
                "<Configure>",
                lambda event: self.alarm_hint.configure(
                    wraplength=max(280, event.width - 40)))
            self.next_alarm_label = tk.Label(
                self.alarms_frame, font=("Segoe UI", 11, "bold"))
            self.next_alarm_label.pack(fill="x", padx=20, pady=(0, 4))
            self.alarm_list = tk.Listbox(
                self.alarms_frame, font=("Segoe UI", 11), height=8,
                bd=0, highlightthickness=0)
            self.alarm_list.pack(fill="both", expand=True, padx=20, pady=4)
            self.alarm_list.bind("<Double-Button-1>",
                                 lambda event: self._toggle_alarm())
            self.alarm_list.bind("<Return>",
                                 lambda event: self._toggle_alarm())
            self.alarm_list.bind("<Delete>",
                                 lambda event: self._delete_alarm())
            self._refresh_alarm_list()
            self.alarm_button_row = tk.Frame(self.alarms_frame)
            self.alarm_button_row.pack(pady=12)
            self.alarm_edit_button = tk.Button(
                self.alarm_button_row, text="Edit selected",
                font=("Segoe UI", 11), bd=0, command=self._edit_alarm)
            self.alarm_edit_button.pack(side="left", padx=4)
            self.alarm_snooze_button = tk.Button(
                self.alarm_button_row, text="Snooze 5 min",
                font=("Segoe UI", 11), bd=0, command=self._snooze_alarm)
            self.alarm_snooze_button.pack(side="left", padx=4)
            self.alarm_delete_button = tk.Button(
                self.alarm_button_row, text="Delete selected",
                font=("Segoe UI", 11), bd=0, command=self._delete_alarm)
            self.alarm_delete_button.pack(side="left", padx=4)

        def _add_alarm(self):
            try:
                alarm_time = parse_alarm_time(self.alarm_time_entry.get())
            except ValueError as exc:
                if messagebox is not None:
                    messagebox.showerror("Invalid time", str(exc))
                return
            try:
                days = parse_alarm_days(self.alarm_days_entry.get())
            except ValueError as exc:
                if messagebox is not None:
                    messagebox.showerror("Invalid days", str(exc))
                return
            label = self.alarm_label_entry.get().strip() or "Alarm"
            self.alarms.append({"time": alarm_time, "label": label,
                                "enabled": True, "days": days})
            self._refresh_alarm_list()

        def _edit_alarm(self):
            selection = self.alarm_list.curselection()
            if not selection:
                return
            try:
                alarm_time = parse_alarm_time(self.alarm_time_entry.get())
                days = parse_alarm_days(self.alarm_days_entry.get())
            except ValueError as exc:
                if messagebox is not None:
                    messagebox.showerror("Invalid alarm", str(exc))
                return
            update_alarm(self.alarms, selection[0], alarm_time,
                         self.alarm_label_entry.get(), days)
            self._refresh_alarm_list()

        def _snooze_alarm(self):
            selection = self.alarm_list.curselection()
            if not selection:
                return
            self.alarms.append(snooze_alarm(
                self.alarms[selection[0]], datetime.now()))
            self._refresh_alarm_list()

        def _delete_alarm(self):
            selection = self.alarm_list.curselection()
            if not selection:
                return
            del self.alarms[selection[0]]
            self._refresh_alarm_list()

        def _toggle_alarm(self):
            selection = self.alarm_list.curselection()
            if not selection:
                return
            toggle_alarm_enabled(self.alarms, selection[0])
            self._refresh_alarm_list()

        def _refresh_alarm_list(self):
            self.settings["alarms"] = self.alarms
            save_settings(settings_path(), self.settings)
            self.alarm_list.delete(0, "end")
            for alarm in self.alarms:
                days_label = format_alarm_days(alarm.get("days"))
                if alarm.get("enabled", True):
                    text = "%s  %s  (%s)" % (alarm["time"], alarm["label"],
                                              days_label)
                else:
                    text = "[off]  %s  %s  (%s)" % (
                        alarm["time"], alarm["label"], days_label)
                self.alarm_list.insert("end", text)
            self._refresh_next_alarm_label(datetime.now())

        def _refresh_next_alarm_label(self, now):
            upcoming = next_alarm(self.alarms, now)
            if upcoming is None:
                text = "No alarm set"
            else:
                alarm, moment = upcoming
                text = "Next: %s %s (%s)" % (
                    alarm["time"], alarm.get("label") or "Alarm",
                    format_time_until(moment, now))
            if self.next_alarm_label.cget("text") != text:
                self.next_alarm_label.configure(text=text)

        def _check_alarms(self, now):
            today = now.date().isoformat()
            # Forget keys from earlier days so the set stays small.
            self._fired_alarms = {
                key for key in self._fired_alarms if key[0] == today}
            for index, alarm in enumerate(self.alarms):
                # The fired key is per alarm, not one slot shared by
                # all of them: with a single shared (date, time) key,
                # a second alarm set for the same minute never rang.
                # The index is part of the key too, so two alarms with
                # the same time and the same label still ring separately.
                key = (today, index, alarm["time"])
                if alarm_due(alarm, now) and key not in self._fired_alarms:
                    self._fired_alarms.add(key)
                    beep()
                    if messagebox is not None:
                        messagebox.showinfo(
                            "Alarm",
                            "%s: %s" % (alarm["time"], alarm["label"]))

        def _draw_analog(self, now):
            canvas = self.analog_canvas
            theme = THEMES[self.theme_name]
            canvas.delete("all")
            cx, cy = 120, 120
            canvas.create_oval(10, 10, 230, 230, outline=theme["fg"], width=2)
            for minute_mark in range(60):
                angle = minute_mark * 6
                outer = hand_endpoint(cx, cy, 108, angle)
                if minute_mark % 5 == 0:
                    inner = hand_endpoint(cx, cy, 94, angle)
                    canvas.create_line(outer[0], outer[1], inner[0],
                                       inner[1], fill=theme["fg"], width=2)
                else:
                    inner = hand_endpoint(cx, cy, 102, angle)
                    canvas.create_line(outer[0], outer[1], inner[0],
                                       inner[1], fill=theme["muted"],
                                       width=1)
            for numeral, angle in (("12", 0), ("3", 90), ("6", 180),
                                   ("9", 270)):
                spot = hand_endpoint(cx, cy, 78, angle)
                canvas.create_text(spot[0], spot[1], text=numeral,
                                   fill=theme["muted"],
                                   font=("Segoe UI", 12, "bold"))
            hour_angle, minute_angle, second_angle = hand_angles(now)
            for angle, length, width, colour in (
                    (hour_angle, 55, 5, theme["fg"]),
                    (minute_angle, 85, 3, theme["fg"]),
                    (second_angle, 95, 1, theme["accent"])):
                end = hand_endpoint(cx, cy, length, angle)
                canvas.create_line(cx, cy, end[0], end[1],
                                   fill=colour, width=width)
            canvas.create_oval(cx - 5, cy - 5, cx + 5, cy + 5,
                               fill=theme["accent"], outline=theme["accent"])

        # -- theming -------------------------------------------------------

        def _apply_focus_rings(self, widget, theme):
            for child in widget.winfo_children():
                if isinstance(child, (tk.Button, tk.Entry, tk.Listbox)):
                    child.configure(highlightbackground=theme["button"],
                                    highlightcolor=theme["accent"])
                self._apply_focus_rings(child, theme)

        def apply_theme(self):
            theme = THEMES[self.theme_name]
            bg_key = "bg_day" if self._palette == "day" else "bg_night"
            bg = theme[bg_key]
            self.root.configure(bg=bg)
            self._apply_focus_rings(self.root, theme)

            for widget in ((self.title_bar, self.tab_bar, self.clock_frame)
                           + self.tab_rows):
                widget.configure(bg=bg)
            self.title_label.configure(bg=bg, fg=theme["fg"])
            for button in (self.min_button, self.close_button):
                button.configure(bg=bg, fg=theme["fg"],
                                 activebackground=theme["button"],
                                 activeforeground=theme["fg"])
            for mode, button in self.tab_buttons.items():
                button.configure(
                    bg=theme["button"] if mode == self.mode else bg,
                    fg=theme["button_fg"],
                    activebackground=theme["button"],
                    activeforeground=theme["button_fg"])
            for button in (self.hour_button, self.seconds_button,
                           self.pin_button):
                button.configure(bg=bg, fg=theme["muted"],
                                 activebackground=theme["button"],
                                 activeforeground=theme["fg"])
            self.theme_button.configure(
                text="\U0001f3a8 " + self.theme_name,
                bg=bg, fg=theme["accent"],
                activebackground=theme["button"],
                activeforeground=theme["accent"])
            self.time_label.configure(bg=bg, fg=theme["fg"])
            self.date_label.configure(bg=bg, fg=theme["muted"])
            self.analog_canvas.configure(bg=bg)
            self.stopwatch_frame.configure(bg=bg)
            self.sw_label.configure(bg=bg, fg=theme["fg"])
            self.sw_button_row.configure(bg=bg)
            for button in (self.sw_start_button, self.sw_lap_button,
                           self.sw_reset_button):
                button.configure(bg=theme["button"], fg=theme["button_fg"],
                                 activebackground=theme["button"],
                                 activeforeground=theme["button_fg"])
            self.sw_laps.configure(bg=bg, fg=theme["fg"],
                                   selectbackground=theme["button"])
            self.sw_summary_label.configure(bg=bg, fg=theme["muted"])
            self.alarms_frame.configure(bg=bg)
            for widget in (self.alarm_hint,):
                widget.configure(bg=bg, fg=theme["muted"])
            self.next_alarm_label.configure(bg=bg, fg=theme["accent"])
            self.alarm_form.configure(bg=bg)
            for widget in (self.alarm_time_entry, self.alarm_label_entry,
                           self.alarm_days_entry):
                widget.configure(bg=theme["button"], fg=theme["button_fg"],
                                 insertbackground=theme["button_fg"])
            self.alarm_button_row.configure(bg=bg)
            for button in (self.alarm_add_button, self.alarm_delete_button,
                           self.alarm_edit_button, self.alarm_snooze_button):
                button.configure(bg=theme["button"], fg=theme["button_fg"],
                                 activebackground=theme["button"],
                                 activeforeground=theme["button_fg"])
            self.alarm_list.configure(bg=bg, fg=theme["fg"],
                                      selectbackground=theme["button"])
            self.pomodoro_frame.configure(bg=bg)
            self.pomo_phase_label.configure(bg=bg, fg=theme["muted"])
            self.pomo_label.configure(bg=bg, fg=theme["fg"])
            self.pomo_button_row.configure(bg=bg)
            for button in (self.pomo_start_button, self.pomo_reset_button):
                button.configure(bg=theme["button"], fg=theme["button_fg"],
                                 activebackground=theme["button"],
                                 activeforeground=theme["button_fg"])
            self.pomo_done_label.configure(bg=bg, fg=theme["muted"])
            self.pomo_config_row.configure(bg=bg)
            for entry, label in self.pomo_entries.values():
                entry.configure(bg=theme["button"], fg=theme["button_fg"],
                                insertbackground=theme["button_fg"])
                label.configure(bg=bg, fg=theme["muted"])
            self.pomo_apply_button.configure(
                bg=theme["button"], fg=theme["button_fg"],
                activebackground=theme["button"],
                activeforeground=theme["button_fg"])
            self.pomo_history_label.configure(bg=bg, fg=theme["muted"])
            self.timer_frame.configure(bg=bg)
            self.timer_label.configure(bg=bg, fg=theme["fg"])
            for row in (self.timer_form, self.timer_preset_row,
                        self.timer_button_row):
                row.configure(bg=bg)
            for entry, unit in self.timer_entries:
                entry.configure(bg=theme["button"], fg=theme["button_fg"],
                                insertbackground=theme["button_fg"])
                unit.configure(bg=bg, fg=theme["muted"])
            for button in ([self.timer_set_button, self.timer_start_button,
                            self.timer_reset_button]
                           + self.timer_preset_buttons):
                button.configure(bg=theme["button"], fg=theme["button_fg"],
                                 activebackground=theme["button"],
                                 activeforeground=theme["button_fg"])
            self.world_frame.configure(bg=bg)
            self.zone_form.configure(bg=bg)
            for entry in (self.zone_city_entry, self.zone_name_entry):
                entry.configure(bg=theme["button"], fg=theme["button_fg"],
                                insertbackground=theme["button_fg"])
            for button in (self.zone_add_button, self.zone_remove_button):
                button.configure(bg=theme["button"], fg=theme["button_fg"],
                                 activebackground=theme["button"],
                                 activeforeground=theme["button_fg"])
            for name_label, time_label in self.world_labels.values():
                name_label.master.configure(bg=bg)
                name_label.configure(bg=bg, fg=theme["muted"])
                time_label.configure(bg=bg, fg=theme["fg"])

        # -- main loop -----------------------------------------------------

        def _tick(self):
            now = datetime.now()
            self.time_label.configure(text=format_time(
                now, self.settings["hour_format"],
                self.settings["show_seconds"]))
            self.date_label.configure(text=format_date(now))
            self._draw_analog(now)
            self.sw_label.configure(
                text=format_stopwatch(self._sw_current_elapsed()))
            self.pomo_label.configure(
                text=format_countdown(self._pomo_current_remaining()))
            self._timer_tick()
            utc_now = datetime.now(timezone.utc)
            for city, zone_name in self.settings["world_zones"].items():
                city_time = world_clock_time(utc_now, zone_name)
                label = self.world_labels[city][1]
                label.configure(text=format_time(
                    city_time, self.settings["hour_format"],
                    self.settings["show_seconds"]) + format_day_offset(
                        world_day_offset(now, city_time)))
            self._check_alarms(now)
            self._refresh_next_alarm_label(now)
            palette = palette_for_hour(now.hour)
            if palette != self._palette:
                self._palette = palette
                self.apply_theme()
            self.root.after(200, self._tick)

        def close(self):
            self._save_settings()
            self.root.destroy()


def main():
    """Entry point: refuse to run headless without Tkinter, else start the app."""
    if tk is None:
        print("Tkinter is not available. On Ubuntu/Debian, install it with:",
              file=sys.stderr)
        print("    sudo apt install python3-tk", file=sys.stderr)
        return 1
    settings = load_settings(settings_path())
    root = tk.Tk()
    root.title("Extraordinary Digital Clock")
    DigitalClockApp(root, settings)
    root.mainloop()
    return 0


if __name__ == "__main__":
    sys.exit(main())
