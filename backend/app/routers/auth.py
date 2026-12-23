import psycopg
from fastapi import APIRouter, HTTPException, status

from app.auth import create_access_token, hash_password, verify_password
from app.db import db_conn
from app.schemas import (
    AuthResponse,
    LoginRequest,
    ProfileResponse,
    SignupRequest,
    resolve_locality,
)

router = APIRouter(prefix="/api/auth", tags=["auth"])


@router.post("/signup", response_model=AuthResponse, status_code=status.HTTP_201_CREATED)
def signup(payload: SignupRequest) -> AuthResponse:
    """Create a user account using a city + locality from localities.json."""
    try:
        loc = resolve_locality(payload.city, payload.locality)
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=str(exc),
        ) from exc

    password_hash = hash_password(payload.password)
    address_line = f"{loc['name']}, {payload.city}"

    try:
        with db_conn() as conn:
            with conn.cursor() as cur:
                cur.execute(
                    """
                    INSERT INTO users (
                        email, password_hash, name, city, address_line,
                        lat, lng, diet, allergens, default_budget, is_eval
                    ) VALUES (
                        %s, %s, %s, %s, %s,
                        %s, %s, %s::diet_t, %s, %s, false
                    )
                    RETURNING id::text, email, name, city, address_line, lat, lng,
                              diet::text AS diet, allergens, default_budget, is_eval
                    """,
                    (
                        payload.email,
                        password_hash,
                        payload.name.strip(),
                        payload.city,
                        address_line,
                        float(loc["lat"]),
                        float(loc["lng"]),
                        payload.diet,
                        list(payload.allergens),
                        payload.default_budget,
                    ),
                )
                user = cur.fetchone()
    except psycopg.errors.UniqueViolation as exc:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="An account with this email already exists.",
        ) from exc

    token = create_access_token(user["id"])
    return AuthResponse(token=token, user=ProfileResponse(**user))


@router.post("/login", response_model=AuthResponse)
def login(payload: LoginRequest) -> AuthResponse:
    """Verify email/password and return a 24-hour Bearer JWT."""
    with db_conn() as conn:
        with conn.cursor() as cur:
            cur.execute(
                """
                SELECT id::text, email, password_hash, name, city, address_line,
                       lat, lng, diet::text AS diet, allergens, default_budget, is_eval
                FROM users
                WHERE email = %s
                """,
                (payload.email,),
            )
            row = cur.fetchone()

    if not row or not verify_password(payload.password, row["password_hash"] or ""):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid email or password.",
        )

    user_data = {k: v for k, v in row.items() if k != "password_hash"}
    token = create_access_token(user_data["id"])
    return AuthResponse(token=token, user=ProfileResponse(**user_data))
