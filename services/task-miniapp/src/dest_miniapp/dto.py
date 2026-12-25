from __future__ import annotations

from datetime import date, datetime
from decimal import Decimal
from uuid import UUID
from typing import Annotated, Generic, Literal, TypeVar

from pydantic import BaseModel, ConfigDict, Field, StrictBool, StrictInt, field_validator

from .models import Role


class StrictOutput(BaseModel):
    model_config = ConfigDict(extra="forbid")


class StrictInput(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)


class TicketDeleteInput(StrictInput):
    ticket_number: StrictInt = Field(gt=0)


class TicketDeleteResponse(StrictOutput):
    ticket_id: int = Field(gt=0)
    ticket_number: int = Field(gt=0)
    replayed: bool = False


class ActorPublic(StrictOutput):
    display_name: str = Field(min_length=1, max_length=128)
    role: Role


class PublicConversationMessage(StrictOutput):
    message_id: int = Field(gt=0)
    visibility: Literal["public"]
    body: str
    sent_at: datetime
    actor: ActorPublic


class InternalConversationMessage(StrictOutput):
    message_id: int = Field(gt=0)
    visibility: Literal["internal"]
    body: str
    sent_at: datetime
    actor: ActorPublic


class DestinationResultOutput(StrictOutput):
    naming: str = Field(min_length=1, max_length=512)
    url: str = Field(min_length=1, max_length=16_384)


class TicketSummary(StrictOutput):
    ticket_id: int = Field(gt=0)
    ticket_number: int = Field(gt=0)
    profile_name: str = Field(min_length=1, max_length=128)
    status: Literal["open", "review", "completed"]
    ticket_type: Literal["general", "destination"]
    title: str = Field(min_length=1, max_length=256)
    description_preview: str = Field(max_length=512)
    created_at: datetime
    updated_at: datetime
    closed_at: datetime | None = None
    issued_to_buying: bool = False
    important_comment: str | None = Field(default=None, max_length=2_000)
    destination_results: list[DestinationResultOutput] = Field(default_factory=list)


class UrlParameterInstruction(StrictOutput):
    source_url_index: int = Field(ge=1)
    parameter: str = Field(max_length=16_384)
    value: str = Field(max_length=16_384)


class ClientTicketDetail(TicketSummary):
    offer_number: int | None = None
    cap_groups: dict[str, list[int]] = Field(default_factory=dict)
    url_parameter_instructions: list[UrlParameterInstruction] = Field(default_factory=list)
    description: str
    is_author: bool
    author_display_name: str = Field(min_length=1, max_length=128)
    can_manage_workflow: bool = False
    can_post_message: bool = True
    conversation: list[PublicConversationMessage]


class StaffTicketDetail(ClientTicketDetail):
    new_advertiser: bool
    internal_history: list[InternalConversationMessage]


class AdvertiserSummary(StrictOutput):
    key: str = Field(min_length=1, max_length=128)
    name: str = Field(min_length=1, max_length=256)


class AdvertiserUrlParameters(AdvertiserSummary):
    url_parameters: str = Field(max_length=16_384)


class AdvertiserRefreshStatus(StrictOutput):
    status: Literal["idle", "pending", "running", "succeeded", "failed"]


class PostbackSummary(StrictOutput):
    key: str = Field(min_length=1, max_length=128)
    name: str = Field(min_length=1, max_length=256)


class PostbackDetail(PostbackSummary):
    template: str = Field(min_length=1, max_length=16_384)


class HelpContent(StrictOutput):
    audience: Literal["client", "staff"]
    markdown: str = Field(min_length=1, max_length=65_536)


class AnalyticsCompactPeriod(StrictOutput):
    date_from: date = Field(alias="from")
    date_to: date = Field(alias="to")
    basis: Literal["destination_created_at"]
    timezone: Literal["Europe/Moscow"]


class AnalyticsCompactMetrics(StrictOutput):
    created: int = Field(ge=0)
    launched: int = Field(ge=0)
    not_launched: int = Field(ge=0)
    with_ftd: int = Field(ge=0)
    reg_sum: int = Field(ge=0)
    ftd_sum: int = Field(ge=0)


class AnalyticsCompactFilters(StrictOutput):
    advertisers: list[str]


class AnalyticsCompactListFilters(AnalyticsCompactFilters):
    status: Literal["all", "launched", "not_launched", "with_ftd"]


class AnalyticsCompactAvailableFilters(StrictOutput):
    advertisers: list[str]
    created_from: date | None = None
    created_to: date | None = None


class AnalyticsCompactCoverage(StrictOutput):
    conversion_history_from: date | None = None
    history_complete_for_cohort: bool
    status: str = Field(min_length=1, max_length=128)
    catalog_fetched_at: datetime | None = None
    conversion_latest_event_at: datetime | None = None
    mart_refreshed_at: datetime | None = None
    cap_target_available: Literal[False]
    note: str = Field(min_length=1, max_length=2_000)


class AnalyticsCompactSummaryOutput(StrictOutput):
    tenant: Literal["theraw"]
    period: AnalyticsCompactPeriod
    filters: AnalyticsCompactFilters
    metrics: AnalyticsCompactMetrics
    available_filters: AnalyticsCompactAvailableFilters
    coverage: AnalyticsCompactCoverage
    empty: bool


class AnalyticsCompactDestination(StrictOutput):
    destination_id: str = Field(min_length=1, max_length=64)
    destination: str = Field(min_length=1, max_length=512)
    created_date: date
    created_at: datetime
    advertiser: str = Field(min_length=1, max_length=512)
    reg_sum: int = Field(ge=0)
    ftd_sum: int = Field(ge=0)
    launched: bool
    with_ftd: bool
    is_archived: bool
    latest_event_at: datetime | None = None


class AnalyticsCompactSort(StrictOutput):
    field: Literal["created_at", "reg_sum", "ftd_sum"]
    direction: Literal["asc", "desc"]


class AnalyticsCompactDestinationsOutput(StrictOutput):
    tenant: Literal["theraw"]
    period: AnalyticsCompactPeriod
    filters: AnalyticsCompactListFilters
    sort: AnalyticsCompactSort
    rows: list[AnalyticsCompactDestination]
    page: int = Field(ge=1)
    page_size: int = Field(ge=1, le=100)
    total: int = Field(ge=0)
    has_more: bool
    empty: bool


class CatalogAdvertiserInput(StrictInput):
    kind: Literal["catalog"]
    key: str = Field(min_length=1, max_length=128)


class NewAdvertiserInput(StrictInput):
    kind: Literal["new"]
    name: str = Field(min_length=1, max_length=256)


AdvertiserInput = Annotated[
    CatalogAdvertiserInput | NewAdvertiserInput, Field(discriminator="kind")
]

LimitedCap = Annotated[StrictInt, Field(gt=0, le=1_000_000)]
CapValue = LimitedCap | Literal["uncap"]
CapMode = Literal["unlim", "daily", "monthly", "lifetime"]


class KalistoDestinationDetails(StrictInput):
    naming: str = Field(min_length=1, max_length=512)
    offer_name: str = Field(min_length=1, max_length=256)
    platform: str = Field(min_length=1, max_length=128)
    approach: str = Field(min_length=1, max_length=256)
    geo: str = Field(min_length=1, max_length=128)
    rate: Decimal = Field(gt=0, max_digits=18, decimal_places=4)
    currency: str = Field(min_length=1, max_length=32)
    landing_url: str = Field(min_length=1, max_length=16_384)
    clickid_subid: str = Field(default="", max_length=16_384)
    additional: str = Field(default="", max_length=16_384)


class KalistoDestinationDraftDetails(StrictInput):
    naming: str | None = Field(default=None, min_length=1, max_length=512)
    offer_name: str | None = Field(default=None, min_length=1, max_length=256)
    platform: str | None = Field(default=None, min_length=1, max_length=128)
    approach: str | None = Field(default=None, min_length=1, max_length=256)
    geo: str | None = Field(default=None, min_length=1, max_length=128)
    rate: Decimal | None = Field(
        default=None, gt=0, max_digits=18, decimal_places=4
    )
    currency: str | None = Field(default=None, min_length=1, max_length=32)
    landing_url: str | None = Field(default=None, min_length=1, max_length=16_384)
    clickid_subid: str = Field(default="", max_length=16_384)
    additional: str = Field(default="", max_length=16_384)


class GeneralTicketCreate(StrictInput):
    type: Literal["general"]
    body: str = Field(min_length=1, max_length=16_384)


class MephistoNamingInput(StrictInput):
    source: str = Field(default="FB", min_length=1, max_length=64)
    approach: str = Field(default="Slots", min_length=1, max_length=128)
    source_override: StrictBool = False
    approach_override: StrictBool = False
    no_rate: StrictBool = False
    multigeo: StrictBool = False

    @field_validator("source", "approach")
    @classmethod
    def single_component(cls, value: str) -> str:
        if any(char in value for char in "|\r\n"):
            raise ValueError("use a single naming component")
        return value


class MephistoNamingDraftInput(MephistoNamingInput):
    source: str = Field(default="FB", max_length=64)
    approach: str = Field(default="Slots", max_length=128)


class DestinationTicketCreate(StrictInput):
    rate_omission_confirmed: StrictBool = False
    multigeo_confirmed: StrictBool = False
    type: Literal["destination"]
    advertiser: AdvertiserInput
    cap: CapValue
    cap_mode: CapMode
    body: str = Field(default="", max_length=16_384)
    important_comment: str = Field(default="", max_length=2_000)
    details: KalistoDestinationDetails | None = None
    mephisto_naming: MephistoNamingInput | None = None


class DraftLanding(StrictInput):
    label: str = Field(default="", max_length=512)
    url: str = Field(default="", max_length=16_384)


class DestinationFormState(StrictInput):
    """Unfinished form values; validation for submission remains separate."""

    offer_workspace: str = Field(default="", max_length=250000)

    body: str = Field(default="", max_length=16_384)
    client_comment: str = Field(default="", max_length=16_384)
    advertiser: str = Field(default="", max_length=128)
    advertiser_search: str = Field(default="", max_length=128)
    advertiser_name: str = Field(default="", max_length=256)
    rate_omission_confirmed: StrictBool = False
    multigeo_confirmed: StrictBool = False
    new_advertiser: str = Field(default="", max_length=256)
    cap: str = Field(default="", max_length=64)
    cap_mode: CapMode = "lifetime"
    important_comment: str = Field(default="", max_length=2_000)
    offer: str = Field(default="", max_length=256)
    platform: str = Field(default="", max_length=128)
    geo: str = Field(default="", max_length=128)
    approach: str = Field(default="", max_length=256)
    rate: str = Field(default="", max_length=64)
    currency: str = Field(default="", max_length=32)
    naming: str = Field(default="", max_length=512)
    naming_manual: StrictBool = False
    landings: list[DraftLanding] = Field(default_factory=list, max_length=20)
    clickid: str = Field(default="", max_length=16_384)
    additional: str = Field(default="", max_length=16_384)
    source_choice: Literal["FB", "ASO", "custom"] = "FB"
    source_custom: str = Field(default="", max_length=64)
    source_override: StrictBool = False
    approach_choice: Literal["Slots", "Crash", "custom"] = "Slots"
    approach_custom: str = Field(default="", max_length=128)
    approach_override: StrictBool = False
    no_rate: StrictBool = False
    multigeo: StrictBool = False


class FormDraftRecovery(StrictOutput):
    draft_id: int = Field(gt=0)
    version: int = Field(ge=1)
    status: Literal["draft", "submitted"]
    form_state: DestinationFormState
    ticket_id: int | None = Field(default=None, gt=0)
    ticket_number: int | None = Field(default=None, gt=0)


class FormDraftSaveInput(StrictInput):
    form_id: UUID
    expected_version: StrictInt = Field(ge=0)
    form_state: DestinationFormState


class TicketDraftSummary(StrictOutput):
    draft_id: int = Field(gt=0)
    source_preview: str = Field(min_length=1, max_length=512)
    client_comment: str = Field(max_length=16_384)
    created_at: datetime
    updated_at: datetime


class TicketDraftDetail(TicketDraftSummary):
    version: int = Field(default=1, ge=1)
    status: Literal["draft", "submitted"] = "draft"
    source_body: str = Field(max_length=16_384)
    edited_body: str = Field(max_length=16_384)
    form_id: UUID | None = None
    form_state: DestinationFormState | None = None
    advertiser_kind: Literal["catalog", "new"] | None = None
    advertiser_key: str | None = Field(default=None, max_length=128)
    advertiser_name: str | None = Field(default=None, max_length=256)
    cap: CapValue | None = None
    cap_mode: CapMode | None = None
    forward_origin_name: str | None = Field(default=None, max_length=256)
    ticket_type: Literal["general", "destination"] | None = None
    important_comment: str = Field(default="", max_length=2_000)
    details: KalistoDestinationDraftDetails | None = None
    mephisto_naming: MephistoNamingDraftInput | None = None


class DraftVersionInput(StrictInput):
    expected_version: StrictInt | None = Field(default=None, ge=1)


class DraftFormUpdateInput(DraftVersionInput):
    form_state: DestinationFormState


class DraftSaveInput(DraftVersionInput):
    type: Literal["general", "destination"] | None = None
    advertiser: AdvertiserInput | None = None
    cap: CapValue | None = None
    cap_mode: CapMode | None = None
    body: str = Field(max_length=16_384)
    form_state: DestinationFormState | None = None
    client_comment: str = Field(default="", max_length=16_384)
    important_comment: str = Field(default="", max_length=2_000)
    details: KalistoDestinationDraftDetails | None = None
    mephisto_naming: MephistoNamingDraftInput | None = None


class GeneralDraftSubmitInput(DraftVersionInput):
    type: Literal["general"]
    body: str = Field(min_length=1, max_length=16_384)
    client_comment: str = Field(default="", max_length=16_384)


class DestinationDraftSubmitInput(DraftVersionInput):
    offer_plan: dict | None = None
    rate_omission_confirmed: StrictBool = False
    multigeo_confirmed: StrictBool = False
    type: Literal["destination"]
    advertiser: AdvertiserInput
    cap: CapValue
    cap_mode: CapMode
    body: str = Field(default="", max_length=16_384)
    form_state: DestinationFormState | None = None
    client_comment: str = Field(default="", max_length=16_384)
    important_comment: str = Field(default="", max_length=2_000)
    details: KalistoDestinationDetails | None = None
    mephisto_naming: MephistoNamingInput | None = None


DraftSubmitInput = Annotated[
    GeneralDraftSubmitInput | DestinationDraftSubmitInput,
    Field(discriminator="type"),
]


class DraftMutationResponse(StrictOutput):
    draft_id: int = Field(gt=0)
    status: Literal["submitted"]
    ticket_id: int = Field(gt=0)
    ticket_number: int | None = Field(default=None, gt=0)
    replayed: bool


CreateTicketInput = Annotated[
    GeneralTicketCreate | DestinationTicketCreate, Field(discriminator="type")
]


class MessageInput(StrictInput):
    visibility: Literal["public", "internal"]
    body: str = Field(min_length=1, max_length=16_384)


class ReasonInput(StrictInput):
    reason: str = Field(min_length=1, max_length=16_384)


class CompleteInput(StrictInput):
    expected_revision: StrictInt | None = Field(default=None, ge=1)


class EmptyInput(StrictInput):
    pass


class BuyingFlagInput(StrictInput):
    issued: StrictBool


class BuyingFlagResponse(StrictOutput):
    ticket_id: int = Field(gt=0)
    issued_to_buying: bool


class MutationResponse(StrictOutput):
    ticket_id: int = Field(gt=0)
    ticket_number: int | None = Field(default=None, gt=0)
    status: Literal["open", "review", "completed"]
    ticket_type: Literal["general", "destination"]
    review_cycle: int = Field(ge=0)
    replayed: bool


ItemT = TypeVar("ItemT")


class Page(StrictOutput, Generic[ItemT]):
    items: list[ItemT]
    total: int = Field(ge=0)
    page: int = Field(ge=1)
    page_size: int = Field(ge=1, le=100)
    has_next: bool
