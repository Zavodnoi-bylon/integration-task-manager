import unittest
from copy import deepcopy

from dest_miniapp.offer_revisions import FIELDS, revision_delta


class OfferHistoryTests(unittest.TestCase):
    def setUp(self):
        rows = [
            dict(
                dict.fromkeys(FIELDS, ""),
                id=i,
                link=1,
                geo="HU",
                naming=f"Example {i} | HU",
                url=f"https://example.test/{i}",
            )
            for i in range(1, 11)
        ]
        self.old = {
            "plan": {"rows": rows, "comment": "not public", "links": []},
            "instructions": [],
            "important_comment": "",
        }
        self.new = deepcopy(self.old)
        self.rows = self.new["plan"]["rows"]

    def test_one_geo_edit_omits_automatic_rename_and_other_rows(self):
        self.rows[0].update(geo="RU", naming="Example 1 | RU")
        self.rows.reverse()
        self.assertEqual(
            revision_delta(self.old, self.new),
            {
                "rows": [
                    {
                        "id": 1,
                        "kind": "changed",
                        "naming": "Example 1 | RU",
                        "fields": [{"field": "geo", "before": "HU", "after": "RU"}],
                    }
                ],
                "shared": [],
            },
        )
        self.assertEqual(self.old["plan"]["rows"][0]["geo"], "HU")

    def test_edited_name_kept_even_when_several_fields_change(self):
        self.rows[0].update(
            manual_name="Manual",
            naming="Manual",
            geo="IE",
            url="https://example.test/new",
            rate="150",
            currency="EUR",
        )
        fields = revision_delta(self.old, self.new)["rows"][0]["fields"]
        self.assertEqual(
            [f["field"] for f in fields], ["geo", "rate", "currency", "url", "naming"]
        )
        self.assertEqual(
            fields[-1],
            {"field": "naming", "before": "Example 1 | HU", "after": "Manual"},
        )

    def test_all_public_fields_can_be_a_single_change(self):
        for field in FIELDS:
            with self.subTest(field=field):
                v = deepcopy(self.old)
                v["plan"]["rows"][0][field] = "new"
                changed = revision_delta(self.old, v)["rows"][0]["fields"]
                self.assertEqual([c["field"] for c in changed], [field])

    def test_removal_and_new_rows_use_stable_ids(self):
        removed = self.rows.pop(2)
        self.rows.append(dict(removed, id=11))
        delta = revision_delta(self.old, self.new)
        self.assertEqual(
            [(r["id"], r["kind"]) for r in delta["rows"]],
            [(3, "removed"), (11, "added")],
        )
        self.assertEqual(delta["rows"][0]["url"], removed["url"])

    def test_only_changed_shared_fields_and_public_parameters(self):
        note = {"source_url_index": 1, "parameter": "click", "value": "{id}"}
        self.old["instructions"] = [note, dict(note, parameter="p")]
        self.new["instructions"] = [dict(note, parameter="p", value="{custom}"), note]
        self.new["important_comment"] = "Check"
        self.assertEqual(
            revision_delta(self.old, self.new),
            {
                "rows": [],
                "shared": [
                    {"field": "important", "before": "", "after": "Check"},
                    {
                        "field": "parameter",
                        "link": 1,
                        "parameter": "p",
                        "before": "{id}",
                        "after": "{custom}",
                    },
                ],
            },
        )
