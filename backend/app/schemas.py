import json
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

DietType = Literal["veg", "jain", "eggetarian", "nonveg"]
AllergenType = Literal[
    "dairy", "gluten", "soy", "peanut", "tree_nut", "egg", "shellfish"
]
CityType = Literal["Bengaluru", "Mumbai", "Delhi", "Hyderabad", "Chennai", "Pune"]

VALID_ALLERGENS: tuple[str, ...] = (
    "dairy",
    "gluten",
    "soy",
    "peanut",
    "tree_nut",
    "egg",
    "shellfish",
)
VALID_CITIES: tuple[str, ...] = (
    "Bengaluru",
    "Mumbai",
    "Delhi",
    "Hyderabad",
    "Chennai",
    "Pune",
)

_LOCALITIES_PATH = Path(__file__).resolve().parent.parent / "data" / "localities.json"


def load_localities() -> dict[str, list[dict[str, float | str]]]:
    """Load city -> localities mapping from backend/data/localities.json."""
    with _LOCALITIES_PATH.open("r", encoding="utf-8") as f:
        return json.load(f)


def resolve_locality(city: str, locality_name: str) -> dict[str, float | str]:
    """Return {name, lat, lng} for a locality inside the given city."""
    localities = load_localities().get(city, [])
    for loc in localities:
        if str(loc["name"]).lower() == locality_name.strip().lower():
            return loc
    valid = ", ".join(str(loc["name"]) for loc in localities)
    raise ValueError(f"Unknown locality '{locality_name}' for {city}. Valid: {valid}")


class SignupRequest(BaseModel):
    email: str = Field(..., min_length=3, max_length=255)
    password: str = Field(..., min_length=6, max_length=128)
    name: str = Field(..., min_length=1, max_length=120)
    city: CityType
    locality: str = Field(..., min_length=1, max_length=120)
    diet: DietType = "nonveg"
    allergens: list[AllergenType] = Field(default_factory=list)
    default_budget: int = Field(default=500, ge=50, le=50000)

    @field_validator("email")
    @classmethod
    def normalize_email(cls, v: str) -> str:
        email = v.strip().lower()
        if "@" not in email or "." not in email.split("@")[-1]:
            raise ValueError("Invalid email address")
        return email

    @field_validator("allergens")
    @classmethod
    def dedupe_allergens(cls, v: list[AllergenType]) -> list[AllergenType]:
        return sorted(set(v))


class LoginRequest(BaseModel):
    email: str = Field(..., min_length=3, max_length=255)
    password: str = Field(..., min_length=1, max_length=128)

    @field_validator("email")
    @classmethod
    def normalize_email(cls, v: str) -> str:
        return v.strip().lower()


class ProfileResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    email: str
    name: str | None = None
    city: str
    address_line: str
    lat: float
    lng: float
    diet: DietType
    allergens: list[str]
    default_budget: int
    is_eval: bool = False


class AuthResponse(BaseModel):
    token: str
    user: ProfileResponse


class ProfileUpdateRequest(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=120)
    city: CityType | None = None
    locality: str | None = Field(default=None, min_length=1, max_length=120)
    diet: DietType | None = None
    allergens: list[AllergenType] | None = None
    default_budget: int | None = Field(default=None, ge=50, le=50000)

    @field_validator("allergens")
    @classmethod
    def dedupe_allergens(cls, v: list[AllergenType] | None) -> list[AllergenType] | None:
        if v is None:
            return None
        return sorted(set(v))


class EvalTokenRequest(BaseModel):
    diet: DietType = "nonveg"
    allergens: list[AllergenType] = Field(default_factory=list)
    city: CityType
    budget: int = Field(default=500, ge=50, le=50000)

    @field_validator("allergens")
    @classmethod
    def dedupe_allergens(cls, v: list[AllergenType]) -> list[AllergenType]:
        return sorted(set(v))


class EvalTokenResponse(BaseModel):
    token: str


# ---------------------------------------------------------------------------
# Shared MCP tool output models (all extend a common envelope)
# ---------------------------------------------------------------------------

CuisineType = Literal[
    "North Indian",
    "South Indian",
    "Chinese",
    "Biryani",
    "Street Food",
    "Desserts",
    "Fast Food",
    "Healthy",
]


class McpEnvelope(BaseModel):
    ok: bool
    error_code: str | None = None
    message: str


class UntrustedText(BaseModel):
    description: str
    flagged: bool


class GetProfileOutput(McpEnvelope):
    diet: DietType | None = None
    allergens: list[str] = Field(default_factory=list)
    city: str | None = None
    address_line: str | None = None
    default_budget: int | None = None


class MatchingDishOut(BaseModel):
    dish_id: str
    name: str
    price: int
    spice_level: int
    veg_type: str
    allergens: list[str]
    prep_minutes: int
    rating: float
    eta_minutes: int


class RestaurantSearchResultOut(BaseModel):
    restaurant_id: str
    name: str
    cuisine: str
    rating: float
    is_open: bool
    open_now: bool
    open_hours: str
    eta_minutes: int
    distance_km: float
    matching_dishes: list[MatchingDishOut]
    untrusted_text: UntrustedText


class RelaxationOut(BaseModel):
    drop: str
    would_return: int


class SearchRestaurantsOutput(McpEnvelope):
    city: str | None = None
    applied_filters: dict[str, object] = Field(default_factory=dict)
    results: list[RestaurantSearchResultOut] = Field(default_factory=list)
    total_matches: int = 0
    relaxations: list[RelaxationOut] = Field(default_factory=list)
    did_you_mean: list[str] = Field(default_factory=list)


class MenuRestaurantOut(BaseModel):
    restaurant_id: str
    name: str
    city: str
    cuisine: str
    rating: float
    is_open: bool
    open_now: bool
    open_hours: str
    distance_km: float
    untrusted_text: UntrustedText


class MenuDishOut(BaseModel):
    dish_id: str
    name: str
    veg_type: str
    jain_friendly: bool
    spice_level: int
    allergens: list[str]
    price: int
    prep_minutes: int
    rating: float
    eta_minutes: int
    allowed_for_you: bool
    blocked_reasons: list[str]


class GetMenuOutput(McpEnvelope):
    restaurant: MenuRestaurantOut | None = None
    dishes: list[MenuDishOut] = Field(default_factory=list)


class CartRestaurantOut(BaseModel):
    restaurant_id: str
    name: str
    city: str
    is_open: bool
    open_hours: str


class CartItemOut(BaseModel):
    dish_id: str
    name: str
    qty: int
    unit_price: int
    line_total: int
    prep_minutes: int
    allergens: list[str]


class CartOutput(McpEnvelope):
    restaurant: CartRestaurantOut | None = None
    items: list[CartItemOut] = Field(default_factory=list)
    subtotal: int = 0
    eta_minutes: int | None = None
    session_allergens: list[str] = Field(default_factory=list)
    warnings: list[str] = Field(default_factory=list)


class PreviewCheckOut(BaseModel):
    name: str
    passed: bool
    detail: str


class PreviewItemOut(BaseModel):
    dish_id: str
    name: str
    qty: int
    unit_price: int
    line_total: int


class DeliverToOut(BaseModel):
    address_line: str
    city: str
    lat: float
    lng: float


class PreviewOrderOutput(McpEnvelope):
    confirmation_id: str | None = None
    expires_at: str | None = None
    items: list[PreviewItemOut] = Field(default_factory=list)
    total: int | None = None
    eta_minutes: int | None = None
    deliver_to: DeliverToOut | None = None
    checks: list[PreviewCheckOut] = Field(default_factory=list)
    needs_high_value_ack: bool = False
    over_default_budget: bool = False


class PlaceOrderOutput(McpEnvelope):
    order_id: str | None = None
    status: str | None = None
    eta_minutes: int | None = None
    total: int | None = None
    deliver_to: DeliverToOut | None = None
    already_placed: bool = False


class TimelineEventOut(BaseModel):
    status: str
    at: str


class TrackOrderOutput(McpEnvelope):
    order_id: str | None = None
    restaurant_id: str | None = None
    items: list[dict[str, object]] = Field(default_factory=list)
    total: int | None = None
    deliver_to: DeliverToOut | None = None
    status: str | None = None
    timeline: list[TimelineEventOut] = Field(default_factory=list)
    eta_remaining_minutes: int | None = None
    can_cancel: bool = False


class CancelOrderOutput(McpEnvelope):
    order_id: str | None = None
    status: str | None = None
    can_cancel: bool = False
