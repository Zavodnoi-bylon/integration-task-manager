from unittest import TestCase
from unittest.mock import AsyncMock

from test_api import login, make_client


class DraftSubmissionRecoveryTests(TestCase):
    def test_submit_retries_after_lost_reply_return_original_ticket(self):
        client, gateway = make_client()
        csrf = login(client).json()["csrf_token"]
        payload = {"type": "general", "body": "Synthetic task", "client_comment": "note", "expected_version":1}
        first = client.post("/api/drafts/7/submit", json=payload, headers={"X-CSRF-Token": csrf})
        self.assertEqual(first.status_code, 201)
        repeated = client.post("/api/drafts/7/submit", json=payload, headers={"X-CSRF-Token": csrf})
        self.assertEqual(repeated.status_code, 201)
        self.assertEqual(first.json()["ticket_id"], repeated.json()["ticket_id"])
        self.assertTrue(repeated.json()["replayed"])

    def test_api_has_no_post_commit_draft_finalization_step(self):
        client, gateway = make_client()
        csrf = login(client).json()["csrf_token"]
        gateway.mark_draft_submitted = AsyncMock(side_effect=RuntimeError("late failure"))
        result = client.post(
            "/api/drafts/7/submit", json={"type": "general", "body": "Synthetic task", "expected_version":1},
            headers={"X-CSRF-Token": csrf},
        )
        self.assertEqual(result.status_code, 201)
        gateway.mark_draft_submitted.assert_not_called()
