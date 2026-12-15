from __future__ import annotations

from dataclasses import dataclass
from typing import Literal, Protocol

from .dto import (
    AdvertiserSummary,
    AdvertiserUrlParameters,
    ClientTicketDetail,
    Page,
    PostbackDetail,
    PostbackSummary,
    StaffTicketDetail,
    TicketSummary,
    DraftSaveInput,
    FormDraftSaveInput,
    FormDraftRecovery,
    DraftFormUpdateInput,
    TicketDraftDetail,
    TicketDraftSummary,
)
from .models import Actor, TelegramIdentity
from .creation_diagnostics import CreationSettings, InspectedDraftSummary, InspectedDraftDetail


class GatewayError(RuntimeError):
    pass


class ResourceNotFound(GatewayError):
    pass


class AccessDenied(GatewayError):
    pass


class BackendUnavailable(GatewayError):
    pass


@dataclass(frozen=True)
class TicketQuery:
    scope: Literal["mine", "team"]
    status: Literal["open", "review", "completed"] | None
    issued_to_buying: bool
    page: int
    page_size: int
    search: str = ""


@dataclass(frozen=True)
class AdvertiserQuery:
    mode: Literal["popular", "search", "page"]
    query: str | None
    page: int
    page_size: int


class MiniAppGateway(Protocol):
    """Actor-aware boundary implemented by the canonical application layer."""

    async def onboard_or_resolve(
        self, *, profile_key: str, identity: TelegramIdentity
    ) -> Actor: ...

    async def resolve_actor(
        self, *, profile_key: str, telegram_user_id: int
    ) -> Actor | None: ...

    async def list_tickets(
        self, *, profile_key: str, actor: Actor, query: TicketQuery
    ) -> Page[TicketSummary]: ...

    async def get_ticket_view(
        self, *, profile_key: str, actor: Actor, ticket_id: int
    ) -> ClientTicketDetail | StaffTicketDetail:
        """Return a visible view; absent/foreign/cross-profile all raise ResourceNotFound."""
        ...

    async def set_buying_flag(
        self,
        *,
        profile_key: str,
        actor: Actor,
        ticket_id: int,
        issued: bool,
    ) -> bool: ...

    async def list_advertisers(
        self, *, profile_key: str, actor: Actor, query: AdvertiserQuery
    ) -> Page[AdvertiserSummary]: ...

    async def get_advertiser_url_parameters(
        self, *, profile_key: str, actor: Actor, key: str
    ) -> AdvertiserUrlParameters: ...

    async def request_advertiser_refresh(
        self, *, profile_key: str, actor: Actor
    ) -> dict[str, str]: ...

    async def get_advertiser_refresh_status(
        self, *, profile_key: str, actor: Actor
    ) -> dict[str, str]: ...

    async def list_postbacks(
        self, *, profile_key: str, actor: Actor
    ) -> list[PostbackSummary]: ...

    async def get_postback(
        self, *, profile_key: str, actor: Actor, key: str
    ) -> PostbackDetail: ...

    async def inspect_drafts(self, *, profile_key: str, actor: Actor,
        profile: str | None = None, status: str | None = "draft", search: str = "",
        page: int = 1, page_size: int = 30) -> Page[InspectedDraftSummary]: ...

    async def inspect_draft(self, *, profile_key: str, actor: Actor, draft_id: int) -> InspectedDraftDetail: ...

    async def inspect_ticket_settings(self, *, profile_key: str, actor: Actor, ticket_id: int) -> CreationSettings: ...

    async def list_drafts(
        self, *, profile_key: str, actor: Actor
    ) -> list[TicketDraftSummary]: ...

    async def list_destination_comments(
        self, *, profile_key: str, actor: Actor
    ) -> list[str]: ...

    async def get_draft(
        self, *, profile_key: str, actor: Actor, draft_id: int,
        include_submitted: bool = False,
    ) -> TicketDraftDetail: ...

    async def save_draft(
        self,
        *,
        profile_key: str,
        actor: Actor,
        draft_id: int,
        payload: DraftSaveInput,
    ) -> TicketDraftDetail: ...

    async def get_form_draft(
        self, *, profile_key: str, actor: Actor, form_id: str,
    ) -> FormDraftRecovery: ...

    async def save_form_draft(
        self, *, profile_key: str, actor: Actor, payload: FormDraftSaveInput
    ) -> TicketDraftDetail: ...

    async def update_draft_form(
        self, *, profile_key: str, actor: Actor, draft_id: int,
        payload: DraftFormUpdateInput,
    ) -> TicketDraftDetail: ...

    async def cancel_draft(
        self, *, profile_key: str, actor: Actor, draft_id: int, expected_version: int
    ) -> None: ...

    async def mark_draft_submitted(
        self,
        *,
        profile_key: str,
        actor: Actor,
        draft_id: int,
        ticket_id: int,
    ) -> None: ...
