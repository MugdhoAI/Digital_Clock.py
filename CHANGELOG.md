# Changelog

## 2.0.1

- Header split into two rows, tabs above and theme plus display
  controls below, so nothing clips off-window at the default size.
  Default window is now 560x760, minimum 540x740, and smaller
  saved geometries grow to fit on load.
- Alarm hint text wraps inside the window, and the Add alarm button
  is fully visible in the form row.
- Alarm repeat days stored as day names, for example "Mon", now
  read back correctly instead of showing as one-off alarms.

## 2.0.0

- Countdown timer tab with presets and a finish alert.
- Alarms gained repeat days, edit, delete, a five minute snooze, and
  persistence across restarts.
- World clock cities can be added and removed from the clock tab,
  with IANA zone validation.
- Pomodoro lengths are configurable, with a long break after every
  fourth focus session and a persisted session history.
- Display options: 12 or 24 hour format, seconds toggle, and an
  always-on-top pin, all persisted.
- Theme muted and accent colours raised to WCAG AA contrast.
- Keyboard shortcuts: 1 to 5 switch tabs, Ctrl+T cycles themes,
  Enter toggles and Delete removes a selected alarm.
- Analog face gained minute ticks, numerals, and a smooth second hand.
- Buttons gained hover states, focus rings, and pointer cursors.
