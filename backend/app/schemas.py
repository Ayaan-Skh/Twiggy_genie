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
