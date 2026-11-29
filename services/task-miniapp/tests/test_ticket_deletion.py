import unittest
from unittest.mock import AsyncMock,patch
from uuid import uuid4

from test_api import StubMutations,make_client
from test_auth import signed_init_data
from dest_miniapp.domain import ActionForbidden
from dest_miniapp.models import Actor
from dest_miniapp.permissions import can_delete_tickets
from dest_miniapp.use_cases import DeleteTicketCommand,TicketDeletionResult,TicketDeletionBusy,TicketDeletionNumberMismatch,TicketWorkflow

OWNER=8989453853

class TicketDeletionApiTests(unittest.TestCase):
    def client(self,uid=OWNER,role='admin',profile='mephisto'):
        client,gateway=make_client(role=role,profile_key=profile)
        response=client.post('/api/session',json={'init_data':signed_init_data(user_id=uid)},headers={'Origin':'https://miniapp.example'})
        self.assertEqual(response.status_code,201)
        return client,{'X-CSRF-Token':response.json()['csrf_token'],'Idempotency-Key':str(uuid4())}

    def test_other_clients_supervisors_technicians_and_admins_cannot_delete_in_either_profile(self):
        for profile in ['kalisto','mephisto']:
            for role in ['client','supervisor','technician','admin']:
                with self.subTest(profile=profile,role=role):
                    client,headers=self.client(uid=42,role=role,profile=profile)
                    self.assertFalse(client.get('/api/me').json()['capabilities']['delete_tickets'])
                    method=AsyncMock(side_effect=AssertionError('must reject before mutation'))
                    with patch.object(StubMutations,'delete_ticket',method,create=True):
                        response=client.request('DELETE','/api/tickets/7',json={'ticket_number':7},headers=headers)
                    self.assertEqual(response.status_code,403)
                    method.assert_not_called()

    def test_owner_can_delete_with_server_profile_and_public_number_confirmation(self):
        for profile in ['kalisto','mephisto']:
            with self.subTest(profile=profile):
                client,headers=self.client(profile=profile)
                self.assertTrue(client.get('/api/me').json()['capabilities']['delete_tickets'])
                method=AsyncMock(return_value=TicketDeletionResult(901,7))
                with patch.object(StubMutations,'delete_ticket',method,create=True):
                    response=client.request('DELETE','/api/tickets/901?profile_key=other',json={'ticket_number':7},headers=headers)
                self.assertEqual(response.status_code,200,response.text)
                command=method.call_args.args[0]
                self.assertEqual((command.profile_key,command.actor.telegram_user_id,command.ticket_id,command.ticket_number),(profile,OWNER,901,7))
                self.assertEqual(response.json(),{'ticket_id':901,'ticket_number':7,'replayed':False})

    def test_csrf_and_strict_confirmation_are_required(self):
        client,headers=self.client()
        method=AsyncMock(side_effect=AssertionError('must reject before mutation'))
        with patch.object(StubMutations,'delete_ticket',method,create=True):
            self.assertEqual(client.request('DELETE','/api/tickets/7',json={'ticket_number':7},headers={'Idempotency-Key':str(uuid4())}).status_code,403)
            for body in [{},{'ticket_number':True},{'ticket_number':'7'},{'ticket_number':7,'telegram_user_id':OWNER},{'ticket_number':7,'profile_key':'kalisto'}]:
                with self.subTest(body=body):self.assertEqual(client.request('DELETE','/api/tickets/7',json=body,headers=headers).status_code,422)
        method.assert_not_called()

    def test_busy_delivery_and_stale_number_have_clear_errors(self):
        client,headers=self.client()
        for error,fragment in [(TicketDeletionBusy(),'уведомление'),(TicketDeletionNumberMismatch(),'Номер тикета')]:
            with self.subTest(error=error),patch.object(StubMutations,'delete_ticket',AsyncMock(side_effect=error),create=True):
                response=client.request('DELETE','/api/tickets/7',json={'ticket_number':7},headers=headers)
                self.assertEqual(response.status_code,409)
                self.assertIn(fragment,response.json()['detail'])

class TicketDeletionPermissionTests(unittest.IsolatedAsyncioTestCase):
    async def test_workflow_checks_owner_independently_of_http(self):
        uow=AsyncMock();workflow=TicketWorkflow(uow,advertisers=None,destination_formatter=None,idempotency_reservations=None)
        for role in ['client','supervisor','technician','admin']:
            with self.assertRaises(ActionForbidden):await workflow.delete_ticket(DeleteTicketCommand('mephisto',Actor(42,'Other',role),7,7,uuid4()))
        uow.delete_ticket.assert_not_called()
        self.assertFalse(can_delete_tickets(Actor(OWNER,'Inactive','admin',False)))
        uow.delete_ticket.return_value=TicketDeletionResult(7,7)
        self.assertEqual(await workflow.delete_ticket(DeleteTicketCommand('mephisto',Actor(OWNER,'Owner','admin'),7,7,uuid4())),TicketDeletionResult(7,7))
