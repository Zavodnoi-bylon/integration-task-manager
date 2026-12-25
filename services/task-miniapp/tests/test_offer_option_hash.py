import hashlib
import json
import unittest
from dataclasses import asdict, replace
from uuid import UUID

from dest_miniapp.models import Actor
from dest_miniapp.use_cases import CreateTicketCommand, MephistoNamingOptions, _payload_hash


class OfferOptionHashTests(unittest.TestCase):
    def test_unselected_options_preserve_pre_upgrade_idempotency(self):
        command = CreateTicketCommand("mephisto", Actor(100, "Test", "client"),
                                      UUID(int=1), "destination", "Original offer",
                                      mephisto_naming=MephistoNamingOptions())
        legacy = asdict(command)
        legacy.pop("idempotency_key")
        legacy.pop("source_draft")
        legacy.pop("offer_plan")
        actor = legacy.pop("actor")
        legacy["actor_telegram_user_id"] = actor["telegram_user_id"]
        legacy["command_type"] = "CreateTicketCommand"
        legacy["mephisto_naming"].pop("no_rate")
        legacy["mephisto_naming"].pop("multigeo")
        expected = hashlib.sha256(json.dumps(legacy, sort_keys=True, separators=(",", ":"), default=str).encode()).hexdigest()
        self.assertEqual(_payload_hash(command), expected)
        for options in (MephistoNamingOptions(no_rate=True), MephistoNamingOptions(multigeo=True)):
            self.assertNotEqual(_payload_hash(replace(command, mephisto_naming=options)), expected)
