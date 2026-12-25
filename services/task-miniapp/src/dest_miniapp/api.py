from __future__ import annotations

import hashlib
import hmac

from .dto import CompleteInput
from .offer_builder import OfferInput, OfferIssue, Plan, PlanCheck, Revision, check_preview, preview_offer
import logging
import re
from dataclasses import asdict, dataclass
from datetime import date
from pathlib import Path
from typing import Annotated, Any, Literal
from uuid import NAMESPACE_URL, UUID, uuid5

from fastapi import (
    Cookie,
    Depends,
    FastAPI,
    Header,
    HTTPException,
    Query,
    Request,
    Response,
)
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import HTMLResponse
from fastapi.staticfiles import StaticFiles
from psycopg.errors import InsufficientPrivilege
from pydantic import BaseModel, ConfigDict, Field, TypeAdapter, ValidationError

from .analytics_compact import (
    CompactAnalyticsClient,
    CompactAnalyticsError,
    HttpCompactAnalyticsClient,
)
from .analytics_handoff import issue_analytics_handoff, issue_analytics_token
from .auth import InitDataError, verify_init_data
from .domain import (
    ActionForbidden,
    InvalidTransition,
    ReasonRequired,
    TicketHidden,
    WorkflowAction,
)
from .dto import (
    AdvertiserRefreshStatus,
    AdvertiserSummary,
    AdvertiserUrlParameters,
    AnalyticsCompactDestinationsOutput,
    AnalyticsCompactSummaryOutput,
    BuyingFlagInput,
    BuyingFlagResponse,
    ClientTicketDetail,
    CreateTicketInput,
    DestinationDraftSubmitInput,
    DestinationTicketCreate,
    DraftFormUpdateInput,
    DraftMutationResponse,
    DraftSaveInput,
    DraftSubmitInput,
    DraftVersionInput,
    EmptyInput,
    FormDraftSaveInput,
    FormDraftRecovery,
    HelpContent,
    MessageInput,
    MutationResponse,
    Page,
    PostbackDetail,
    PostbackSummary,
    ReasonInput,
    StaffTicketDetail,
    TicketDeleteInput,
    TicketDeleteResponse,
    TicketDraftDetail,
    TicketDraftSummary,
    TicketSummary,
)
from .gateway import (
    AccessDenied,
    AdvertiserQuery,
    BackendUnavailable,
    MiniAppGateway,
    ResourceNotFound,
    TicketQuery,
)
from .landings import LandingInputError, parse_landings
from .models import Actor
from .permissions import can_delete_tickets, can_inspect_drafts
from .creation_diagnostics import CreationSettings, InspectedDraftSummary, InspectedDraftDetail, explicit_rate_candidates, explicit_geo_candidates
from .sessions import SessionRecord, SessionStore, csrf_matches
from .settings import Settings
from .use_cases import (
    AddMessageCommand,
    CatalogAdvertiser,
    CreateTicketCommand,
    DeleteTicketCommand,
    DestinationFormattingError,
    DestinationRequestDetails,
    DraftConflict,
    DraftSubmission,
    IdempotencyConflict,
    MephistoNamingOptions,
    NewAdvertiser,
    TicketDeletionBusy,
    TicketDeletionNumberMismatch,
    TicketMutationService,
    TransitionCommand,
)


class SessionRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    init_data: str = Field(min_length=1, max_length=16_384)


class SessionRestoreRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    init_data: str = Field(default="", max_length=16_384)


@dataclass(frozen=True)
class Authenticated:
    actor: Actor
    session: SessionRecord


def create_app(
    *,
    settings: Settings,
    gateway: MiniAppGateway,
    sessions: SessionStore,
    mutations: TicketMutationService,
    compact_analytics: CompactAnalyticsClient | None = None,
    help_directory: Path | None = None,
    lifespan: Any = None,
    offer_builder: tuple | None = None,
) -> FastAPI:
    app = FastAPI(
        title="Destination Mini App API",
        docs_url=None,
        redoc_url=None,
        lifespan=lifespan,
    )
    web_root = Path(__file__).with_name("web")
    offers_enabled = offer_builder is not None and settings.profile_key == "mephisto"
    index_html = _versioned_index(web_root, settings.miniapp_path_prefix, offers_enabled=offers_enabled)
    help_root = help_directory or web_root / "help"
    compact_client = compact_analytics
    if compact_client is None and settings.analytics_compact_base_url:
        compact_client = HttpCompactAnalyticsClient(
            settings.analytics_compact_base_url
        )
    app.mount("/assets", StaticFiles(directory=web_root / "assets"), name="assets")
    app.add_middleware(
        CORSMiddleware,
        allow_origins=[settings.allowed_origin],
        allow_credentials=True,
        allow_methods=["GET", "POST", "DELETE", "OPTIONS"],
        allow_headers=["Content-Type", "X-CSRF-Token", "Idempotency-Key"],
    )

    @app.middleware("http")
    async def security_headers(request: Request, call_next):  # type: ignore[no-untyped-def]
        response = await call_next(request)
        response.headers["Cache-Control"] = "no-store"
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["Referrer-Policy"] = "no-referrer"
        response.headers["Content-Security-Policy"] = (
            "default-src 'none'; script-src 'self' https://telegram.org; "
            "style-src 'self'; img-src 'self' data:; connect-src 'self'; "
            "frame-ancestors 'none'"
        )
        return response

    @app.get("/", include_in_schema=False)
    async def miniapp_index():
        return HTMLResponse(index_html)

    async def authenticated(
        request: Request,
        session_id: str | None = Cookie(default=None, alias=settings.session_cookie_name),
    ) -> Authenticated:
        if not session_id:
            raise HTTPException(status_code=401, detail="authentication required")
        record = await sessions.get(session_id)
        if record is None or record.profile_key != settings.profile_key:
            raise HTTPException(status_code=401, detail="session expired")
        actor = await gateway.resolve_actor(
            profile_key=settings.profile_key,
            telegram_user_id=record.telegram_user_id,
        )
        if actor is None or not actor.active:
            await sessions.invalidate(session_id)
            raise HTTPException(status_code=403, detail="membership inactive")
        if actor.is_buyer(settings.profile_key) and not (
            request.url.path in {"/api/me", "/api/session", "/api/session/restore", "/api/help", "/api/tickets"}
            or request.url.path.startswith("/api/tickets/")
        ):
            raise AccessDenied("buyers have only ordinary tickets")
        return Authenticated(actor=actor, session=record)

    @app.exception_handler(OfferIssue)
    async def offer_problem(_request: Request, exc: OfferIssue):
        return _error_response(422, str(exc), code="offer_problem")

    if offers_enabled:
        from .offer_revisions import edit_offer, read_versions

        @app.post("/api/offers/preview")
        async def preview(payload: OfferInput, auth: Authenticated = Depends(authenticated),
                          csrf_token: str | None = Header(default=None, alias="X-CSRF-Token")):
            _require_csrf(auth, csrf_token)
            if auth.actor.is_buyer(settings.profile_key):
                raise AccessDenied("buyers cannot parse offers")
            return await preview_offer(payload, offer_builder[0], offer_builder[1])

        @app.post("/api/offers/check")
        async def check_offer(payload: PlanCheck, auth: Authenticated = Depends(authenticated),
                              csrf_token: str | None = Header(default=None, alias="X-CSRF-Token")):
            _require_csrf(auth, csrf_token)
            if auth.actor.is_buyer(settings.profile_key):
                raise AccessDenied("buyers cannot parse offers")
            return await check_preview(payload, offer_builder[0])

        @app.get("/api/tickets/{ticket_id}/versions")
        async def versions(ticket_id: int, auth: Authenticated = Depends(authenticated)):
            await gateway.get_ticket_view(profile_key=settings.profile_key,actor=auth.actor,ticket_id=ticket_id)
            return await read_versions(offer_builder[2], ticket_id, auth.actor)

        @app.post("/api/tickets/{ticket_id}/revisions")
        async def revise(ticket_id: int, payload: Revision, auth: Authenticated = Depends(authenticated),
                         csrf_token: str | None = Header(default=None, alias="X-CSRF-Token"),
                         idempotency_key: UUID = Header(alias="Idempotency-Key")):
            _require_csrf(auth, csrf_token)
            if auth.actor.is_buyer(settings.profile_key):
                raise AccessDenied("buyers cannot edit offers")
            return await edit_offer(offer_builder[2],offer_builder[0],ticket_id,auth.actor,payload,idempotency_key)

    @app.exception_handler(RateConfirmationRequired)
    async def rate_confirmation_handler(_request: Request, exc: RateConfirmationRequired):
        return _error_response(422, 'В оффере указана ставка, но выбрано «Без ставки». Подтвердите выбор.',
                               code="rate_confirmation_required", rate_candidates=exc.candidates)

    @app.exception_handler(GeoConfirmationRequired)
    async def geo_confirmation_handler(_request: Request, exc: GeoConfirmationRequired):
        return _error_response(422, 'В оффере указано GEO, но выбрано «Мультигео». Подтвердите выбор.',
                               code="multigeo_confirmation_required", geo_candidates=exc.candidates)

    @app.exception_handler(ResourceNotFound)
    async def not_found_handler(_request: Request, _exc: ResourceNotFound):
        return _error_response(404, "resource not found")

    @app.exception_handler(AccessDenied)
    async def access_denied_handler(_request: Request, _exc: AccessDenied):
        return _error_response(403, "operation forbidden")

    @app.exception_handler(DraftConflict)
    async def draft_conflict_handler(_request: Request, _exc: DraftConflict):
        return _error_response(409, "Сохранённая версия черновика отличается от серверной. Ваш текст остался в форме. Загрузите актуальную версию перед сохранением или отправкой.", code="draft_conflict", **({"draft_id": _exc.draft_id} if getattr(_exc, "draft_id", None) is not None else {}))

    @app.exception_handler(TicketDeletionBusy)
    async def deletion_busy_handler(_request: Request, _exc: TicketDeletionBusy):
        return _error_response(409, "По тикету сейчас выполняется операция или отправляется уведомление. Повторите удаление через несколько секунд.")

    @app.exception_handler(TicketDeletionNumberMismatch)
    async def deletion_number_handler(_request: Request, _exc: TicketDeletionNumberMismatch):
        return _error_response(409, "Номер тикета не совпал. Обновите карточку перед удалением.")

    @app.exception_handler(DestinationFormattingError)
    async def destination_failed_handler(_request: Request, exc: DestinationFormattingError):
        fields = tuple(dict.fromkeys(f for f in exc.fields if f in {"GEO", "ставка", "валюта", "ссылка на лендинг"}))
        if fields:
            status, code = 422, "missing_offer_fields"
            detail = "Не удалось определить данные оффера:\n" + "\n".join("• " + field for field in fields) + "\n\nДополните эти данные в тексте оффера и отправьте снова. Тикет не создан."
        elif exc.code == "openrouter_unavailable":
            status, code = 503, "processing_unavailable"
            detail = "Сервис обработки сейчас недоступен. Тикет не создан. Данные остались в форме. Повторите отправку позже; исправлять поля оффера не требуется."
        elif exc.code in {"missing_external_id_policy", "invalid_external_id_policy", "missing_placeholder_mapping", "destination_not_configured", "openrouter_rejected"}:
            status, code = 503, "processing_configuration"
            detail = "Не настроена обработка оффера или параметров рекламодателя. Тикет не создан. Данные остались в форме. Обратитесь к технарю."
        elif exc.code in {"destination_query_changed", "destination_base_changed", "unresolved_placeholder", "unresolved_external_id", "invalid_destination_url", "malformed_aio_macro", "destination_result_count_mismatch", "mephisto_tracking_warning"}:
            status, code = 502, "link_processing_failed"
            detail = "Не удалось безопасно обработать ссылку: результат не прошёл проверку трекинга. Тикет не создан. Данные остались в форме. Передайте оффер технарю для проверки ссылки."
        else:
            status, code = 502, "processing_result_invalid"
            detail = "Сервис обработки вернул некорректный результат. Тикет не создан. Данные остались в форме. Передайте ошибку технарю."
        # Only fixed categories and field names: never log the offer, URL, token or raw exception.
        logging.getLogger(__name__).warning("destination_rejected profile=%s category=%s reason_code=%s missing_fields=%s", settings.profile_key, code, exc.code if re.fullmatch(r"[a-z_]{1,64}", exc.code) else "unknown", ",".join(fields) or "none")
        return _error_response(status, detail, code=code, missing_fields=list(fields), **({"draft_version": exc.draft_version} if getattr(exc,"draft_version",None) is not None else {}))

    @app.exception_handler(LandingInputError)
    async def landing_input_handler(_request: Request, exc: LandingInputError):
        return _error_response(422, f"{exc} Тикет не создан. Данные остались в форме.", code="invalid_landing_input")

    @app.exception_handler(InsufficientPrivilege)
    async def registration_denied_handler(_request: Request, exc: InsufficientPrivilege):
        # The database gate also covers old clients and concurrent registration.
        # Do not expose PostgreSQL diagnostics or turn an authorization denial
        # into a retryable 500 error.
        reason = exc.diag.message_primary or str(exc)
        if reason in {"profile_approval_required", "self_registration_disabled"}:
            return _error_response(403, "access not approved")
        return _error_response(503, "backend temporarily unavailable")

    @app.exception_handler(ActionForbidden)
    async def action_forbidden_handler(_request: Request, _exc: ActionForbidden):
        return _error_response(403, "operation forbidden")

    @app.exception_handler(TicketHidden)
    async def ticket_hidden_handler(_request: Request, _exc: TicketHidden):
        return _error_response(404, "resource not found")

    @app.exception_handler(InvalidTransition)
    @app.exception_handler(IdempotencyConflict)
    async def conflict_handler(_request: Request, _exc: Exception):
        return _error_response(409, "state or idempotency conflict")

    @app.exception_handler(ReasonRequired)
    async def reason_required_handler(_request: Request, _exc: ReasonRequired):
        return _error_response(422, "public reason is required")

    @app.exception_handler(BackendUnavailable)
    async def unavailable_handler(_request: Request, _exc: BackendUnavailable):
        return _error_response(503, "backend temporarily unavailable")

    @app.post("/api/session", status_code=201)
    async def create_session(payload: SessionRequest, request: Request, response: Response,
                             session_id: str | None = Cookie(default=None, alias=settings.session_cookie_name)):
        if request.headers.get("origin") != settings.allowed_origin:
            raise HTTPException(status_code=403, detail="origin forbidden")
        try:
            verified = verify_init_data(
                payload.init_data,
                bot_token=settings.bot_token,
                max_age_seconds=settings.init_data_max_age_seconds,
            )
        except (InitDataError, ValueError):
            raise HTTPException(status_code=401, detail="invalid initData") from None
        actor = await gateway.onboard_or_resolve(
            profile_key=settings.profile_key, identity=verified.identity
        )
        if not actor.active:
            raise HTTPException(status_code=403, detail="membership inactive")
        if session_id:
            current = await sessions.get(session_id)
            if current and current.profile_key == settings.profile_key and current.telegram_user_id == actor.telegram_user_id:
                issued = await sessions.restore(session_id, profile_key=settings.profile_key)
                if issued:
                    return {"role":actor.role,"profile":{"key":settings.profile_key,"name":settings.profile_name},"csrf_token":issued.csrf_token,"session_context":_session_context(settings,actor)}
        issued = await sessions.rotate(
            telegram_user_id=actor.telegram_user_id,
            profile_key=settings.profile_key,
            ttl_seconds=settings.session_ttl_seconds,
        )
        response.set_cookie(
            key=settings.session_cookie_name,
            value=issued.session_id,
            max_age=settings.session_ttl_seconds,
            httponly=True,
            secure=True,
            samesite="lax",
            path=settings.miniapp_path_prefix or "/",
        )
        return {
            "role": actor.role,
            "profile": {"key": settings.profile_key, "name": settings.profile_name},
            "csrf_token": issued.csrf_token,
            "session_context": _session_context(settings, actor),
        }

    @app.post("/api/session/restore")
    async def restore_session(payload: SessionRestoreRequest, request: Request,
                              auth: Authenticated = Depends(authenticated),
                              session_id: str | None = Cookie(default=None, alias=settings.session_cookie_name)):
        if request.headers.get("origin") != settings.allowed_origin:
            raise HTTPException(status_code=403, detail="origin forbidden")
        if payload.init_data:
            try:
                verified = verify_init_data(
                    payload.init_data, bot_token=settings.bot_token,
                    max_age_seconds=None,
                )
            except (InitDataError, ValueError):
                raise HTTPException(status_code=401, detail="invalid initData") from None
            if verified.identity.telegram_user_id != auth.actor.telegram_user_id:
                raise HTTPException(status_code=401, detail="session identity mismatch")
        assert session_id is not None
        issued = await sessions.restore(session_id, profile_key=settings.profile_key)
        if issued is None:
            raise HTTPException(status_code=401, detail="session expired")
        return {"role":auth.actor.role,"profile":{"key":settings.profile_key,"name":settings.profile_name},"csrf_token":issued.csrf_token,"session_context":_session_context(settings,auth.actor)}

    @app.delete("/api/session", status_code=204)
    async def delete_session(
        response: Response,
        auth: Authenticated = Depends(authenticated),
        session_id: str | None = Cookie(default=None, alias=settings.session_cookie_name),
        csrf_token: str | None = Header(default=None, alias="X-CSRF-Token"),
    ) -> None:
        if not csrf_matches(auth.session, csrf_token):
            raise HTTPException(status_code=403, detail="invalid CSRF token")
        assert session_id is not None
        await sessions.invalidate(session_id)
        response.delete_cookie(
            key=settings.session_cookie_name,
            path=settings.miniapp_path_prefix or "/",
            secure=True,
            httponly=True,
            samesite="lax",
        )

    @app.get("/api/me")
    async def me(auth: Authenticated = Depends(authenticated)):
        actor = auth.actor
        return {
            "display_name": actor.display_name,
            "session_context": _session_context(settings, actor),
            "role": actor.role,
            "profile": {"key": settings.profile_key, "name": settings.profile_name},
            "links": {
                "analytics": settings.analytics_url,
            } if (
                settings.analytics_url
                and not actor.is_buyer(settings.profile_key)
                and actor.telegram_user_id in settings.analytics_allowed_user_ids
            ) else {},
            "capabilities": {
                **({"offer_builder": True} if offers_enabled and not actor.is_buyer(settings.profile_key) else {}),
                "delete_tickets": can_delete_tickets(actor),
                "inspect_drafts": can_inspect_drafts(actor),
                "analytics_compact": (
                    settings.analytics_compact_enabled
                    and not actor.is_buyer(settings.profile_key)
                    and compact_client is not None
                    and actor.telegram_user_id in settings.analytics_allowed_user_ids
                ),
                "team_queue": actor.is_staff or actor.is_supervisor,
                "create_destination": not actor.is_buyer(settings.profile_key),
                "offer_drafts": not actor.is_buyer(settings.profile_key),
                "tools": not actor.is_buyer(settings.profile_key),
                "buying_flag": (
                    settings.profile_key == "kalisto" and actor.is_supervisor
                ),
                "internal_history": actor.is_staff,
                "technical_actions": actor.is_staff,
                "submit_review": actor.is_staff,
                "complete_destination": actor.is_staff,
            },
        }

    @app.post("/api/analytics/handoff")
    async def analytics_handoff(
        _payload: EmptyInput,
        auth: Authenticated = Depends(authenticated),
        csrf_token: str | None = Header(default=None, alias="X-CSRF-Token"),
    ):
        _require_csrf(auth, csrf_token)
        if not settings.analytics_url:
            raise HTTPException(status_code=404, detail="resource not found")
        if auth.actor.telegram_user_id not in settings.analytics_allowed_user_ids:
            raise HTTPException(status_code=403, detail="operation forbidden")
        handoff = issue_analytics_handoff(settings, auth.actor)
        return {"url": handoff.url, "expires_at": handoff.expires_at}

    @app.get(
        "/api/analytics/compact/summary",
        response_model=AnalyticsCompactSummaryOutput,
    )
    async def analytics_compact_summary(
        date_from: Annotated[date, Query(alias="from")],
        date_to: Annotated[date, Query(alias="to")],
        advertisers: Annotated[list[str] | None, Query()] = None,
        auth: Authenticated = Depends(authenticated),
    ) -> AnalyticsCompactSummaryOutput:
        client = _require_compact_analytics(settings, compact_client, auth)
        params = _compact_period_params(date_from, date_to, advertisers)
        issued = issue_analytics_token(settings, auth.actor)
        try:
            return await client.summary(token=issued.token, params=params)
        except CompactAnalyticsError as exc:
            raise HTTPException(
                status_code=exc.status_code, detail=exc.detail
            ) from None

    @app.get(
        "/api/analytics/compact/destinations",
        response_model=AnalyticsCompactDestinationsOutput,
    )
    async def analytics_compact_destinations(
        date_from: Annotated[date, Query(alias="from")],
        date_to: Annotated[date, Query(alias="to")],
        advertisers: Annotated[list[str] | None, Query()] = None,
        status: Literal["all", "launched", "not_launched", "with_ftd"] = "all",
        sort: Literal["created_at", "reg_sum", "ftd_sum"] = "created_at",
        direction: Literal["asc", "desc"] = "desc",
        page: Annotated[int, Query(ge=1)] = 1,
        page_size: Annotated[int, Query(ge=1, le=100)] = 50,
        auth: Authenticated = Depends(authenticated),
    ) -> AnalyticsCompactDestinationsOutput:
        client = _require_compact_analytics(settings, compact_client, auth)
        params = _compact_period_params(date_from, date_to, advertisers)
        params.extend(
            (
                ("status", status),
                ("sort", sort),
                ("direction", direction),
                ("page", str(page)),
                ("page_size", str(page_size)),
            )
        )
        issued = issue_analytics_token(settings, auth.actor)
        try:
            return await client.destinations(token=issued.token, params=params)
        except CompactAnalyticsError as exc:
            raise HTTPException(
                status_code=exc.status_code, detail=exc.detail
            ) from None

    @app.get("/api/tickets")
    async def tickets(
        auth: Authenticated = Depends(authenticated),
        scope: Annotated[str, Query(pattern="^(mine|team)$")] = "mine",
        status: Annotated[str | None, Query(pattern="^(open|review|completed)$")] = None,
        issued_to_buying: bool = False,
        page: Annotated[int, Query(ge=1)] = 1,
        page_size: Annotated[int, Query(ge=1, le=100)] = 20,
        search: Annotated[str, Query(max_length=200)] = "",
    ):
        if scope == "team" and not (
            auth.actor.is_staff or auth.actor.is_supervisor
        ):
            raise HTTPException(status_code=403, detail="team scope forbidden")
        if issued_to_buying and not (
            settings.profile_key == "kalisto" and auth.actor.is_supervisor
        ):
            raise HTTPException(status_code=403, detail="operation forbidden")
        result = await gateway.list_tickets(
            profile_key=settings.profile_key,
            actor=auth.actor,
            query=TicketQuery(
                scope=scope,
                status=status,
                issued_to_buying=issued_to_buying,
                search=search.strip(),
                page=page,
                page_size=page_size,
            ),  # type: ignore[arg-type]
        )
        return _validate_output(Page[TicketSummary], result)

    @app.get("/api/owner/drafts")
    async def owner_drafts(
        auth: Authenticated = Depends(authenticated),
        profile: Literal["kalisto", "mephisto"] | None = None,
        status: Literal["draft", "submitted"] | None = "draft",
        search: str = Query(default="", max_length=128),
        page: int = Query(default=1, ge=1), page_size: int = Query(default=30, ge=1, le=100),
    ):
        if not can_inspect_drafts(auth.actor):
            raise AccessDenied
        result = await gateway.inspect_drafts(profile_key=settings.profile_key, actor=auth.actor,
            profile=profile, status=status, search=search, page=page, page_size=page_size)
        return _validate_output(Page[InspectedDraftSummary], result)

    @app.get("/api/owner/drafts/{draft_id}")
    async def owner_draft(draft_id: int, auth: Authenticated = Depends(authenticated)):
        if not can_inspect_drafts(auth.actor):
            raise AccessDenied
        if draft_id <= 0:
            raise ResourceNotFound
        result = await gateway.inspect_draft(profile_key=settings.profile_key, actor=auth.actor, draft_id=draft_id)
        return _validate_output(InspectedDraftDetail, result)

    @app.get("/api/tickets/{ticket_id}/creation-settings")
    async def ticket_creation_settings(ticket_id: int, auth: Authenticated = Depends(authenticated)):
        if not can_inspect_drafts(auth.actor):
            raise AccessDenied
        if ticket_id <= 0:
            raise ResourceNotFound
        result = await gateway.inspect_ticket_settings(profile_key=settings.profile_key, actor=auth.actor, ticket_id=ticket_id)
        return _validate_output(CreationSettings, result)

    @app.get("/api/drafts")
    async def drafts(auth: Authenticated = Depends(authenticated)):
        result = await gateway.list_drafts(
            profile_key=settings.profile_key, actor=auth.actor
        )
        return _validate_output(TypeAdapter(list[TicketDraftSummary]), result)

    @app.get("/api/destination-comments")
    async def destination_comments(auth: Authenticated = Depends(authenticated)):
        result = await gateway.list_destination_comments(
            profile_key=settings.profile_key, actor=auth.actor
        )
        return _validate_output(TypeAdapter(list[str]), result)

    @app.get("/api/drafts/form/{form_id}")
    async def recover_form_draft(
        form_id: UUID, auth: Authenticated = Depends(authenticated),
    ):
        if auth.actor.is_buyer(settings.profile_key):
            raise AccessDenied("buyers cannot read Destination drafts")
        result = await gateway.get_form_draft(
            profile_key=settings.profile_key, actor=auth.actor, form_id=str(form_id),
        )
        return _validate_output(FormDraftRecovery, result)

    @app.post("/api/drafts/form")
    async def save_form_draft(
        payload: FormDraftSaveInput,
        auth: Authenticated = Depends(authenticated),
        csrf_token: str | None = Header(default=None, alias="X-CSRF-Token"),
    ):
        _require_csrf(auth, csrf_token)
        if auth.actor.is_buyer(settings.profile_key):
            raise AccessDenied("buyers cannot create Destination drafts")
        result = await gateway.save_form_draft(
            profile_key=settings.profile_key, actor=auth.actor, payload=payload,
        )
        return _validate_output(TicketDraftDetail, result)

    @app.get("/api/drafts/{draft_id}")
    async def draft(
        draft_id: int, auth: Authenticated = Depends(authenticated)
    ):
        if draft_id <= 0:
            raise ResourceNotFound
        result = await gateway.get_draft(
            profile_key=settings.profile_key,
            actor=auth.actor,
            draft_id=draft_id,
        )
        return _validate_output(TicketDraftDetail, result)

    @app.post("/api/drafts/{draft_id}/form")
    async def update_draft_form(
        draft_id: int, payload: DraftFormUpdateInput,
        auth: Authenticated = Depends(authenticated),
        csrf_token: str | None = Header(default=None, alias="X-CSRF-Token"),
    ):
        if draft_id <= 0:
            raise ResourceNotFound
        _require_csrf(auth, csrf_token)
        _require_draft_version(payload)
        result = await gateway.update_draft_form(
            profile_key=settings.profile_key, actor=auth.actor,
            draft_id=draft_id, payload=payload,
        )
        return _validate_output(TicketDraftDetail, result)

    @app.post("/api/drafts/{draft_id}/save")
    async def save_draft(
        draft_id: int,
        payload: DraftSaveInput,
        auth: Authenticated = Depends(authenticated),
        csrf_token: str | None = Header(default=None, alias="X-CSRF-Token"),
    ):
        if draft_id <= 0:
            raise ResourceNotFound
        _require_csrf(auth, csrf_token)
        _validate_draft_shape(settings.profile_key, payload)
        _require_draft_version(payload)
        result = await gateway.save_draft(
            profile_key=settings.profile_key,
            actor=auth.actor,
            draft_id=draft_id,
            payload=payload,
        )
        return _validate_output(TicketDraftDetail, result)

    @app.delete("/api/drafts/{draft_id}", status_code=204)
    async def cancel_draft(
        draft_id: int,
        payload: DraftVersionInput,
        auth: Authenticated = Depends(authenticated),
        csrf_token: str | None = Header(default=None, alias="X-CSRF-Token"),
    ) -> Response:
        if draft_id <= 0:
            raise ResourceNotFound
        _require_csrf(auth, csrf_token)
        _require_draft_version(payload)
        await gateway.cancel_draft(
            profile_key=settings.profile_key,
            actor=auth.actor,
            draft_id=draft_id,
            expected_version=payload.expected_version,
        )
        return Response(status_code=204)

    @app.post("/api/drafts/{draft_id}/submit", status_code=201)
    async def submit_draft(
        draft_id: int,
        payload: DraftSubmitInput,
        auth: Authenticated = Depends(authenticated),
        csrf_token: str | None = Header(default=None, alias="X-CSRF-Token"),
    ):
        if draft_id <= 0:
            raise ResourceNotFound
        _require_csrf(auth, csrf_token)
        if auth.actor.is_buyer(settings.profile_key) and payload.type != "general":
            raise AccessDenied("buyers can create only general tickets")
        if isinstance(payload, DestinationDraftSubmitInput) and payload.offer_plan is not None:
            if not offers_enabled or not payload.mephisto_naming:
                raise AccessDenied("offer plans unavailable")
            try:
                Plan.model_validate(payload.offer_plan)
            except ValueError:
                raise OfferIssue("Проверьте строки предпросмотра, поля и номера лендингов.") from None
        _validate_destination_submission(settings.profile_key, payload)
        _require_draft_version(payload)
        current = await gateway.get_draft(
            profile_key=settings.profile_key,
            actor=auth.actor,
            draft_id=draft_id,
            include_submitted=True,
        )
        current = _validate_output(TicketDraftDetail, current)
        if current.status != "submitted" and current.version != payload.expected_version:
            raise DraftConflict
        save_payload = DraftSaveInput(
            form_state=payload.form_state if isinstance(payload, DestinationDraftSubmitInput) else None,
            expected_version=payload.expected_version,
            type=payload.type,
            mephisto_naming=(payload.mephisto_naming.model_dump() if isinstance(payload, DestinationDraftSubmitInput) and payload.mephisto_naming is not None else None),
            advertiser=(
                payload.advertiser
                if isinstance(payload, DestinationDraftSubmitInput)
                else None
            ),
            cap=(
                payload.cap if isinstance(payload, DestinationDraftSubmitInput) else None
            ),
            cap_mode=(
                payload.cap_mode
                if isinstance(payload, DestinationDraftSubmitInput)
                else None
            ),
            body=payload.body,
            client_comment=payload.client_comment,
            important_comment=(
                payload.important_comment
                if isinstance(payload, DestinationDraftSubmitInput)
                else ""
            ),
            details=(
                payload.details.model_dump()
                if isinstance(payload, DestinationDraftSubmitInput)
                and payload.details is not None
                else None
            ),
        )
        _validate_draft_shape(settings.profile_key, save_payload)
        source_body = save_payload.body
        if save_payload.client_comment:
            source_body = f"{save_payload.client_comment}\n\n{source_body}"
        advertiser = None
        cap = None
        cap_mode = None
        if isinstance(payload, DestinationDraftSubmitInput):
            advertiser = (
                CatalogAdvertiser("catalog", payload.advertiser.key)
                if payload.advertiser.kind == "catalog"
                else NewAdvertiser("new", payload.advertiser.name)
            )
            cap = payload.cap
            cap_mode = payload.cap_mode
        async def create_or_preserve(command: CreateTicketCommand):
            try:
                return await mutations.create_ticket(command)
            except DestinationFormattingError as exc:
                try:
                    saved = await gateway.save_draft(profile_key=settings.profile_key, actor=auth.actor,
                                                     draft_id=draft_id, payload=save_payload)
                    exc.draft_version = saved.version if hasattr(saved,"version") else saved["version"]
                except ResourceNotFound:
                    pass  # A different successful submission must not be overwritten.
                raise

        result = await create_or_preserve(
            CreateTicketCommand(
                profile_key=settings.profile_key,
                actor=auth.actor,
                idempotency_key=uuid5(
                    NAMESPACE_URL,
                    f"ticket-draft:{settings.profile_key}:{draft_id}",
                ),
                ticket_type=payload.type,
                body=source_body,
                advertiser=advertiser,
                cap=cap,
                cap_mode=cap_mode,
                details=(
                    _command_details(payload.details)
                    if isinstance(payload, DestinationDraftSubmitInput)
                    else None
                ),
                important_comment=(
                    save_payload.important_comment
                    if isinstance(payload, DestinationDraftSubmitInput)
                    else None
                ),
                offer_plan=payload.offer_plan if isinstance(payload, DestinationDraftSubmitInput) else None,
                source_draft=DraftSubmission(
                    draft_id, save_payload.body, save_payload.client_comment, payload.expected_version,
                ),
                mephisto_naming=_command_naming(payload.mephisto_naming) if isinstance(payload, DestinationDraftSubmitInput) else None,
            )
        )
        return _validate_output(
            DraftMutationResponse,
            {
                "draft_id": draft_id,
                "status": "submitted",
                "ticket_id": result.ticket_id,
                "ticket_number": result.ticket_number,
                "replayed": result.replayed,
            },
        )

    @app.post("/api/tickets")
    async def create_ticket(
        payload: CreateTicketInput,
        response: Response,
        auth: Authenticated = Depends(authenticated),
        csrf_token: str | None = Header(default=None, alias="X-CSRF-Token"),
        idempotency_key: UUID = Header(alias="Idempotency-Key"),
    ):
        _require_csrf(auth, csrf_token)
        if auth.actor.is_buyer(settings.profile_key) and payload.type != "general":
            raise AccessDenied("buyers can create only general tickets")
        _validate_destination_submission(settings.profile_key, payload)
        advertiser = None
        cap = None
        cap_mode = None
        if isinstance(payload, DestinationTicketCreate):
            cap = payload.cap
            cap_mode = payload.cap_mode
            if payload.advertiser.kind == "catalog":
                advertiser = CatalogAdvertiser("catalog", payload.advertiser.key)
            else:
                advertiser = NewAdvertiser("new", payload.advertiser.name)
        result = await mutations.create_ticket(
            CreateTicketCommand(
                profile_key=settings.profile_key,
                actor=auth.actor,
                idempotency_key=idempotency_key,
                ticket_type=payload.type,
                body=payload.body,
                mephisto_naming=_command_naming(payload.mephisto_naming) if isinstance(payload, DestinationTicketCreate) else None,
                advertiser=advertiser,
                cap=cap,
                cap_mode=cap_mode,
                details=(
                    _command_details(payload.details)
                    if isinstance(payload, DestinationTicketCreate)
                    else None
                ),
                important_comment=(
                    payload.important_comment
                    if isinstance(payload, DestinationTicketCreate)
                    else None
                ),
            )
        )
        response.status_code = 200 if result.replayed else 201
        return _validate_output(MutationResponse, asdict(result))

    @app.get("/api/tickets/{ticket_id}")
    async def ticket(ticket_id: int, auth: Authenticated = Depends(authenticated)):
        if ticket_id <= 0:
            raise HTTPException(status_code=404, detail="resource not found")
        try:
            result = await gateway.get_ticket_view(
                profile_key=settings.profile_key, actor=auth.actor, ticket_id=ticket_id
            )
        except AccessDenied as exc:
            raise ResourceNotFound from exc
        detail_type = StaffTicketDetail if auth.actor.is_staff else ClientTicketDetail
        return _validate_output(detail_type, result)

    @app.delete("/api/tickets/{ticket_id}")
    async def delete_ticket(
        ticket_id: int,
        payload: TicketDeleteInput,
        auth: Authenticated = Depends(authenticated),
        csrf_token: str | None = Header(default=None, alias="X-CSRF-Token"),
        idempotency_key: UUID = Header(alias="Idempotency-Key"),
    ):
        _require_csrf(auth, csrf_token)
        if not can_delete_tickets(auth.actor):
            raise HTTPException(status_code=403, detail="operation forbidden")
        _require_positive_ticket_id(ticket_id)
        result = await mutations.delete_ticket(DeleteTicketCommand(
            settings.profile_key, auth.actor, ticket_id, payload.ticket_number, idempotency_key,
        ))
        return _validate_output(TicketDeleteResponse, asdict(result))

    @app.post("/api/tickets/{ticket_id}/buying-flag")
    async def set_buying_flag(
        ticket_id: int,
        payload: BuyingFlagInput,
        auth: Authenticated = Depends(authenticated),
        csrf_token: str | None = Header(default=None, alias="X-CSRF-Token"),
    ):
        _require_positive_ticket_id(ticket_id)
        _require_csrf(auth, csrf_token)
        if settings.profile_key != "kalisto" or not auth.actor.is_supervisor:
            raise HTTPException(status_code=403, detail="operation forbidden")
        issued = await gateway.set_buying_flag(
            profile_key=settings.profile_key,
            actor=auth.actor,
            ticket_id=ticket_id,
            issued=payload.issued,
        )
        return _validate_output(
            BuyingFlagResponse,
            {"ticket_id": ticket_id, "issued_to_buying": issued},
        )

    @app.post("/api/tickets/{ticket_id}/messages")
    async def add_message(
        ticket_id: int,
        payload: MessageInput,
        response: Response,
        auth: Authenticated = Depends(authenticated),
        csrf_token: str | None = Header(default=None, alias="X-CSRF-Token"),
        idempotency_key: UUID = Header(alias="Idempotency-Key"),
    ):
        _require_positive_ticket_id(ticket_id)
        _require_csrf(auth, csrf_token)
        if payload.visibility == "internal" and not auth.actor.is_staff:
            raise HTTPException(status_code=403, detail="operation forbidden")
        result = await mutations.add_message(
            AddMessageCommand(
                profile_key=settings.profile_key,
                actor=auth.actor,
                ticket_id=ticket_id,
                idempotency_key=idempotency_key,
                visibility=payload.visibility,
                body=payload.body,
            )
        )
        response.status_code = 200 if result.replayed else 201
        return _validate_output(MutationResponse, asdict(result))

    @app.post("/api/tickets/{ticket_id}/submit-review")
    async def submit_review(
        ticket_id: int,
        _payload: EmptyInput,
        auth: Authenticated = Depends(authenticated),
        csrf_token: str | None = Header(default=None, alias="X-CSRF-Token"),
        idempotency_key: UUID = Header(alias="Idempotency-Key"),
    ):
        if not auth.actor.is_staff:
            raise HTTPException(status_code=403, detail="operation forbidden")
        return await _transition(
            ticket_id, WorkflowAction.SUBMIT_REVIEW, auth, csrf_token,
            idempotency_key,
        )

    @app.post("/api/tickets/{ticket_id}/accept")
    async def accept_ticket(
        ticket_id: int,
        _payload: EmptyInput,
        auth: Authenticated = Depends(authenticated),
        csrf_token: str | None = Header(default=None, alias="X-CSRF-Token"),
        idempotency_key: UUID = Header(alias="Idempotency-Key"),
    ):
        return await _transition(
            ticket_id, WorkflowAction.ACCEPT, auth, csrf_token, idempotency_key,
        )

    @app.post("/api/tickets/{ticket_id}/return")
    async def return_ticket(
        ticket_id: int,
        payload: ReasonInput,
        auth: Authenticated = Depends(authenticated),
        csrf_token: str | None = Header(default=None, alias="X-CSRF-Token"),
        idempotency_key: UUID = Header(alias="Idempotency-Key"),
    ):
        return await _transition(
            ticket_id, WorkflowAction.RETURN, auth, csrf_token,
            idempotency_key, payload.reason,
        )

    @app.post("/api/tickets/{ticket_id}/complete")
    async def complete_destination(
        ticket_id: int,
        _payload: CompleteInput,
        auth: Authenticated = Depends(authenticated),
        csrf_token: str | None = Header(default=None, alias="X-CSRF-Token"),
        idempotency_key: UUID = Header(alias="Idempotency-Key"),
    ):
        if not auth.actor.is_staff:
            raise HTTPException(status_code=403, detail="operation forbidden")
        return await _transition(
            ticket_id, WorkflowAction.COMPLETE_DESTINATION, auth, csrf_token,
            idempotency_key, expected_revision=_payload.expected_revision,
        )

    @app.post("/api/tickets/{ticket_id}/reopen")
    async def reopen_ticket(
        ticket_id: int,
        payload: ReasonInput,
        auth: Authenticated = Depends(authenticated),
        csrf_token: str | None = Header(default=None, alias="X-CSRF-Token"),
        idempotency_key: UUID = Header(alias="Idempotency-Key"),
    ):
        return await _transition(
            ticket_id, WorkflowAction.REOPEN, auth, csrf_token,
            idempotency_key, payload.reason,
        )

    async def _transition(
        ticket_id: int,
        action: WorkflowAction,
        auth: Authenticated,
        csrf_token: str | None,
        idempotency_key: UUID,
        reason: str | None = None,
        expected_revision: int | None = None,
    ):
        _require_positive_ticket_id(ticket_id)
        _require_csrf(auth, csrf_token)
        result = await mutations.transition(
            TransitionCommand(
                profile_key=settings.profile_key,
                actor=auth.actor,
                ticket_id=ticket_id,
                idempotency_key=idempotency_key,
                action=action,
                reason=reason,
                expected_revision=expected_revision,
            )
        )
        return _validate_output(MutationResponse, asdict(result))

    @app.get("/api/advertisers")
    async def advertisers(
        auth: Authenticated = Depends(authenticated),
        mode: Annotated[str, Query(pattern="^(popular|search|page)$")] = "popular",
        q: Annotated[str | None, Query(min_length=1, max_length=128)] = None,
        page: Annotated[int, Query(ge=1)] = 1,
        page_size: Annotated[int, Query(ge=1, le=100)] = 20,
    ):
        if mode == "search" and q is None:
            raise HTTPException(status_code=422, detail="q is required for search")
        if mode != "search" and q is not None:
            raise HTTPException(status_code=422, detail="q is only valid for search")
        result = await gateway.list_advertisers(
            profile_key=settings.profile_key,
            actor=auth.actor,
            query=AdvertiserQuery(mode=mode, query=q, page=page, page_size=page_size),  # type: ignore[arg-type]
        )
        return _validate_output(Page[AdvertiserSummary], result)

    @app.post("/api/advertisers/refresh")
    async def request_advertiser_refresh(
        _payload: EmptyInput,
        auth: Authenticated = Depends(authenticated),
        csrf_token: str | None = Header(default=None, alias="X-CSRF-Token"),
    ):
        _require_csrf(auth, csrf_token)
        result = await gateway.request_advertiser_refresh(
            profile_key=settings.profile_key,
            actor=auth.actor,
        )
        return _validate_output(AdvertiserRefreshStatus, result)

    @app.get("/api/advertisers/refresh")
    async def advertiser_refresh_status(
        auth: Authenticated = Depends(authenticated),
    ):
        result = await gateway.get_advertiser_refresh_status(
            profile_key=settings.profile_key,
            actor=auth.actor,
        )
        return _validate_output(AdvertiserRefreshStatus, result)

    @app.get("/api/advertisers/{key}/url-parameters")
    async def advertiser_url_parameters(
        key: str, auth: Authenticated = Depends(authenticated),
    ):
        if settings.profile_key != "mephisto":
            raise ResourceNotFound
        if not key or len(key) > 128 or "/" in key or "\\" in key or ".." in key:
            raise ResourceNotFound
        result = await gateway.get_advertiser_url_parameters(
            profile_key=settings.profile_key, actor=auth.actor, key=key,
        )
        return _validate_output(AdvertiserUrlParameters, result)

    @app.get("/api/postbacks")
    async def postbacks(auth: Authenticated = Depends(authenticated)):
        result = await gateway.list_postbacks(
            profile_key=settings.profile_key, actor=auth.actor
        )
        return _validate_output(TypeAdapter(list[PostbackSummary]), result)

    @app.get("/api/postbacks/{key}")
    async def postback(key: str, auth: Authenticated = Depends(authenticated)):
        if not key or len(key) > 128 or "/" in key or "\\" in key or ".." in key:
            raise HTTPException(status_code=404, detail="resource not found")
        result = await gateway.get_postback(
            profile_key=settings.profile_key, actor=auth.actor, key=key
        )
        return _validate_output(PostbackDetail, result)

    @app.get("/api/help")
    async def help_content(auth: Authenticated = Depends(authenticated)):
        audience = "staff" if auth.actor.is_staff else "client"
        filename = ("FAQ_BUYER.md" if auth.actor.is_buyer(settings.profile_key)
                    else "FAQ_TECHNICIAN.md" if auth.actor.is_staff else "FAQ_CLIENT.md")
        try:
            markdown = (help_root / "faq" / settings.profile_key / filename).read_text(encoding="utf-8").strip()
        except OSError as exc:
            raise BackendUnavailable("help content is unavailable") from exc
        return _validate_output(
            HelpContent,
            {"audience": audience, "markdown": markdown},
        )

    return app


def _error_response(status_code: int, detail: str, **context: object):
    from fastapi.responses import JSONResponse

    return JSONResponse(status_code=status_code, content={"detail": detail, **context})


def _session_context(settings: Settings, actor: Actor) -> str:
    return hmac.new(settings.bot_token.encode(), f"miniapp-identity:{settings.profile_key}:{actor.telegram_user_id}".encode(), hashlib.sha256).hexdigest()


def _require_draft_version(payload: DraftVersionInput) -> None:
    if payload.expected_version is None:
        raise HTTPException(status_code=428, detail="Обновите Mini App и заново откройте черновик перед сохранением или отправкой. Скопируйте несохранённый текст перед обновлением.")


def _validate_output(model, value):  # type: ignore[no-untyped-def]
    try:
        if isinstance(model, TypeAdapter):
            return model.validate_python(value)
        return model.model_validate(value)
    except ValidationError as exc:
        raise BackendUnavailable("invalid canonical gateway output") from exc


def _require_csrf(auth: Authenticated, candidate: str | None) -> None:
    if not csrf_matches(auth.session, candidate):
        raise HTTPException(status_code=403, detail="invalid CSRF token")


def _require_compact_analytics(
    settings: Settings,
    client: CompactAnalyticsClient | None,
    auth: Authenticated,
) -> CompactAnalyticsClient:
    if not settings.analytics_compact_enabled or client is None:
        raise HTTPException(status_code=404, detail="resource not found")
    if auth.actor.telegram_user_id not in settings.analytics_allowed_user_ids:
        raise HTTPException(status_code=403, detail="operation forbidden")
    return client


def _compact_period_params(
    date_from: date,
    date_to: date,
    advertisers: list[str] | None,
) -> list[tuple[str, str]]:
    if date_from > date_to:
        raise HTTPException(
            status_code=400, detail="invalid analytics period or filters"
        )
    if (date_to - date_from).days > 365:
        raise HTTPException(
            status_code=400, detail="invalid analytics period or filters"
        )
    selected = advertisers or []
    if len(selected) > 50 or any(
        not value.strip() or len(value) > 256 for value in selected
    ):
        raise HTTPException(
            status_code=400, detail="invalid analytics period or filters"
        )
    params = [("from", date_from.isoformat()), ("to", date_to.isoformat())]
    params.extend(("advertisers", value.strip()) for value in selected)
    return params


def _require_positive_ticket_id(ticket_id: int) -> None:
    if ticket_id <= 0:
        raise HTTPException(status_code=404, detail="resource not found")


def _validate_draft_shape(profile_key: str, payload: DraftSaveInput) -> None:
    if not payload.body.strip() and not (payload.type == "destination" and
            (payload.form_state is not None or (profile_key == "kalisto" and payload.details is not None))):
        raise HTTPException(status_code=422, detail="draft body is required")
    if payload.mephisto_naming is not None and (profile_key != "mephisto" or payload.type != "destination"):
        raise HTTPException(status_code=422, detail="Mephisto naming requires a Mephisto Destination")
    if payload.type is None:
        if (
            payload.advertiser is not None
            or payload.cap is not None
            or payload.cap_mode is not None
            or payload.details
            or payload.important_comment
        ):
            raise HTTPException(
                status_code=422,
                detail="select ticket type before destination fields",
            )
        return
    if payload.type == "general":
        if (
            payload.advertiser is not None
            or payload.cap is not None
            or payload.cap_mode is not None
            or payload.details
            or payload.important_comment
        ):
            raise HTTPException(
                status_code=422,
                detail="general draft cannot contain destination fields",
            )
        return
    if payload.cap is not None and payload.cap_mode is not None:
        _validate_cap_pair(payload.cap, payload.cap_mode)
    if profile_key != "kalisto" and payload.details is not None:
        raise HTTPException(
            status_code=422,
            detail="structured Destination fields are only available in Kalisto",
        )


class RateConfirmationRequired(Exception):
    def __init__(self, candidates: list[str]):
        self.candidates = candidates


class GeoConfirmationRequired(Exception):
    def __init__(self, candidates: list[str]):
        self.candidates = candidates


def _validate_destination_submission(profile_key: str, payload: object) -> None:
    if not isinstance(payload, (DestinationTicketCreate, DestinationDraftSubmitInput)):
        return
    _validate_cap_pair(payload.cap, payload.cap_mode)
    if profile_key != "mephisto" and payload.mephisto_naming is not None:
        raise HTTPException(status_code=422, detail="Mephisto naming requires a Mephisto Destination")
    if profile_key == "mephisto" and payload.mephisto_naming is not None and payload.mephisto_naming.no_rate:
        candidates = explicit_rate_candidates(payload.body)
        if candidates and not payload.rate_omission_confirmed:
            raise RateConfirmationRequired(candidates)
    if profile_key == "mephisto" and payload.mephisto_naming is not None and payload.mephisto_naming.multigeo:
        candidates = explicit_geo_candidates(payload.body)
        if candidates and not payload.multigeo_confirmed:
            raise GeoConfirmationRequired(candidates)
    if profile_key == "kalisto":
        if payload.details is None:
            raise HTTPException(
                status_code=422,
                detail="Kalisto requires complete structured Destination fields",
            )
        parse_landings(payload.details.landing_url, payload.details.naming)
        return
    if payload.details is not None:
        raise HTTPException(
            status_code=422,
            detail="structured Destination fields are only available in Kalisto",
        )
    if not payload.body.strip():
        raise HTTPException(
            status_code=422,
            detail="Mephisto requires the source offer body",
        )


def _validate_cap_pair(cap: object, cap_mode: object) -> None:
    if cap_mode == "unlim" and cap == "uncap":
        return
    if (
        cap_mode in {"daily", "monthly", "lifetime"}
        and isinstance(cap, int)
        and not isinstance(cap, bool)
        and 1 <= cap <= 1_000_000
    ):
        return
    raise HTTPException(
        status_code=422,
        detail="cap value does not match cap mode",
    )


def _command_naming(value: object) -> MephistoNamingOptions | None:
    return MephistoNamingOptions(**value.model_dump()) if value is not None else None


def _versioned_index(web_root: Path, path_prefix: str = "", *, offers_enabled: bool = False) -> str:
    html = (web_root / "index.html").read_text(encoding="utf-8")
    if not offers_enabled:
        html = "".join(line for line in html.splitlines(keepends=True) if '"/assets/offer-builder.' not in line)
    if path_prefix:
        html = html.replace('<html lang="ru">', f'<html lang="ru" data-miniapp-base-path="{path_prefix}">', 1)
    for asset in ("styles.css", "form-drafts.js", "creation-diagnostics.js", "offer-builder.js", "offer-builder.css", "app.js"):
        if f'"/assets/{asset}"' not in html:
            continue
        version = hashlib.sha256((web_root / "assets" / asset).read_bytes()).hexdigest()[:12]
        html = html.replace(f'"/assets/{asset}"', f'"{path_prefix}/assets/{asset}?v={version}"')
    return html


def _command_details(details: object) -> DestinationRequestDetails | None:
    if details is None:
        return None
    return DestinationRequestDetails(
        naming=details.naming,
        offer_name=details.offer_name,
        platform=details.platform,
        approach=details.approach,
        geo=details.geo,
        rate=details.rate,
        currency=details.currency,
        landing_url=details.landing_url,
        clickid_subid=details.clickid_subid,
        additional=details.additional,
    )
