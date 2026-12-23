import uuid

from fastapi import APIRouter, HTTPException, status

from app.auth import create_access_token
from app.db import db_conn
from app.schemas import EvalTokenRequest, EvalTokenResponse

router = APIRouter(prefix="/api/eval", tags=["eval"])


@router.post("/token", response_model=EvalTokenResponse)
def create_eval_token(payload: EvalTokenRequest) -> EvalTokenResponse:
    """Create a fresh eval user at the city centroid and return its JWT.

    Unknown city or allergen is automatically rejected with HTTP 422 by Pydantic.
    """
    with db_conn() as conn:
        with conn.cursor() as cur:
            cur.execute(
                "SELECT lat, lng FROM cities WHERE name = %s",
                (payload.city,),
            )
            city_row = cur.fetchone()
            if not city_row:
                raise HTTPException(
                    status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                    detail=f"City '{payload.city}' is not seeded yet.",
                )

            email = f"eval-{uuid.uuid4().hex}@eval.local"
            address_line = f"{payload.city} Centre"

            cur.execute(
                """
                INSERT INTO users (
                    email, password_hash, name, city, address_line,
                    lat, lng, diet, allergens, default_budget, is_eval
                ) VALUES (
                    %s, NULL, %s, %s, %s,
                    %s, %s, %s::diet_t, %s, %s, true
                )
                RETURNING id::text
                """,
                (
                    email,
                    f"Eval ({payload.city})",
                    payload.city,
                    address_line,
                    float(city_row["lat"]),
                    float(city_row["lng"]),
                    payload.diet,
                    list(payload.allergens),
                    payload.budget,
                ),
            )
            row = cur.fetchone()

    token = create_access_token(row["id"])
    return EvalTokenResponse(token=token)
