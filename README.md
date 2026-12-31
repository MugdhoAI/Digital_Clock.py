# Extraordinary Digital Clock

A desktop clock application built with Python and Tkinter. It goes well beyond a
basic `datetime` + `Label` tutorial project into a small multi-feature desktop
app with real UI/UX and software design decisions behind it.

![Digital Clock Screenshot](screenshot.png)

## Features

- **Custom window chrome**: borderless, draggable window with its own
  minimize/close controls instead of relying on the OS title bar.
- **Time of day reactive background**: the gradient shifts color palette
  depending on the current hour (day tones vs. night tones), recalculated
  every 30 seconds.
- **Digital + analog display**: a live analog clock face is drawn on a
  `Canvas` using trigonometry for the hour/minute/second hands, alongside the
  standard digital readout and full date.
- **World clock panel**: configurable timezones (Dhaka, Seoul, Riyadh,
  Berlin, Dublin, Kolkata by default) shown with real IANA zone names via
  `zoneinfo`, updating live alongside the local clock. Half hour zones
  such as Kolkata (UTC+05:30) work too, and daylight saving time is
  followed automatically, so Berlin and Dublin stay correct in summer.
  Add or remove cities from the clock tab by city name and IANA zone,
  for example Paris and `Europe/Paris`. Times that fall on another
  calendar day carry a (+1d) or (-1d) mark.
- **Theme switcher**: three built-in themes (Cyberpunk, Minimal Light, Old
  Money) swappable instantly via a click, no restart required.
- **Stopwatch**: start/stop/lap/reset, with a scrolling lap history. Each
  lap shows its split time since the previous lap, and the fastest
  and slowest laps are summarised under the list.
- **Alarms**: multiple labeled alarms with repeat days (daily, weekdays,
  weekends, chosen days, or one-off), edit, delete, and a five minute
  snooze that fires on the right day even past midnight. Times can
  be entered as 19:30 or 7:30 pm, and the tab shows the next alarm
  with how long until it rings. A popup and
  audible beep fire when one is triggered. Double-click an alarm, or
  select it and press Enter, to enable or disable it. Alarms persist
  across restarts.
- **Countdown timer**: hours, minutes, and seconds entry plus one-click
  presets from one minute to one hour, with a beep and popup at zero.
- **Pomodoro mode**: configurable focus, break, and long break lengths,
  a long break after every fourth focus session, and a session history
  kept by day, with today, last seven days, and all time counts.
- **Display options**: 12 or 24 hour format, seconds on or off, and an
  always-on-top pin in the tab bar.
- **Persistent settings**: theme, window position, active mode, alarms,
  world clock cities, display options, and Pomodoro state are saved to
  `settings.json` and restored on the next launch, written atomically
  so a crash cannot corrupt the file. A corrupt settings
  file, or values the app cannot use, fall back to the defaults instead
  of crashing.

## Why this project (design notes)

This was deliberately built with a class based architecture
(`DigitalClockApp`) rather than flat procedural script logic, to demonstrate:

- Encapsulation of state (theme, alarms, stopwatch) inside a single object
  rather than scattered globals.
- Correct use of Tkinter's event-driven model: `.after()` for scheduled
  updates instead of blocking loops, which is the single most common mistake
  beginners make with GUI programming in Python.
- Basic 2D geometry/trigonometry applied to a real rendering problem (the
  analog clock hands).
- File I/O and state persistence via JSON, mirroring how real desktop apps
  remember user preferences.

## Requirements

- Python 3.9 or later (for the standard library `zoneinfo` module)
- Tkinter (bundled with most Python installations; on Ubuntu/Debian, install
  via `sudo apt install python3-tk` if it's missing)
- `winsound` is used for the alarm beep on Windows automatically; on macOS/
  Linux the app falls back to a terminal bell instead of crashing.

No third party packages are required, everything here uses the Python
standard library. World clock times use `zoneinfo` with IANA zone names,
so each city follows its real local time, including daylight saving time.
`zoneinfo` reads the system timezone database; on platforms without one,
such as Windows, install the `tzdata` package so the zone names resolve.

## Running it

```bash
python Digital_Clock.py
```

The window remembers its last position and theme between runs via
`settings.json`, which is created automatically next to the script on first
launch. This file is user specific runtime state, not source code: it's
listed in `.gitignore` so it won't be committed to the repository.

## Tests

The pure logic lives in functions that do not touch Tkinter, so it is
covered by unit tests that need no display: time formatting, world clock
zones (including Berlin and Dublin in both daylight saving and standard
time), stopwatch formatting and lap splits, alarm parsing and toggling,
analog hand geometry, Pomodoro countdown and phases, themes, and settings
load/save.

```bash
python -m unittest discover -s tests -v
```

## Controls

- **Drag** the title bar (or anywhere on the background) to move the window.
- Click **Clock / Stopwatch / Alarms / Timer / Pomodoro** tabs, or press
  **1 to 5**, to switch modes.
- **Double-click** an alarm, or select it and press **Enter**, to enable
  or disable it. **Delete** removes the selected alarm.
- Press **Ctrl+T** to cycle themes.
- Click the **🎨 theme name** in the top-right of the tab bar to cycle themes.
- Press **Esc** or click **✕** to close the app.

## Possible future additions

- Weather integration via a free API alongside the time
- Offline text-to-speech time announcements
- Multiple countdown timers at once

## License

MIT. Feel free to fork and build on this.
