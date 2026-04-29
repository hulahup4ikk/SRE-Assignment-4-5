import os
import re
import time
from datetime import datetime, timedelta

import bcrypt
import httpx
import jwt
from fastapi import Depends, FastAPI, HTTPException, status
from fastapi.responses import Response
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from prometheus_client import CONTENT_TYPE_LATEST, Counter, Histogram, generate_latest
from pydantic import BaseModel, EmailStr, Field, field_validator

app = FastAPI(title="Auth Service", version="1.0.0")

REQUEST_COUNT = Counter("auth_requests_total", "Total requests", ["method", "endpoint", "status"])
REQUEST_DURATION = Histogram("auth_request_duration_seconds", "Request duration")
ACTIVE_USERS = Counter("auth_active_users_total", "Total active users")

security = HTTPBearer()
PASSWORD_PATTERN = re.compile(r"^(?=.*[A-Za-z])(?=.*\d).{8,128}$")


def require_env(name: str) -> str:
    value = os.getenv(name)
    if value is None or value == "":
        raise RuntimeError(f"Environment variable {name} is required")
    return value


SECRET_KEY = require_env("AUTH_SECRET_KEY")
ALGORITHM = "HS256"
ACCESS_TOKEN_EXPIRE_MINUTES = int(require_env("ACCESS_TOKEN_EXPIRE_MINUTES"))
USER_SERVICE_URL = require_env("USER_SERVICE_URL")
USER_SERVICE_INTERNAL_TOKEN = require_env("USER_SERVICE_INTERNAL_TOKEN")
USER_SERVICE_TIMEOUT_SECONDS = float(require_env("USER_SERVICE_TIMEOUT_SECONDS"))


class UserLogin(BaseModel):
    username: str = Field(min_length=1, max_length=50)
    password: str = Field(min_length=1, max_length=128)


class UserRegister(BaseModel):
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


class TokenResponse(BaseModel):
    access_token: str
    token_type: str
    expires_in: int


class UserRegistrationResponse(BaseModel):
    id: str
    username: str
    email: EmailStr


class RegisterResponse(TokenResponse):
    user: UserRegistrationResponse


class InternalUser(BaseModel):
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


def user_service_headers() -> dict:
    return {"X-Internal-Service-Token": USER_SERVICE_INTERNAL_TOKEN}


def create_token(user_id: str, username: str, email: str, role: str) -> str:
    expire = datetime.utcnow() + timedelta(minutes=ACCESS_TOKEN_EXPIRE_MINUTES)
    return jwt.encode(
        {"sub": username, "user_id": user_id, "email": email, "role": role, "exp": expire},
        SECRET_KEY,
        algorithm=ALGORITHM,
    )


def get_internal_user(username: str) -> InternalUser | None:
    try:
        with httpx.Client(timeout=USER_SERVICE_TIMEOUT_SECONDS) as client:
            response = client.get(
                f"{USER_SERVICE_URL}/users/by-username/{username}",
                headers=user_service_headers(),
            )
    except httpx.RequestError as exc:
        raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail="User service unavailable") from exc

    if response.status_code == status.HTTP_404_NOT_FOUND:
        return None

    if response.status_code == status.HTTP_403_FORBIDDEN:
        raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail="User service unavailable")

    if response.status_code != status.HTTP_200_OK:
        raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail="User service unavailable")

    return InternalUser.model_validate(response.json())


def register_user_in_user_service(user: UserRegister) -> UserRegistrationResponse:
    try:
        with httpx.Client(timeout=USER_SERVICE_TIMEOUT_SECONDS) as client:
            response = client.post(
                f"{USER_SERVICE_URL}/users/register",
                json=user.model_dump(mode="json"),
            )
    except httpx.RequestError as exc:
        raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail="User service unavailable") from exc

    if response.status_code == status.HTTP_201_CREATED:
        return UserRegistrationResponse.model_validate(response.json())

    detail = "User registration failed"
    try:
        payload = response.json()
        detail = payload.get("detail", detail)
    except ValueError:
        pass

    if response.status_code in (status.HTTP_409_CONFLICT, status.HTTP_400_BAD_REQUEST, status.HTTP_422_UNPROCESSABLE_ENTITY):
        raise HTTPException(status_code=response.status_code, detail=detail)

    raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail="User service unavailable")


@app.get("/health")
def health_check():
    return {"status": "healthy", "service": "auth-service", "timestamp": datetime.utcnow().isoformat()}


@app.post("/login", response_model=TokenResponse)
def login(user: UserLogin):
    internal_user = get_internal_user(user.username)
    if not internal_user:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid credentials")

    if not bcrypt.checkpw(user.password.encode("utf-8"), internal_user.password_hash.encode("utf-8")):
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid credentials")

    token = create_token(
        user_id=internal_user.id,
        username=internal_user.username,
        email=str(internal_user.email),
        role=internal_user.role,
    )
    ACTIVE_USERS.inc()

    return {"access_token": token, "token_type": "bearer", "expires_in": ACCESS_TOKEN_EXPIRE_MINUTES * 60}


@app.post("/register", response_model=RegisterResponse, status_code=status.HTTP_201_CREATED)
def register(user: UserRegister):
    created_user = register_user_in_user_service(user)
    token = create_token(
        user_id=created_user.id,
        username=created_user.username,
        email=str(created_user.email),
        role="user",
    )
    ACTIVE_USERS.inc()

    return {
        "access_token": token,
        "token_type": "bearer",
        "expires_in": ACCESS_TOKEN_EXPIRE_MINUTES * 60,
        "user": created_user.model_dump(mode="json"),
    }


@app.get("/verify")
def verify_token(credentials: HTTPAuthorizationCredentials = Depends(security)):
    try:
        payload = jwt.decode(credentials.credentials, SECRET_KEY, algorithms=[ALGORITHM])
        return {
            "valid": True,
            "username": payload["sub"],
            "user_id": payload.get("user_id"),
            "email": payload.get("email"),
            "role": payload["role"],
        }
    except jwt.ExpiredSignatureError as exc:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Token expired") from exc
    except jwt.InvalidTokenError as exc:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid token") from exc


@app.get("/metrics")
def metrics():
    return Response(content=generate_latest(), media_type=CONTENT_TYPE_LATEST)


if __name__ == "__main__":
    import uvicorn

    uvicorn.run(app, host="0.0.0.0", port=8000)
