import unittest
from uuid import uuid4

from pydantic import ValidationError
from dest_miniapp.dto import DestinationFormState, FormDraftSaveInput


class FormStateTests(unittest.TestCase):
    def test_raw_partial_values_and_full_ui_landing_label_are_preserved(self):
        raw = {'cap': '0', 'rate': '-1', 'landings': [{'label': 'L' * 512, 'url': ''}],
               'source_choice': 'custom', 'source_custom': '', 'source_override': True,
               'no_rate': True, 'multigeo': True}
        saved = DestinationFormState.model_validate(raw).model_dump()
        for key, value in raw.items():
            self.assertEqual(saved[key], value)
        with self.assertRaises(ValidationError):
            DestinationFormState.model_validate({'landings': [{'label': 'L' * 513}]})

    def test_client_cannot_supply_profile_or_author_context(self):
        payload = {'form_id': str(uuid4()), 'expected_version': 0, 'form_state': {}}
        for extra in [{'profile_key': 'other'}, {'author_user_id': 1}, {'tenant_uuid': str(uuid4())}]:
            with self.assertRaises(ValidationError):
                FormDraftSaveInput.model_validate({**payload, **extra})
