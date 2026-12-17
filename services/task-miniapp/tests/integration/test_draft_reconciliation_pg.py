import unittest
from uuid import uuid4

import test_postgres as fixtures
import test_multi_device as devices
from dest_miniapp.use_cases import DestinationFormattingError


class RejectingFormatter:
    async def format(self, request):
        raise DestinationFormattingError(code='mephisto_tracking_warning')


@unittest.skipUnless(fixtures.DSN, 'TEST_DATABASE_URL required')
class DraftReconciliationPostgresTests(unittest.IsolatedAsyncioTestCase):
    asyncSetUp=devices.MultiDevicePostgresTests.asyncSetUp
    asyncTearDown=devices.MultiDevicePostgresTests.asyncTearDown
    clients=devices.MultiDevicePostgresTests.devices
    login_devices=devices.MultiDevicePostgresTests.login_devices

    async def test_failed_submit_own_preservation_read_recovery_and_real_concurrent_edit(self):
        a,b=await self.clients('mephisto',RejectingFormatter())
        async with a,b:
            await self.login_devices(a,b)
            form_id=str(uuid4());form={'body':'Synthetic offer https://example.test/destination','cap':'20'}
            saved=await a.post('/api/drafts/form',json={'form_id':form_id,'expected_version':0,'form_state':form})
            self.assertEqual(saved.status_code,200,saved.text);draft=saved.json()['draft_id']
            response=await a.post(f'/api/drafts/{draft}/submit',json={'type':'destination','advertiser':{'kind':'new','name':'Synthetic'},
                'body':form['body'],'cap':20,'cap_mode':'lifetime','expected_version':1,'form_state':form},headers={'Idempotency-Key':str(uuid4())})
            self.assertEqual(response.status_code,502,response.text)
            self.assertEqual(response.json()['draft_version'],2)
            recovery=await a.get('/api/drafts/form/'+form_id)
            self.assertEqual(recovery.status_code,200,recovery.text)
            self.assertEqual(recovery.json()['version'],2);self.assertEqual(recovery.json()['form_state']['body'],form['body'])
            correction={**form,'body':'Own correction'}
            stale=await a.post('/api/drafts/form',json={'form_id':form_id,'expected_version':1,'form_state':correction})
            self.assertEqual(stale.status_code,409)
            self.assertEqual((await a.get('/api/drafts/form/'+form_id)).json()['form_state']['body'],form['body'])
            corrected=await a.post('/api/drafts/form',json={'form_id':form_id,'expected_version':recovery.json()['version'],'form_state':correction})
            self.assertEqual(corrected.status_code,200,corrected.text)
            version=corrected.json()['version']
            other={**form,'body':'Another device correction'}
            changed=await b.post('/api/drafts/form',json={'form_id':form_id,'expected_version':version,'form_state':other})
            self.assertEqual(changed.status_code,200,changed.text)
            conflict=await a.post('/api/drafts/form',json={'form_id':form_id,'expected_version':version,'form_state':correction})
            self.assertEqual(conflict.status_code,409)
            self.assertEqual((await a.get('/api/drafts/form/'+form_id)).json()['form_state']['body'],other['body'])
            async with self.db.pool.connection() as c:
                row=await(await c.execute('SELECT version,updated_at FROM ticketing.ticket_drafts WHERE draft_id=%s',(draft,))).fetchone()
                self.assertEqual((await(await c.execute('SELECT count(*) AS n FROM ticketing.tickets')).fetchone())['n'],0)
            await a.get('/api/drafts/form/'+form_id)
            async with self.db.pool.connection() as c:
                self.assertEqual(await(await c.execute('SELECT version,updated_at FROM ticketing.ticket_drafts WHERE draft_id=%s',(draft,))).fetchone(),row)
                await c.execute("SELECT ticketing.register_member('mephisto',8989453853,NULL,'Owner','admin',now())")
            for uid in [100,8989453853]:
                login=await b.post('/api/session',json={'init_data':devices.signed(uid)})
                b.headers['X-CSRF-Token']=login.json()['csrf_token']
                self.assertEqual((await b.get('/api/drafts/form/'+form_id)).status_code,404)
                foreign=await b.post('/api/drafts/form',json={'form_id':form_id,'expected_version':0,'form_state':form})
                self.assertEqual(foreign.status_code,200,foreign.text)
                self.assertNotEqual(foreign.json()['draft_id'],draft,'same UUID in another account is a separate owned form')

    async def test_submitted_form_recovery_returns_own_ticket_without_reopening_draft(self):
        a,b=await self.clients('mephisto')
        async with a,b:
            await self.login_devices(a,b)
            form_id=str(uuid4());form={'body':'Synthetic offer https://example.test/destination','cap':'20'}
            saved=await a.post('/api/drafts/form',json={'form_id':form_id,'expected_version':0,'form_state':form})
            draft=saved.json()['draft_id']
            result=await a.post(f'/api/drafts/{draft}/submit',json={'type':'destination','advertiser':{'kind':'new','name':'Synthetic'},
                'body':form['body'],'cap':20,'cap_mode':'lifetime','expected_version':1,'form_state':form},headers={'Idempotency-Key':str(uuid4())})
            self.assertEqual(result.status_code,201,result.text)
            recovered=await b.get('/api/drafts/form/'+form_id)
            self.assertEqual(recovered.status_code,200,recovered.text)
            self.assertEqual(recovered.json()['status'],'submitted')
            self.assertEqual(recovered.json()['ticket_id'],result.json()['ticket_id'])
            self.assertEqual(recovered.json()['ticket_number'],result.json()['ticket_number'])
            self.assertEqual((await b.post('/api/drafts/form',json={'form_id':form_id,'expected_version':1,'form_state':form})).status_code,404)
