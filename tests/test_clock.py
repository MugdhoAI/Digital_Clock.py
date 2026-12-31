"""Unit tests for the pure helpers in Digital_Clock.py.

These tests need no display: they only exercise the functions that do
not touch Tkinter. Run them from the repository root with::

    python -m unittest discover -s tests -v
"""

import json
import os
import sys
import tempfile
import unittest
from datetime import datetime, timedelta

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import Digital_Clock as clock


class TestFormatting(unittest.TestCase):
    def test_format_time(self):
        self.assertEqual(clock.format_time(datetime(2026, 11, 9, 8, 5, 3)),
                         "08:05:03")
        self.assertEqual(clock.format_time(datetime(2026, 11, 9, 0, 0, 0)),
                         "00:00:00")
        self.assertEqual(clock.format_time(datetime(2026, 11, 9, 23, 59, 59)),
                         "23:59:59")

    def test_format_time_display_options(self):
        moment = datetime(2026, 11, 9, 20, 5, 3)
        self.assertEqual(clock.format_time(moment, 12), "08:05:03 PM")
        self.assertEqual(clock.format_time(moment, 12, False), "08:05 PM")
        self.assertEqual(clock.format_time(moment, 24, False), "20:05")
        self.assertEqual(
            clock.format_time(datetime(2026, 11, 9, 0, 5, 3), 12),
            "12:05:03 AM")

    def test_format_date(self):
        self.assertEqual(clock.format_date(datetime(2026, 11, 9)),
                         "Monday, 09 November 2026")

    def test_format_stopwatch_seconds(self):
        self.assertEqual(clock.format_stopwatch(0), "00:00.00")
        self.assertEqual(clock.format_stopwatch(5.5), "00:05.50")
        self.assertEqual(clock.format_stopwatch(65.25), "01:05.25")
        self.assertEqual(clock.format_stopwatch(599.99), "09:59.99")

    def test_format_stopwatch_hours(self):
        self.assertEqual(clock.format_stopwatch(3600), "01:00:00.00")
        self.assertEqual(clock.format_stopwatch(3661.5), "01:01:01.50")

    def test_format_stopwatch_negative(self):
        with self.assertRaises(ValueError):
            clock.format_stopwatch(-1)

    def test_lap_split_seconds(self):
        laps = [5.5, 12.25, 20.0]
        self.assertEqual(clock.lap_split_seconds(laps, 0), 5.5)
        self.assertEqual(clock.lap_split_seconds(laps, 1), 6.75)
        self.assertEqual(clock.lap_split_seconds(laps, 2), 7.75)

    def test_lap_summary_fastest_and_slowest_split(self):
        # Splits are 5.5, 6.75, 7.75, 4.0: lap 4 fastest, lap 3 slowest.
        self.assertEqual(clock.lap_summary([5.5, 12.25, 20.0, 24.0]),
                         (3, 2))
        self.assertEqual(clock.lap_summary([5.0, 10.0, 15.0]), (0, 0))
        self.assertIsNone(clock.lap_summary([]))
        self.assertIsNone(clock.lap_summary([5.5]))

    def test_lap_split_seconds_rejects_bad_index(self):
        with self.assertRaises(IndexError):
            clock.lap_split_seconds([5.5], 1)
        with self.assertRaises(IndexError):
            clock.lap_split_seconds([5.5], -1)
        with self.assertRaises(IndexError):
            clock.lap_split_seconds([], 0)


class TestTimer(unittest.TestCase):
    def test_parse_timer_input(self):
        self.assertEqual(clock.parse_timer_input("", "5", ""), 300)
        self.assertEqual(clock.parse_timer_input("1", "30", "15"), 5415)
        self.assertEqual(clock.parse_timer_input(" 0 ", "0", "45"), 45)
        self.assertEqual(clock.parse_timer_input("24", "0", "0"), 86400)

    def test_parse_timer_input_rejects_bad_input(self):
        for args in (("", "", ""), ("0", "0", "0"), ("-1", "0", "0"),
                     ("a", "0", "0"), ("1.5", "0", "0"), ("25", "0", "0")):
            with self.assertRaises(ValueError, msg=str(args)):
                clock.parse_timer_input(*args)

    def test_countdown_remaining_and_finished(self):
        self.assertEqual(clock.countdown_remaining(100.0, 40.0), 60.0)
        self.assertEqual(clock.countdown_remaining(100.0, 120.0), 0.0)
        self.assertFalse(clock.countdown_finished(100.0, 99.9))
        self.assertTrue(clock.countdown_finished(100.0, 100.0))

    def test_timer_presets_within_limit(self):
        for seconds in clock.TIMER_PRESETS.values():
            self.assertGreater(seconds, 0)
            self.assertLessEqual(seconds, clock.TIMER_MAX_SECONDS)


class TestPomodoro(unittest.TestCase):
    def test_format_countdown(self):
        self.assertEqual(clock.format_countdown(1500), "25:00")
        self.assertEqual(clock.format_countdown(65), "01:05")
        self.assertEqual(clock.format_countdown(0), "00:00")
        self.assertEqual(clock.format_countdown(3599), "59:59")
        self.assertEqual(clock.format_countdown(3600), "01:00:00")
        self.assertEqual(clock.format_countdown(3661), "01:01:01")

    def test_format_countdown_clamps_negative(self):
        self.assertEqual(clock.format_countdown(-5), "00:00")

    def test_pomodoro_next_phase(self):
        self.assertEqual(clock.pomodoro_next_phase("Focus"), "Break")
        self.assertEqual(clock.pomodoro_next_phase("Break"), "Focus")
        self.assertEqual(clock.pomodoro_next_phase("Unknown"), "Focus")

    def test_pomodoro_phase_seconds(self):
        self.assertEqual(clock.pomodoro_phase_seconds("Focus"), 1500)
        self.assertEqual(clock.pomodoro_phase_seconds("Break"), 300)
        self.assertEqual(clock.pomodoro_phase_seconds("Unknown"), 1500)


class TestPomodoroConfig(unittest.TestCase):
    def test_long_break_after_fourth_focus(self):
        self.assertEqual(clock.pomodoro_next_phase("Focus", 1), "Break")
        self.assertEqual(clock.pomodoro_next_phase("Focus", 4), "Long Break")
        self.assertEqual(clock.pomodoro_next_phase("Focus", 8), "Long Break")
        self.assertEqual(clock.pomodoro_next_phase("Long Break", 4), "Focus")

    def test_phase_seconds_honour_config(self):
        config = {"focus_minutes": 50, "break_minutes": 10,
                  "long_break_minutes": 30}
        self.assertEqual(clock.pomodoro_phase_seconds("Focus", config), 3000)
        self.assertEqual(clock.pomodoro_phase_seconds("Break", config), 600)
        self.assertEqual(
            clock.pomodoro_phase_seconds("Long Break", config), 1800)

    def test_sanitize_pomodoro_config(self):
        self.assertEqual(clock.sanitize_pomodoro_config(None),
                         clock.POMODORO_DEFAULTS)
        cleaned = clock.sanitize_pomodoro_config(
            {"focus_minutes": 45, "break_minutes": 0,
             "long_break_minutes": "long"})
        self.assertEqual(cleaned, {"focus_minutes": 45, "break_minutes": 5,
                                   "long_break_minutes": 15})

    def test_record_pomodoro_session(self):
        history = clock.record_pomodoro_session({}, "2026-12-18")
        history = clock.record_pomodoro_session(history, "2026-12-18")
        history = clock.record_pomodoro_session(
            dict(history, junk="x"), "2026-12-19")
        self.assertEqual(history, {"2026-12-18": 2, "2026-12-19": 1})
        self.assertEqual(clock.pomodoro_history_total(history), 3)
        self.assertEqual(clock.pomodoro_history_total("nope"), 0)

    def test_pomodoro_recent_total_last_seven_days(self):
        today = datetime(2026, 12, 19).date()
        history = {"2026-12-19": 2, "2026-12-13": 3, "2026-12-12": 5,
                   "2026-12-25": 7, "junk": 11, "2026-12-18": True,
                   "2026-12-17": -1}
        self.assertEqual(clock.pomodoro_recent_total(history, today), 5)
        self.assertEqual(clock.pomodoro_recent_total(history, today, days=1),
                         2)
        self.assertEqual(clock.pomodoro_recent_total("nope", today), 0)
        self.assertEqual(clock.pomodoro_history_total(
            {"2026-12-19": True, "2026-12-18": 2}), 2)


class TestWorldClock(unittest.TestCase):
    def test_positive_offset(self):
        now = datetime(2026, 11, 9, 12, 0, 0)
        result = clock.world_clock_time(now, "Asia/Dhaka")
        self.assertEqual(result.replace(tzinfo=None),
                         datetime(2026, 11, 9, 18, 0, 0))
        self.assertEqual(result.utcoffset(), timedelta(hours=6))

    def test_negative_offset_crosses_midnight(self):
        now = datetime(2026, 11, 9, 2, 0, 0)
        result = clock.world_clock_time(now, "America/New_York")
        self.assertEqual(result.replace(tzinfo=None),
                         datetime(2026, 11, 8, 21, 0, 0))
        self.assertEqual(result.utcoffset(), timedelta(hours=-5))

    def test_world_day_offset(self):
        local = datetime(2026, 11, 9, 23, 0, 0)
        ahead = clock.world_clock_time(datetime(2026, 11, 9, 20, 0, 0),
                                       "Asia/Tokyo")
        behind = clock.world_clock_time(datetime(2026, 11, 9, 20, 0, 0),
                                        "America/New_York")
        same = clock.world_clock_time(datetime(2026, 11, 9, 20, 0, 0),
                                      "Europe/Berlin")
        self.assertEqual(clock.world_day_offset(local, ahead), 1)
        self.assertEqual(clock.world_day_offset(
            datetime(2026, 11, 10, 1, 0, 0), behind), -1)
        self.assertEqual(clock.world_day_offset(
            datetime(2026, 11, 9, 21, 0, 0), same), 0)
        self.assertEqual(clock.format_day_offset(1), " (+1d)")
        self.assertEqual(clock.format_day_offset(-1), " (-1d)")
        self.assertEqual(clock.format_day_offset(0), "")

    def test_fractional_offset(self):
        now = datetime(2026, 11, 9, 12, 0, 0)
        result = clock.world_clock_time(now, "Asia/Kolkata")
        self.assertEqual(result.replace(tzinfo=None),
                         datetime(2026, 11, 9, 17, 30, 0))
        self.assertEqual(result.utcoffset(),
                         timedelta(hours=5, minutes=30))

    def test_configured_cities(self):
        self.assertEqual(clock.WORLD_CLOCK_ZONES["Dhaka"], "Asia/Dhaka")
        self.assertEqual(clock.WORLD_CLOCK_ZONES["Seoul"], "Asia/Seoul")
        self.assertEqual(clock.WORLD_CLOCK_ZONES["Riyadh"], "Asia/Riyadh")
        self.assertEqual(clock.WORLD_CLOCK_ZONES["Berlin"], "Europe/Berlin")
        self.assertEqual(clock.WORLD_CLOCK_ZONES["Dublin"], "Europe/Dublin")
        self.assertEqual(clock.WORLD_CLOCK_ZONES["Kolkata"], "Asia/Kolkata")

    def test_berlin_daylight_saving_time(self):
        # 1 July is in CEST: Berlin is UTC+02:00, not the fixed UTC+01:00
        # the old offset table used all year.
        summer = clock.world_clock_time(datetime(2026, 7, 1, 12, 0, 0),
                                        "Europe/Berlin")
        self.assertEqual(summer.replace(tzinfo=None),
                         datetime(2026, 7, 1, 14, 0, 0))
        self.assertEqual(summer.utcoffset(), timedelta(hours=2))
        self.assertEqual(summer.tzname(), "CEST")

    def test_berlin_standard_time(self):
        # 15 January is in CET: Berlin is back to UTC+01:00.
        winter = clock.world_clock_time(datetime(2026, 1, 15, 12, 0, 0),
                                        "Europe/Berlin")
        self.assertEqual(winter.replace(tzinfo=None),
                         datetime(2026, 1, 15, 13, 0, 0))
        self.assertEqual(winter.utcoffset(), timedelta(hours=1))
        self.assertEqual(winter.tzname(), "CET")

    def test_dublin_daylight_saving_time(self):
        # Dublin is UTC+01:00 (IST) in summer and UTC+00:00 (GMT) in
        # winter, so a fixed offset of 0 was an hour behind in summer.
        summer = clock.world_clock_time(datetime(2026, 7, 1, 12, 0, 0),
                                        "Europe/Dublin")
        self.assertEqual(summer.replace(tzinfo=None),
                         datetime(2026, 7, 1, 13, 0, 0))
        self.assertEqual(summer.utcoffset(), timedelta(hours=1))

    def test_dublin_standard_time(self):
        winter = clock.world_clock_time(datetime(2026, 1, 15, 12, 0, 0),
                                        "Europe/Dublin")
        self.assertEqual(winter.replace(tzinfo=None),
                         datetime(2026, 1, 15, 12, 0, 0))
        self.assertEqual(winter.utcoffset(), timedelta(hours=0))


class TestWorldZoneEditing(unittest.TestCase):
    def test_add_and_remove_world_zone(self):
        zones = clock.add_world_zone(dict(clock.WORLD_CLOCK_ZONES),
                                     "Paris", "Europe/Paris")
        self.assertEqual(zones["Paris"], "Europe/Paris")
        self.assertNotIn("Paris", clock.WORLD_CLOCK_ZONES)
        zones = clock.remove_world_zone(zones, "Paris")
        self.assertNotIn("Paris", zones)

    def test_add_world_zone_rejects_bad_input(self):
        zones = dict(clock.WORLD_CLOCK_ZONES)
        for city, zone in (("", "Europe/Paris"), ("Dhaka", "Asia/Dhaka"),
                           ("Nowhere", "Mars/Olympus"), ("Paris", "")):
            with self.assertRaises(ValueError, msg=city + zone):
                clock.add_world_zone(zones, city, zone)

    def test_remove_world_zone_guards(self):
        with self.assertRaises(ValueError):
            clock.remove_world_zone({"Dhaka": "Asia/Dhaka"}, "Dhaka")
        with self.assertRaises(ValueError):
            clock.remove_world_zone(dict(clock.WORLD_CLOCK_ZONES), "Paris")

    def test_sanitize_world_zones(self):
        self.assertEqual(clock.sanitize_world_zones("nope"),
                         clock.WORLD_CLOCK_ZONES)
        self.assertEqual(clock.sanitize_world_zones({"X": "Bad/Zone"}),
                         clock.WORLD_CLOCK_ZONES)
        cleaned = clock.sanitize_world_zones(
            {"Paris": "Europe/Paris", "Bad": "Nope/Nope"})
        self.assertEqual(cleaned, {"Paris": "Europe/Paris"})


class TestAlarms(unittest.TestCase):
    def test_parse_alarm_time(self):
        self.assertEqual(clock.parse_alarm_time("7:30"), "07:30")
        self.assertEqual(clock.parse_alarm_time(" 23:59 "), "23:59")
        self.assertEqual(clock.parse_alarm_time("00:00"), "00:00")

    def test_parse_alarm_time_12_hour(self):
        self.assertEqual(clock.parse_alarm_time("7:30 pm"), "19:30")
        self.assertEqual(clock.parse_alarm_time("7:30PM"), "19:30")
        self.assertEqual(clock.parse_alarm_time("12:05 AM"), "00:05")
        self.assertEqual(clock.parse_alarm_time("12:05 pm"), "12:05")
        self.assertEqual(clock.parse_alarm_time("1:00 am"), "01:00")

    def test_parse_alarm_time_rejects_bad_input(self):
        for bad in ("", "7", "7:30:00", "24:00", "12:60", "ab:cd", "7-30",
                    "0:30 am", "13:30 pm", "7:30 xm"):
            with self.assertRaises(ValueError, msg=bad):
                clock.parse_alarm_time(bad)

    def test_alarm_due(self):
        alarm = {"time": "07:30", "label": "Wake up", "enabled": True}
        self.assertTrue(clock.alarm_due(alarm, datetime(2026, 11, 9, 7, 30, 0)))
        self.assertTrue(clock.alarm_due(alarm, datetime(2026, 11, 9, 7, 30, 45)))
        self.assertFalse(clock.alarm_due(alarm, datetime(2026, 11, 9, 7, 31, 0)))
        self.assertFalse(clock.alarm_due(alarm, datetime(2026, 11, 9, 8, 30, 0)))

    def test_alarm_due_disabled(self):
        alarm = {"time": "07:30", "label": "Wake up", "enabled": False}
        self.assertFalse(clock.alarm_due(alarm, datetime(2026, 11, 9, 7, 30, 0)))

    def test_parse_alarm_days(self):
        self.assertEqual(clock.parse_alarm_days(""), [])
        self.assertEqual(clock.parse_alarm_days("daily"), list(range(7)))
        self.assertEqual(clock.parse_alarm_days("Weekdays"), [0, 1, 2, 3, 4])
        self.assertEqual(clock.parse_alarm_days("weekends"), [5, 6])
        self.assertEqual(clock.parse_alarm_days("Fri, Mon, wed"), [0, 2, 4])
        self.assertEqual(clock.parse_alarm_days("Mon, Mon"), [0])

    def test_parse_alarm_days_rejects_bad_input(self):
        for bad in ("Funday", "Mon;Tue", "1,2"):
            with self.assertRaises(ValueError, msg=bad):
                clock.parse_alarm_days(bad)

    def test_format_alarm_days(self):
        self.assertEqual(clock.format_alarm_days([]), "Once")
        self.assertEqual(clock.format_alarm_days(range(7)), "Daily")
        self.assertEqual(clock.format_alarm_days([0, 1, 2, 3, 4]), "Weekdays")
        self.assertEqual(clock.format_alarm_days([5, 6]), "Weekends")
        self.assertEqual(clock.format_alarm_days([4, 0]), "Mon, Fri")

    def test_alarm_days_accept_day_names(self):
        # Settings written with day names must not read back as Once.
        self.assertEqual(
            clock.normalize_alarm_days(["Mon", "Tue", "Wed", "Thu", "Fri"]),
            [0, 1, 2, 3, 4])
        self.assertEqual(clock.normalize_alarm_days(["saturday", "Sun"]),
                         [5, 6])
        self.assertEqual(clock.normalize_alarm_days("Mon, Wed"), [0, 2])
        self.assertEqual(clock.normalize_alarm_days("weekdays"),
                         [0, 1, 2, 3, 4])
        self.assertEqual(clock.normalize_alarm_days([True, 9, "x", 2]), [2])
        self.assertEqual(clock.format_alarm_days(["Mon", "Tue", "Wed",
                                                  "Thu", "Fri"]),
                         "Weekdays")
        self.assertEqual(clock.format_alarm_days(["Sat", "Sun"]), "Weekends")

    def test_alarm_days_round_trip_through_settings(self):
        stored = [{"time": "07:00", "label": "Wake up", "enabled": True,
                   "days": ["Mon", "Tue", "Wed", "Thu", "Fri"]},
                  {"time": "21:30", "label": "Revision", "enabled": True,
                   "days": clock.parse_alarm_days("Sat, Sun")}]
        cleaned = clock.sanitize_alarms(stored)
        self.assertEqual([alarm["days"] for alarm in cleaned],
                         [[0, 1, 2, 3, 4], [5, 6]])
        self.assertEqual([clock.format_alarm_days(alarm["days"])
                          for alarm in cleaned],
                         ["Weekdays", "Weekends"])
        # 2026-11-09 is a Monday, 2026-11-14 is a Saturday.
        self.assertTrue(clock.alarm_due(cleaned[0],
                                        datetime(2026, 11, 9, 7, 0, 0)))
        self.assertFalse(clock.alarm_due(cleaned[1],
                                         datetime(2026, 11, 9, 21, 30, 0)))
        self.assertTrue(clock.alarm_due(cleaned[1],
                                        datetime(2026, 11, 14, 21, 30, 0)))

    def test_alarm_due_respects_repeat_days(self):
        # 2026-11-09 is a Monday.
        monday = datetime(2026, 11, 9, 7, 30, 0)
        tuesday = datetime(2026, 11, 10, 7, 30, 0)
        alarm = {"time": "07:30", "label": "Gym", "enabled": True,
                 "days": [0, 2, 4]}
        self.assertTrue(clock.alarm_due(alarm, monday))
        self.assertFalse(clock.alarm_due(alarm, tuesday))

    def test_update_alarm_keeps_enabled_and_clears_snooze(self):
        alarms = [{"time": "07:30", "label": "Wake up", "enabled": False,
                   "days": [0], "snooze_until": "2026-11-09T07:35:00"}]
        updated = clock.update_alarm(alarms, 0, "08:00", "  Gym  ", [1, 3])
        self.assertEqual(updated["time"], "08:00")
        self.assertEqual(updated["label"], "Gym")
        self.assertEqual(updated["days"], [1, 3])
        self.assertFalse(updated["enabled"])
        self.assertNotIn("snooze_until", updated)
        with self.assertRaises(IndexError):
            clock.update_alarm(alarms, 5, "08:00", "Gym", [])

    def test_snooze_alarm_fires_five_minutes_later(self):
        alarm = {"time": "07:30", "label": "Wake up", "enabled": True,
                 "days": [0]}
        snoozed = clock.snooze_alarm(alarm, datetime(2026, 11, 9, 7, 30, 20))
        self.assertEqual(snoozed["time"], "07:35")
        self.assertEqual(snoozed["label"], "Wake up (snooze)")
        self.assertTrue(clock.alarm_due(snoozed, datetime(2026, 11, 9, 7, 35, 0)))
        self.assertFalse(clock.alarm_due(snoozed, datetime(2026, 11, 9, 7, 34, 0)))
        self.assertEqual(alarm["time"], "07:30")

    def test_snooze_past_midnight_fires_next_day(self):
        alarm = {"time": "23:58", "label": "Late", "enabled": True}
        snoozed = clock.snooze_alarm(alarm, datetime(2026, 11, 9, 23, 58, 0))
        self.assertEqual(snoozed["time"], "00:03")
        self.assertFalse(clock.alarm_due(snoozed, datetime(2026, 11, 9, 0, 3, 0)))
        self.assertTrue(clock.alarm_due(snoozed, datetime(2026, 11, 10, 0, 3, 0)))

    def test_toggle_alarm_enabled(self):
        alarms = [{"time": "07:30", "label": "Wake up", "enabled": True}]
        self.assertFalse(clock.toggle_alarm_enabled(alarms, 0))
        self.assertFalse(alarms[0]["enabled"])
        self.assertTrue(clock.toggle_alarm_enabled(alarms, 0))
        self.assertTrue(alarms[0]["enabled"])

    def test_toggle_alarm_missing_key_counts_as_enabled(self):
        alarms = [{"time": "07:30", "label": "Wake up"}]
        self.assertFalse(clock.toggle_alarm_enabled(alarms, 0))
        self.assertFalse(alarms[0]["enabled"])

    def test_toggle_alarm_rejects_bad_index(self):
        with self.assertRaises(IndexError):
            clock.toggle_alarm_enabled([], 0)
        with self.assertRaises(IndexError):
            clock.toggle_alarm_enabled([{"time": "07:30"}], -1)

    def test_next_alarm_picks_soonest_enabled(self):
        now = datetime(2026, 11, 9, 6, 0, 0)  # a Monday
        alarms = [
            {"time": "07:30", "label": "Later", "enabled": True, "days": []},
            {"time": "06:30", "label": "Off", "enabled": False, "days": []},
            {"time": "09:00", "label": "Weekend", "enabled": True,
             "days": [5, 6]},
        ]
        alarm, moment = clock.next_alarm(alarms, now)
        self.assertEqual(alarm["label"], "Later")
        self.assertEqual(moment, datetime(2026, 11, 9, 7, 30, 0))

    def test_next_alarm_repeat_day_and_past_time_roll_forward(self):
        now = datetime(2026, 11, 9, 8, 0, 0)  # a Monday
        weekend = [{"time": "09:00", "label": "Weekend", "enabled": True,
                    "days": [5, 6]}]
        _alarm, moment = clock.next_alarm(weekend, now)
        self.assertEqual(moment, datetime(2026, 11, 14, 9, 0, 0))
        daily = [{"time": "07:30", "label": "Daily", "enabled": True,
                  "days": list(range(7))}]
        _alarm, moment = clock.next_alarm(daily, now)
        self.assertEqual(moment, datetime(2026, 11, 10, 7, 30, 0))

    def test_next_alarm_none_and_snooze(self):
        now = datetime(2026, 11, 9, 6, 0, 0)
        self.assertIsNone(clock.next_alarm([], now))
        self.assertIsNone(clock.next_alarm(
            [{"time": "07:30", "enabled": False}], now))
        snoozed = clock.snooze_alarm(
            {"time": "06:00", "label": "Wake up", "enabled": True}, now)
        alarm, moment = clock.next_alarm([snoozed], now)
        self.assertEqual(moment, datetime(2026, 11, 9, 6, 5, 0))
        self.assertIn("snooze", alarm["label"])

    def test_format_time_until(self):
        now = datetime(2026, 11, 9, 6, 0, 0)
        self.assertEqual(clock.format_time_until(now, now), "now")
        self.assertEqual(clock.format_time_until(
            now + timedelta(minutes=12), now), "in 12m")
        self.assertEqual(clock.format_time_until(
            now + timedelta(hours=2, minutes=15), now), "in 2h 15m")
        self.assertEqual(clock.format_time_until(
            now + timedelta(days=2, hours=3), now), "in 2d 3h")


@unittest.skipIf(clock.tk is None, "Tkinter is not available")
class TestAlarmFiring(unittest.TestCase):
    """Exercise DigitalClockApp._check_alarms without a display.

    The app object is created without __init__ (so no window is built),
    and the module level beep/messagebox are replaced with recorders.
    """

    def setUp(self):
        self.beeps = []
        self.popups = []
        self._real_beep = clock.beep
        self._real_messagebox = clock.messagebox
        clock.beep = lambda: self.beeps.append(1)

        popups = self.popups

        class FakeMessagebox:
            @staticmethod
            def showinfo(title, message):
                popups.append(message)

        clock.messagebox = FakeMessagebox

    def tearDown(self):
        clock.beep = self._real_beep
        clock.messagebox = self._real_messagebox

    def make_app(self, alarms):
        app = clock.DigitalClockApp.__new__(clock.DigitalClockApp)
        app.alarms = alarms
        app._last_fired = None     # fired-state attribute before the fix
        app._fired_alarms = set()  # fired-state attribute after the fix
        return app

    def test_two_alarms_in_the_same_minute_both_fire(self):
        # Regression test: the fired key used to be one (date, time)
        # slot shared by every alarm, so the second alarm set for
        # 07:30 was silently swallowed.
        app = self.make_app([
            {"time": "07:30", "label": "Wake up", "enabled": True},
            {"time": "07:30", "label": "Take medicine", "enabled": True},
        ])
        app._check_alarms(datetime(2026, 11, 9, 7, 30, 0))
        self.assertEqual(len(self.beeps), 2)
        self.assertEqual(len(self.popups), 2)
        self.assertTrue(any("Wake up" in p for p in self.popups))
        self.assertTrue(any("Take medicine" in p for p in self.popups))

    def test_two_identical_alarms_both_fire(self):
        # Regression test: the fired key used to include the label, so
        # two alarms with the same time and the same label shared one
        # slot and only the first one rang.
        app = self.make_app([
            {"time": "07:30", "label": "Wake up", "enabled": True},
            {"time": "07:30", "label": "Wake up", "enabled": True},
        ])

        app._check_alarms(datetime(2026, 11, 9, 7, 30, 0))

        self.assertEqual(len(self.beeps), 2)
        self.assertEqual(len(self.popups), 2)

    def test_alarm_rings_once_per_minute(self):
        app = self.make_app([
            {"time": "07:30", "label": "Wake up", "enabled": True},
        ])
        app._check_alarms(datetime(2026, 11, 9, 7, 30, 0))
        app._check_alarms(datetime(2026, 11, 9, 7, 30, 45))
        self.assertEqual(len(self.beeps), 1)

    def test_alarm_fires_again_the_next_day(self):
        app = self.make_app([
            {"time": "07:30", "label": "Wake up", "enabled": True},
        ])
        app._check_alarms(datetime(2026, 11, 9, 7, 30, 0))
        app._check_alarms(datetime(2026, 11, 10, 7, 30, 0))
        self.assertEqual(len(self.beeps), 2)


class TestAnalogGeometry(unittest.TestCase):
    def test_hand_angles(self):
        self.assertEqual(clock.hand_angles(datetime(2026, 11, 9, 3, 0, 0)),
                         (90.0, 0.0, 0))
        self.assertEqual(clock.hand_angles(datetime(2026, 11, 9, 12, 0, 0)),
                         (0.0, 0.0, 0))
        self.assertEqual(clock.hand_angles(datetime(2026, 11, 9, 6, 30, 0)),
                         (195.0, 180.0, 0))

    def test_second_hand_moves_smoothly(self):
        half = clock.hand_angles(datetime(2026, 11, 9, 0, 0, 30, 500000))
        self.assertAlmostEqual(half[2], 183.0, places=6)

    def test_hand_endpoint_cardinal_points(self):
        cases = (
            (0, (120.0, 20.0)),
            (90, (220.0, 120.0)),
            (180, (120.0, 220.0)),
            (270, (20.0, 120.0)),
        )
        for angle, expected in cases:
            got = clock.hand_endpoint(120, 120, 100, angle)
            self.assertAlmostEqual(got[0], expected[0], places=9)
            self.assertAlmostEqual(got[1], expected[1], places=9)


class TestThemes(unittest.TestCase):
    def test_palette_for_hour(self):
        self.assertEqual(clock.palette_for_hour(6), "day")
        self.assertEqual(clock.palette_for_hour(12), "day")
        self.assertEqual(clock.palette_for_hour(17), "day")
        self.assertEqual(clock.palette_for_hour(18), "night")
        self.assertEqual(clock.palette_for_hour(0), "night")
        self.assertEqual(clock.palette_for_hour(23), "night")

    def test_next_theme_cycles(self):
        self.assertEqual(clock.next_theme("Cyberpunk"), "Minimal Light")
        self.assertEqual(clock.next_theme("Minimal Light"), "Old Money")
        self.assertEqual(clock.next_theme("Old Money"), "Cyberpunk")
        self.assertEqual(clock.next_theme("Unknown"), "Cyberpunk")

    def test_all_themes_have_all_keys(self):
        keys = {"bg", "bg_day", "bg_night", "fg", "accent", "muted",
                "button", "button_fg"}
        for name, theme in clock.THEMES.items():
            self.assertEqual(set(theme), keys, name)


    def test_theme_text_meets_wcag_aa(self):
        # Small text needs 4.5 to 1. Muted and accent are used for
        # labels and the theme button, so they are held to it on both
        # the day and night backgrounds of every theme.
        for name, theme in clock.THEMES.items():
            for bg_key in ("bg_day", "bg_night"):
                for fg_key in ("fg", "muted", "accent"):
                    self.assertGreaterEqual(
                        clock.contrast_ratio(theme[fg_key], theme[bg_key]),
                        4.5, "%s %s on %s" % (name, fg_key, bg_key))
            self.assertGreaterEqual(
                clock.contrast_ratio(theme["button_fg"], theme["button"]),
                4.5, name)

    def test_contrast_ratio_extremes(self):
        self.assertAlmostEqual(clock.contrast_ratio("#000000", "#ffffff"),
                               21.0, places=1)
        self.assertAlmostEqual(clock.contrast_ratio("#123456", "#123456"),
                               1.0, places=6)


    def test_mode_for_shortcut(self):
        self.assertEqual(clock.mode_for_shortcut("1"), "Clock")
        self.assertEqual(clock.mode_for_shortcut("4"), "Timer")
        self.assertEqual(clock.mode_for_shortcut("5"), "Pomodoro")
        self.assertIsNone(clock.mode_for_shortcut("6"))
        self.assertIsNone(clock.mode_for_shortcut("a"))


class TestSettings(unittest.TestCase):
    def test_missing_file_returns_defaults(self):
        settings = clock.load_settings("/nonexistent/settings.json")
        self.assertEqual(settings, clock.DEFAULT_SETTINGS)

    def test_corrupt_file_returns_defaults(self):
        with tempfile.NamedTemporaryFile("w", suffix=".json",
                                         delete=False) as handle:
            handle.write("{not json")
            path = handle.name
        try:
            self.assertEqual(clock.load_settings(path),
                             clock.DEFAULT_SETTINGS)
        finally:
            os.unlink(path)

    def test_save_and_load_roundtrip(self):
        with tempfile.TemporaryDirectory() as directory:
            path = os.path.join(directory, "settings.json")
            stored = {"theme": "Old Money", "geometry": "600x800+10+20",
                      "mode": "Stopwatch"}
            self.assertTrue(clock.save_settings(path, stored))
            loaded = clock.load_settings(path)
            for key, value in stored.items():
                self.assertEqual(loaded[key], value)

    def test_save_settings_is_atomic_and_leaves_no_temp_file(self):
        with tempfile.TemporaryDirectory() as directory:
            path = os.path.join(directory, "settings.json")
            self.assertTrue(clock.save_settings(path, {"theme": "Old Money"}))
            self.assertEqual(sorted(os.listdir(directory)), ["settings.json"])
            with open(path, encoding="utf-8") as handle:
                self.assertTrue(handle.read().endswith("\n"))

    def test_failed_save_keeps_previous_settings(self):
        with tempfile.TemporaryDirectory() as directory:
            path = os.path.join(directory, "settings.json")
            self.assertTrue(clock.save_settings(path, {"theme": "Old Money"}))
            self.assertFalse(clock.save_settings(
                path, {"theme": object()}))
            self.assertEqual(clock.load_settings(path)["theme"], "Old Money")
            self.assertEqual(sorted(os.listdir(directory)), ["settings.json"])

    def test_pomodoro_mode_is_kept(self):
        with tempfile.TemporaryDirectory() as directory:
            path = os.path.join(directory, "settings.json")
            stored = {"theme": "Cyberpunk",
                      "geometry": "520x660+100+100",
                      "mode": "Pomodoro"}
            with open(path, "w", encoding="utf-8") as handle:
                json.dump(stored, handle)
            self.assertEqual(clock.load_settings(path)["mode"], "Pomodoro")

    def test_unknown_theme_and_mode_fall_back(self):
        with tempfile.TemporaryDirectory() as directory:
            path = os.path.join(directory, "settings.json")
            with open(path, "w", encoding="utf-8") as handle:
                json.dump({"theme": "Nope", "mode": "Nope",
                           "geometry": "400x500+10+20"}, handle)
            settings = clock.load_settings(path)
            self.assertEqual(settings["theme"], "Cyberpunk")
            self.assertEqual(settings["mode"], "Clock")
            self.assertEqual(settings["geometry"], "540x740+10+20")

    def test_invalid_geometry_falls_back(self):
        with tempfile.TemporaryDirectory() as directory:
            path = os.path.join(directory, "settings.json")
            stored = {"theme": "Cyberpunk",
                      "geometry": "not a geometry",
                      "mode": "Clock"}
            with open(path, "w", encoding="utf-8") as handle:
                json.dump(stored, handle)
            settings = clock.load_settings(path)
            self.assertEqual(settings["geometry"],
                             clock.DEFAULT_SETTINGS["geometry"])
            self.assertEqual(settings["theme"], "Cyberpunk")

    def test_non_string_theme_falls_back(self):
        # A theme stored as a list or object used to crash load_settings
        # with TypeError (unhashable type) when it was checked against
        # the THEMES dict, instead of falling back to the default.
        for bad_theme in (["Cyberpunk"], {"name": "Cyberpunk"}, 123):
            with tempfile.TemporaryDirectory() as directory:
                path = os.path.join(directory, "settings.json")
                stored = {"theme": bad_theme,
                          "geometry": "400x500+10+20",
                          "mode": "Clock"}
                with open(path, "w", encoding="utf-8") as handle:
                    json.dump(stored, handle)
                settings = clock.load_settings(path)
                self.assertEqual(settings["theme"], "Cyberpunk")

    def test_small_geometry_is_grown_to_minimum(self):
        # A window saved before the two-row header must not reopen
        # with the theme and display controls clipped off-window.
        self.assertEqual(clock.clamp_geometry("520x660+100+100"),
                         "540x740+100+100")
        self.assertEqual(clock.clamp_geometry("400x500-10-20"),
                         "540x740-10-20")
        self.assertEqual(clock.clamp_geometry("800x900+5+5"),
                         "800x900+5+5")
        self.assertEqual(clock.clamp_geometry("nope"),
                         clock.DEFAULT_SETTINGS["geometry"])
        self.assertEqual(clock.clamp_geometry(123),
                         clock.DEFAULT_SETTINGS["geometry"])
        width, height = clock.DEFAULT_SETTINGS["geometry"].split("+")[0] \
            .split("x")
        self.assertGreaterEqual(int(width), clock.MIN_WINDOW_WIDTH)
        self.assertGreaterEqual(int(height), clock.MIN_WINDOW_HEIGHT)

    def test_non_string_geometry_falls_back(self):
        with tempfile.TemporaryDirectory() as directory:
            path = os.path.join(directory, "settings.json")
            stored = {"theme": "Cyberpunk", "geometry": 123,
                      "mode": "Clock"}
            with open(path, "w", encoding="utf-8") as handle:
                json.dump(stored, handle)
            settings = clock.load_settings(path)
            self.assertEqual(settings["geometry"],
                             clock.DEFAULT_SETTINGS["geometry"])

    def test_alarms_survive_save_and_load(self):
        with tempfile.TemporaryDirectory() as directory:
            path = os.path.join(directory, "settings.json")
            stored = dict(clock.DEFAULT_SETTINGS)
            stored["alarms"] = [
                {"time": "07:30", "label": "Wake up", "enabled": True,
                 "days": [0, 1, 2, 3, 4]},
                {"time": "25:99", "label": "Broken"},
                "not a dict",
            ]
            self.assertTrue(clock.save_settings(path, stored))
            alarms = clock.load_settings(path)["alarms"]
            self.assertEqual(len(alarms), 1)
            self.assertEqual(alarms[0]["days"], [0, 1, 2, 3, 4])

    def test_sanitize_alarms_drops_malformed_entries(self):
        self.assertEqual(clock.sanitize_alarms("nope"), [])
        cleaned = clock.sanitize_alarms([
            {"time": "8:05", "days": [9, 1, 1, "x"], "enabled": 0},
            {"time": "bad"},
        ])
        self.assertEqual(cleaned, [{"time": "08:05", "label": "Alarm",
                                     "enabled": False, "days": [1]}])

    def test_beep_does_not_raise(self):
        clock.beep()


if __name__ == "__main__":
    unittest.main()
