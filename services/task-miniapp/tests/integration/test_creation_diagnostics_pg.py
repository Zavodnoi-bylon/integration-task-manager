import unittest
import os
from decimal import Decimal
from uuid import uuid4

import test_postgres as fixtures
from dest_miniapp.canonical import PostgresMiniAppGateway
from dest_miniapp.dto import FormDraftSaveInput, DraftFormUpdateInput
from dest_miniapp.gateway import AccessDenied, ResourceNotFound
from dest_miniapp.models import Actor
from dest_miniapp.postgres_uow import PostgresTicketMutationUow
from dest_miniapp.postgres import PostgresIdempotencyReservations
from dest_miniapp.use_cases import TicketWorkflow, CreateTicketCommand, NewAdvertiser, MephistoNamingOptions, DraftSubmission, DestinationRequestDetails

OWNER = 8989453853


@unittest.skipUnless(fixtures.DSN, 'TEST_DATABASE_URL is required')
class CreationDiagnosticsPostgresTests(unittest.IsolatedAsyncioTestCase):
    asyncSetUp = fixtures.PostgresIntegrationTests.asyncSetUp
    asyncTearDown = fixtures.PostgresIntegrationTests.asyncTearDown

    async def test_cross_bot_read_only_diagnostics_and_immutable_snapshot(self):
        async with self.db.pool.connection() as c:
            for profile in ['kalisto', 'mephisto']:
                for uid, role in [(OWNER, 'admin'), (100, 'client'), (200, 'technician')]:
                    await c.execute("SELECT ticketing.register_member(%s,%s,NULL,'Synthetic',%s,now())", (profile, uid, role))
        owner = Actor(OWNER, 'Owner', 'admin'); author = Actor(100, 'Client', 'client')
        gateways = {profile: PostgresMiniAppGateway(self.db, profile_key=profile, profile_name=profile,
            advertiser_catalog=fixtures.EmptyCatalog(), postback_service=fixtures.EmptyPostbacks()) for profile in ['kalisto', 'mephisto']}
        created = []
        for profile, gateway in gateways.items():
            draft = await gateway.save_form_draft(profile_key=profile, actor=author,
                payload=FormDraftSaveInput(form_id=uuid4(), expected_version=0,
                    form_state={'cap': '20', 'no_rate': profile == 'mephisto', 'source_choice': 'ASO', 'body': 'Synthetic', 'multigeo_confirmed': profile == 'mephisto'}))
            created.append(draft.draft_id)
        for profile, gateway in gateways.items():
            page = await gateway.inspect_drafts(profile_key=profile, actor=owner, page_size=1)
            self.assertEqual((page.total, len(page.items), page.has_next), (2, 1, True))
            self.assertEqual(len((await gateway.inspect_drafts(profile_key=profile, actor=owner, profile='mephisto')).items), 1)
            for draft_id in created:
                detail = await gateway.inspect_draft(profile_key=profile, actor=owner, draft_id=draft_id)
                self.assertEqual(detail.owner_telegram_user_id, 100)
                self.assertEqual(detail.draft.form_state.source_choice, 'ASO')
                self.assertEqual(detail.draft.form_state.no_rate, detail.profile_key == 'mephisto')
                with self.assertRaises(ResourceNotFound):
                    await gateway.update_draft_form(profile_key=profile, actor=owner, draft_id=draft_id,
                        payload=DraftFormUpdateInput(expected_version=1, form_state={'body': 'Must not overwrite'}))
            for actor in [Actor(200, 'Tech', 'technician'), Actor(101, 'Other admin', 'admin'), Actor(OWNER, 'Revoked', 'admin', active=False)]:
                with self.assertRaises(AccessDenied):
                    await gateway.inspect_drafts(profile_key=profile, actor=actor)
                with self.assertRaises(AccessDenied):
                    await gateway.inspect_draft(profile_key=profile, actor=actor, draft_id=created[0])
        # Search strings stay data (SQL injection produces no match).
        self.assertEqual((await gateways['kalisto'].inspect_drafts(profile_key='kalisto', actor=owner, search="' OR true --")).total, 0)
        # Future tickets persist settings atomically even without a form draft.
        workflow = TicketWorkflow(PostgresTicketMutationUow(self.db, technical_actor_telegram_id=200),
            advertisers=fixtures.Catalog(), destination_formatter=fixtures.Formatter(),
            idempotency_reservations=PostgresIdempotencyReservations(self.db, poll_seconds=.01))
        result = await workflow.create_ticket(CreateTicketCommand('kalisto', author, uuid4(), 'general', 'Synthetic ordinary task'))
        settings = await gateways['kalisto'].inspect_ticket_settings(profile_key='kalisto', actor=owner, ticket_id=result.ticket_id)
        self.assertEqual(settings.source, 'creation_snapshot')
        with self.assertRaises(ResourceNotFound):
            await gateways['mephisto'].inspect_ticket_settings(profile_key='mephisto', actor=owner, ticket_id=result.ticket_id)
        with self.assertRaises(AccessDenied):
            await gateways['kalisto'].inspect_ticket_settings(profile_key='kalisto', actor=author, ticket_id=result.ticket_id)
        workflow = TicketWorkflow(PostgresTicketMutationUow(self.db, technical_actor_telegram_id=200),
            advertisers=fixtures.Catalog(), destination_formatter=fixtures.MephistoFormatter(),
            idempotency_reservations=PostgresIdempotencyReservations(self.db, poll_seconds=.01))
        native = os.getenv('DIAGNOSTICS_NATIVE_PROFILE', 'mephisto')
        selected = ({'mephisto_naming': MephistoNamingOptions('ASO', 'Crash', True, True, no_rate=True, multigeo=True)}
            if native == 'mephisto' else {'details': DestinationRequestDetails('Synthetic | Test | FB | BR | Slots | 18 USD',
                'Test', 'own', 'Slots', 'BR', Decimal('18'), 'USD', 'https://example.test/landing')})
        draft_id = created[1] if native == 'mephisto' else created[0]
        result = await workflow.create_ticket(CreateTicketCommand(native, author, uuid4(), 'destination',
            'Synthetic offer', advertiser=NewAdvertiser('new', 'Synthetic advertiser'), cap=20, cap_mode='lifetime',
            **selected, source_draft=DraftSubmission(draft_id, 'Synthetic offer', '', 1)))
        settings = await gateways[native].inspect_ticket_settings(profile_key=native, actor=owner, ticket_id=result.ticket_id)
        if native == 'mephisto':
            self.assertEqual(settings.values['mephisto_naming'], {'source': 'ASO', 'approach': 'Crash',
                'source_override': True, 'approach_override': True, 'no_rate': True, 'multigeo': True})
        else:
            self.assertEqual(settings.values['details']['rate'], '18')
        self.assertEqual(settings.values['form']['cap'], '20')
        self.assertEqual(settings.values['form']['multigeo_confirmed'], native == 'mephisto')
        page = await gateways['kalisto'].inspect_drafts(profile_key='kalisto', actor=owner,
                                                      status='submitted', search='#'+str(result.ticket_number))
        self.assertEqual((page.total, page.items[0].draft_id), (1, draft_id))
        detail = await gateways['kalisto'].inspect_draft(profile_key='kalisto', actor=owner, draft_id=draft_id)
        self.assertEqual(detail.status, 'submitted')
        if native == 'mephisto': self.assertTrue(detail.draft.mephisto_naming.no_rate)
