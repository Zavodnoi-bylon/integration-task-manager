import unittest
from datetime import UTC, datetime, timedelta
from dest_miniapp.review_reminders import (
    first_review_reminder,
    following_review_morning,
)


class ReviewReminderSlotTests(unittest.TestCase):
    def test_first_slot_requires_more_than_a_full_day(self):
        cases = [
            (datetime(2026, 12, 7, 7, 59, 59, tzinfo=UTC), "2026-12-08T11:00:00+03:00"),
            (datetime(2026, 12, 7, 8, 0, 0, tzinfo=UTC), "2026-12-09T11:00:00+03:00"),
            (datetime(2026, 12, 7, 9, 0, 0, tzinfo=UTC), "2026-12-09T11:00:00+03:00"),
        ]
        for started, expected in cases:
            with self.subTest(started=started):
                due = first_review_reminder(started)
                self.assertEqual(due.isoformat(), expected)
                self.assertGreater(due - started, timedelta(days=1))

    def test_next_slot_is_tomorrow_even_after_delayed_acknowledgement_before_11(self):
        for hour in (1, 8, 20):
            now = datetime(2026, 12, 8, hour, tzinfo=UTC)
            self.assertEqual(
                following_review_morning(now).isoformat(), "2026-12-09T11:00:00+03:00"
            )

    def test_naive_times_are_rejected(self):
        for function in (first_review_reminder, following_review_morning):
            with self.assertRaises(ValueError):
                function(datetime(2026, 12, 7))
