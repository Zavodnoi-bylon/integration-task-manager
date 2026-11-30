import unittest

from dest_miniapp.landings import LandingInputError, parse_landings


class LandingTests(unittest.TestCase):
    def test_single_plain_url_preserves_existing_naming_and_exact_url(self):
        url = "https://example.test/path?z=2&a=%2F&a=1&t={clickid}#section"
        self.assertEqual([(item.label, item.url, item.naming) for item in parse_landings(url, "Base")], [("", url, "Base")])

    def test_arbitrary_labels_are_appended_without_model_inference(self):
        raw = "REG https://example.test/?landing=48\r\n\nWheel - https://example.test/?landing=150\nЛюбой текст: https://example.test/?landing=280"
        items = parse_landings(raw, "Base")
        self.assertEqual([item.naming for item in items], ["Base | REG", "Base | Wheel", "Base | Любой текст"])
        self.assertEqual([item.url for item in items], ["https://example.test/?landing=48", "https://example.test/?landing=150", "https://example.test/?landing=280"])

    def test_bad_rows_are_identified_and_never_silently_dropped(self):
        for row in ("broken", "https://", "REG https://example.test/ https://other.test/", "REG https://example.test/ with spaces"):
            with self.subTest(row=row), self.assertRaisesRegex(LandingInputError, "строка 2"):
                parse_landings("REG https://example.test/?a=1\n" + row, "Base")

    def test_multiple_landings_require_distinct_nonempty_labels(self):
        for row in ("https://example.test/?a=2", "reg https://example.test/?a=2"):
            with self.subTest(row=row), self.assertRaisesRegex(LandingInputError, "строка 2"):
                parse_landings("REG https://example.test/?a=1\n" + row, "Base")

    def test_same_url_can_have_different_labels(self):
        self.assertEqual(len(parse_landings("REG https://example.test/\nWheel https://example.test/", "Base")), 2)

    def test_explicit_ui_labels_keep_their_punctuation(self):
        self.assertEqual(parse_landings("Anything!:\thttps://example.test/", "Base")[0].naming, "Base | Anything!:")

    def test_limit_and_final_naming_length_are_checked(self):
        with self.assertRaisesRegex(LandingInputError, "до 20"):
            parse_landings("\n".join(f"L{i} https://example.test/?i={i}" for i in range(21)), "Base")
        with self.assertRaisesRegex(LandingInputError, "512"):
            parse_landings("REG https://example.test/", "A" * 510)


if __name__ == "__main__":
    unittest.main()
