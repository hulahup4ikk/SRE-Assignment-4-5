import hmac
import os
import re
import time
from datetime import datetime
from typing import List, Optional

import bcrypt
import psycopg2
from psycopg2.extras import RealDictCursor
from fastapi import FastAPI, Header, HTTPException, status
from fastapi.responses import JSONResponse, Response
from prometheus_client import CONTENT_TYPE_LATEST, Counter, Histogram, generate_latest
from pydantic import BaseModel, EmailStr, Field, field_validator

app = FastAPI(title="User Service", version="1.0.0")

REQUEST_COUNT = Counter("user_requests_total", "Total requests", ["method", "endpoint", "status"])
REQUEST_DURATION = Histogram("user_request_duration_seconds", "Request duration")
USERS_REGISTERED = Counter("users_registered_total", "Total users registered")

PASSWORD_PATTERN = re.compile(r"^(?=.*[A-Za-z])(?=.*\d).{8,128}$")


def require_env(name: str) -> str:
    value = os.getenv(name)
    if value is None or value == "":
        raise RuntimeError(f"Environment variable {name} is required")
    return value


INTERNAL_SERVICE_TOKEN = require_env("USER_SERVICE_INTERNAL_TOKEN")
DB_CONFIG = {
    "host": require_env("DB_HOST"),
    "port": int(require_env("DB_PORT")),
    "database": require_env("DB_NAME"),
    "user": require_env("DB_USER"),
    "password": require_env("DB_PASSWORD"),
}


def get_db_connection():
    return psycopg2.connect(**DB_CONFIG)


def get_db_connection_or_503():
    try:
        return get_db_connection()
    except psycopg2.Error as exc:
        raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail="Database connection failed") from exc


def init_db() -> None:
    connection = get_db_connection()
    try:
        with connection:
            with connection.cursor() as cursor:
                cursor.execute(
                    """
                    CREATE TABLE IF NOT EXISTS users (
                        id SERIAL PRIMARY KEY,
                        username VARCHAR(50) NOT NULL,
                        email VARCHAR(255) NOT NULL,
                        password_hash VARCHAR(255) NOT NULL,
                        full_name VARCHAR(100) NOT NULL,
                        role VARCHAR(50) NOT NULL,
                        created_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP
                    )
                    """
                )
                cursor.execute(
                    "CREATE UNIQUE INDEX IF NOT EXISTS ux_users_username_lower ON users ((LOWER(username)))"
                )
                cursor.execute(
                    "CREATE UNIQUE INDEX IF NOT EXISTS ux_users_email_lower ON users ((LOWER(email)))"
                )
    finally:
        connection.close()


def hash_password(password: str) -> str:
    return bcrypt.hashpw(password.encode("utf-8"), bcrypt.gensalt()).decode("utf-8")


class BaseRegistrationPayload(BaseModel):
    username: str = Field(min_length=3, max_length=50, pattern=r"^[A-Za-z0-9_.-]+$")
    email: EmailStr
    password: str = Field(min_length=8, max_length=128)

    @field_validator("username")
    @classmethod
    def normalize_username(cls, value: str) -> str:
        return value.strip()

    @field_validator("password")
    @classmethod
    def validate_password(cls, value: str) -> str:
        if not PASSWORD_PATTERN.match(value):
            raise ValueError("Password must contain letters and numbers and be at least 8 characters long")
        return value


class UserCreate(BaseRegistrationPayload):
    full_name: Optional[str] = Field(default=None, max_length=100)
    role: str = Field(default="user", min_length=1, max_length=50)


class UserRegister(BaseRegistrationPayload):
    pass


class UserResponse(BaseModel):
    id: str
    username: str
    email: EmailStr
    full_name: str
    role: str


class UserRegistrationResponse(BaseModel):
    id: str
    username: str
    email: EmailStr


class UserAuthResponse(BaseModel):
    id: str
    username: str
    email: EmailStr
    password_hash: str
    full_name: str
    role: str


@app.middleware("http")
async def metrics_middleware(request, call_next):
    start_time = time.time()
    response = await call_next(request)
    duration = time.time() - start_time
    REQUEST_COUNT.labels(method=request.method, endpoint=request.url.path, status=response.status_code).inc()
    REQUEST_DURATION.observe(duration)
    return response


def map_user_row(row) -> Optional[dict]:
    if not row:
        return None
    return {
        "id": str(row["id"]),
        "username": row["username"],
        "email": row["email"],
        "password_hash": row["password_hash"],
        "full_name": row["full_name"],
        "role": row["role"],
    }


def to_public_user(user: dict) -> dict:
    return {
        "id": user["id"],
        "username": user["username"],
        "email": user["email"],
        "full_name": user["full_name"],
        "role": user["role"],
    }


def to_registration_response(user: dict) -> dict:
    return {"id": user["id"], "username": user["username"], "email": user["email"]}


def find_user_by_id(user_id: str) -> Optional[dict]:
    connection = get_db_connection_or_503()
    try:
        with connection.cursor(cursor_factory=RealDictCursor) as cursor:
            cursor.execute(
                "SELECT id, username, email, password_hash, full_name, role FROM users WHERE id = %s",
                (user_id,),
            )
            row = cursor.fetchone()
    finally:
        connection.close()
    return map_user_row(row)


def find_user_by_username(username: str) -> Optional[dict]:
    connection = get_db_connection_or_503()
    try:
        with connection.cursor(cursor_factory=RealDictCursor) as cursor:
            cursor.execute(
                "SELECT id, username, email, password_hash, full_name, role FROM users WHERE LOWER(username) = LOWER(%s)",
                (username,),
            )
            row = cursor.fetchone()
    finally:
        connection.close()
    return map_user_row(row)


def find_user_by_email(email: str) -> Optional[dict]:
    connection = get_db_connection_or_503()
    try:
        with connection.cursor(cursor_factory=RealDictCursor) as cursor:
            cursor.execute(
                "SELECT id, username, email, password_hash, full_name, role FROM users WHERE LOWER(email) = LOWER(%s)",
                (email,),
            )
            row = cursor.fetchone()
    finally:
        connection.close()
    return map_user_row(row)


def list_users() -> List[dict]:
    connection = get_db_connection_or_503()
    try:
        with connection.cursor(cursor_factory=RealDictCursor) as cursor:
            cursor.execute("SELECT id, username, email, password_hash, full_name, role FROM users ORDER BY id ASC")
            rows = cursor.fetchall()
    finally:
        connection.close()
    return [map_user_row(row) for row in rows]


def ensure_internal_request(token: Optional[str]) -> None:
    if not token or not hmac.compare_digest(token, INTERNAL_SERVICE_TOKEN):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Forbidden")


def create_user_record(
    username: str,
    email: str,
    password: str,
    full_name: Optional[str] = None,
    role: str = "user",
) -> dict:
    if find_user_by_username(username):
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Username already exists")
    if find_user_by_email(email):
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Email already exists")

    connection = get_db_connection_or_503()
    try:
        with connection:
            with connection.cursor(cursor_factory=RealDictCursor) as cursor:
                cursor.execute(
                    """
                    INSERT INTO users (username, email, password_hash, full_name, role, created_at)
                    VALUES (%s, %s, %s, %s, %s, %s)
                    RETURNING id, username, email, password_hash, full_name, role
                    """,
                    (username, email, hash_password(password), full_name or username, role, datetime.utcnow()),
                )
                row = cursor.fetchone()
    finally:
        connection.close()

    USERS_REGISTERED.inc()
    return map_user_row(row)


@app.on_event("startup")
async def startup_event():
    init_db()


@app.get("/health")
def health_check():
    try:
        connection = get_db_connection()
        with connection.cursor() as cursor:
            cursor.execute("SELECT 1")
        connection.close()
        return {
            "status": "healthy",
            "service": "user-service",
            "database": "connected",
            "timestamp": datetime.utcnow().isoformat(),
        }
    except psycopg2.Error:
        return JSONResponse(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            content={
                "status": "unhealthy",
                "service": "user-service",
                "database": "disconnected",
                "timestamp": datetime.utcnow().isoformat(),
            },
        )


@app.get("/users", response_model=List[UserResponse])
def get_users():
    return [to_public_user(user) for user in list_users()]


@app.get("/users/by-username/{username}", response_model=UserAuthResponse)
def get_user_by_username(
    username: str,
    x_internal_service_token: Optional[str] = Header(default=None, alias="X-Internal-Service-Token"),
):
    ensure_internal_request(x_internal_service_token)
    user = find_user_by_username(username)
    if not user:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="User not found")
    return user


@app.get("/users/by-email/{email}", response_model=UserAuthResponse)
def get_user_by_email(
    email: str,
    x_internal_service_token: Optional[str] = Header(default=None, alias="X-Internal-Service-Token"),
):
    ensure_internal_request(x_internal_service_token)
    user = find_user_by_email(email)
    if not user:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="User not found")
    return user


@app.get("/users/{user_id}", response_model=UserResponse)
def get_user(user_id: str):
    user = find_user_by_id(user_id)
    if not user:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="User not found")
    return to_public_user(user)


@app.post("/users", response_model=UserResponse, status_code=status.HTTP_201_CREATED)
def create_user(
    user: UserCreate,
    x_internal_service_token: Optional[str] = Header(default=None, alias="X-Internal-Service-Token"),
):
    ensure_internal_request(x_internal_service_token)
    created_user = create_user_record(
        username=user.username,
        email=str(user.email),
        password=user.password,
        full_name=user.full_name,
        role=user.role,
    )
    return to_public_user(created_user)


@app.post("/users/register", response_model=UserRegistrationResponse, status_code=status.HTTP_201_CREATED)
def register_user(user: UserRegister):
    created_user = create_user_record(
        username=user.username,
        email=str(user.email),
        password=user.password,
    )
    return to_registration_response(created_user)


@app.get("/users/{user_id}/profile")
def get_user_profile(user_id: str):
    user = find_user_by_id(user_id)
    if not user:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="User not found")
    return {
        "user": to_public_user(user),
        "orders_count": 0,
        "member_since": "2024-01-01",
        "preferences": {"theme": "dark", "notifications": True},
    }


@app.post("/users/{user_id}/message")
def send_message(user_id: str, message: dict):
    user = find_user_by_id(user_id)
    if not user:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="User not found")
    return {
        "message_id": f"msg_{int(time.time())}",
        "user_id": user_id,
        "content": message.get("content", ""),
        "timestamp": datetime.utcnow().isoformat(),
        "status": "delivered",
    }


@app.get("/metrics")
def metrics():
    return Response(content=generate_latest(), media_type=CONTENT_TYPE_LATEST)


if __name__ == "__main__":
    import uvicorn

    uvicorn.run(app, host="0.0.0.0", port=8000)
