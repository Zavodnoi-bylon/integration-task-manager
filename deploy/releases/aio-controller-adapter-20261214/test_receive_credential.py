import copy
import io
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import receive_credential as receiver

TOKEN=b'test-service-credential-'+b'a'*48


def config():
    return {'name':'team-activity-prod','services':{
        receiver.SERVICE:{'image':receiver.BASELINE_IMAGE,
            'container_name':'integration-task-manager-aio-advertiser-sync-1',
            'command':['python','-m','app.workers.aio_advertisers'],
            'environment':{'AIO_TOKEN':'existing-direct-key','OTHER_VALUE':'preserved'}},
        'unrelated':{'image':'old','environment':{'UNCHANGED':'yes'}},
    }}


class ReceiverTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory();self.addCleanup(self.temp.cleanup)
        self.root=Path(self.temp.name);self.root.chmod(0o700)
        self.source=self.root/'active.json';self.source.write_text(json.dumps(config()));self.source.chmod(0o600)
        self.target=self.root/'candidate.json'

    def test_only_inactive_candidate_changes_and_has_private_mode(self):
        original=self.source.read_bytes()
        receiver.store_candidate(self.source,self.target,TOKEN+b'\n')
        self.assertEqual(self.source.read_bytes(),original)
        value=json.loads(self.target.read_text());env=value['services'][receiver.SERVICE]['environment']
        self.assertEqual(env['AIO_CONTROLLER_SERVICE_TOKEN'],TOKEN.decode())
        self.assertEqual(env['AIO_TOKEN'],'');self.assertEqual(env['OTHER_VALUE'],'preserved')
        self.assertEqual(env['AIO_ADVERTISER_CONTROLLER_ENABLED'],'true')
        self.assertEqual(value['services']['unrelated'],config()['services']['unrelated'])
        self.assertEqual(self.target.stat().st_mode & 0o777,0o600)

    def test_repeat_replaces_only_inactive_candidate(self):
        receiver.store_candidate(self.source,self.target,TOKEN)
        receiver.store_candidate(self.source,self.target,b'b'*64)
        self.assertEqual(json.loads(self.target.read_text())['services'][receiver.SERVICE]['environment']['AIO_CONTROLLER_SERVICE_TOKEN'],'b'*64)
        self.assertEqual(json.loads(self.source.read_text()),config())

    def test_invalid_oversized_multiline_unicode_or_whitespace_are_rejected(self):
        for raw in (b'',b'a'*31,b'a'*4097,TOKEN+b'\nextra',TOKEN+b' space',b'\xff'*64):
            with self.subTest(size=len(raw)),self.assertRaises(ValueError):
                receiver.store_candidate(self.source,self.target,raw)
        self.assertFalse(self.target.exists())

    def test_lf_crlf_and_maximum_length(self):
        for suffix in (b'',b'\n',b'\r\n'):
            self.assertEqual(receiver.credential_from_stdin(TOKEN+suffix),TOKEN.decode())
        self.assertEqual(len(receiver.credential_from_stdin(b'a'*4096+b'\r\n')),4096)

    def test_changed_baseline_or_enabled_flag_fails_closed(self):
        for change in ('image','command','environment'):
            value=config()
            if change=='image':value['services'][receiver.SERVICE]['image']='different'
            elif change=='command':value['services'][receiver.SERVICE]['command']=['other']
            else:value['services'][receiver.SERVICE]['environment']['AIO_ADVERTISER_CONTROLLER_ENABLED']='true'
            original=copy.deepcopy(value)
            with self.assertRaises(ValueError):receiver.prepare_candidate(value,TOKEN.decode())
            self.assertEqual(value,original)

    def test_candidate_symlink_and_public_source_are_rejected(self):
        self.target.symlink_to(self.source)
        with self.assertRaises(ValueError):receiver.store_candidate(self.source,self.target,TOKEN)
        self.target.unlink();self.source.chmod(0o644)
        with self.assertRaises(ValueError):receiver.store_candidate(self.source,self.target,TOKEN)

    def test_public_directory_and_active_destination_are_rejected(self):
        with self.assertRaises(ValueError):receiver.store_candidate(self.source,self.source,TOKEN)
        self.root.chmod(0o755)
        with self.assertRaises(ValueError):receiver.store_candidate(self.source,self.target,TOKEN)

    def invoke(self, raw, argv=None):
        output=io.StringIO();errors=io.StringIO();stdin=type('Input',(),{'buffer':io.BytesIO(raw)})()
        with (patch.object(receiver,'__file__',str(self.root/'helper.py')),
              patch.object(receiver,'ACTIVE_CONFIG',self.source),patch.object(receiver.sys,'argv',argv or ['helper.py']),
              patch.object(receiver.sys,'stdin',stdin),patch.object(receiver.sys,'stdout',output),
              patch.object(receiver.sys,'stderr',errors),patch.object(receiver.os,'geteuid',return_value=0)):
            result=receiver.main()
        self.assertEqual(errors.getvalue(),'')
        self.assertNotIn(TOKEN.decode(),output.getvalue());self.assertNotIn(str(self.root),output.getvalue())
        return result,output.getvalue()

    def test_main_has_fixed_success_receipt_without_sensitive_details(self):
        self.assertEqual(self.invoke(TOKEN),(0,receiver.SUCCESS))

    def test_main_has_fixed_failure_without_exception_or_partial_file(self):
        self.assertEqual(self.invoke(b'invalid'),(2,receiver.FAILURE))
        self.assertEqual(self.invoke(TOKEN,['helper.py','secret-in-argv']),(2,receiver.FAILURE))
        self.assertFalse((self.root/'compose.controller.private.json').exists())


if __name__=='__main__':unittest.main()
