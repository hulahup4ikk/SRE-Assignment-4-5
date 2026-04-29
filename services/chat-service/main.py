import os
import time
import uuid
from datetime import datetime
from typing import List, Optional

import httpx
import psycopg2
from psycopg2.extras import RealDictCursor
from fastapi import Depends, FastAPI, HTTPException, Query, status
from fastapi.responses import JSONResponse, Response
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from prometheus_client import CONTENT_TYPE_LATEST, Counter, Histogram, generate_latest
from pydantic import BaseModel, Field

app = FastAPI(title="Chat Service", version="1.0.0")

REQUEST_COUNT = Counter("chat_requests_total", "Total requests", ["method", "endpoint", "status"])
REQUEST_DURATION = Histogram("chat_request_duration_seconds", "Request duration")
MESSAGES_SENT = Counter("chat_messages_sent_total", "Total messages sent")

security = HTTPBearer()


def require_env(name: str) -> str:
    value = os.getenv(name)
    if value is None or value == "":
        raise RuntimeError(f"Environment variable {name} is required")
    return value


USER_SERVICE_URL = require_env("USER_SERVICE_URL")
USER_SERVICE_TIMEOUT_SECONDS = float(require_env("USER_SERVICE_TIMEOUT_SECONDS"))
AUTH_SERVICE_URL = require_env("AUTH_SERVICE_URL")
AUTH_SERVICE_TIMEOUT_SECONDS = float(require_env("AUTH_SERVICE_TIMEOUT_SECONDS"))
CHAT_HISTORY_LIMIT = int(require_env("CHAT_HISTORY_LIMIT"))
DB_CONFIG = {
    "host": require_env("DB_HOST"),
    "port": int(require_env("DB_PORT")),
    "database": require_env("DB_NAME"),
    "user": require_env("DB_USER"),
    "password": require_env("DB_PASSWORD"),
}


class MessageCreate(BaseModel):
    receiver_id: str = Field(min_length=1, max_length=100)
    content: str = Field(min_length=1, max_length=2000)
    sender_id: Optional[str] = Field(default=None, min_length=1, max_length=100)


class ChatMessage(BaseModel):
    id: str
    sender_id: str
    receiver_id: str
    content: str
    timestamp: str
    created_at: str
    status: str


class MessagesResponse(BaseModel):
    user_id: str
    messages: List[ChatMessage]


class ConversationResponse(BaseModel):
    participants: List[str]
    messages: List[ChatMessage]


class VerifiedToken(BaseModel):
    valid: bool
    username: str
    user_id: str
    email: str
    role: str


@app.middleware("http")
async def metrics_middleware(request, call_next):
    start_time = time.time()
    response = await call_next(request)
    duration = time.time() - start_time
    REQUEST_COUNT.labels(method=request.method, endpoint=request.url.path, status=response.status_code).inc()
    REQUEST_DURATION.observe(duration)
    return response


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
                    CREATE TABLE IF NOT EXISTS messages (
                        id VARCHAR(64) PRIMARY KEY,
                        sender_id VARCHAR(100) NOT NULL,
                        receiver_id VARCHAR(100) NOT NULL,
                        content TEXT NOT NULL,
                        created_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
                        status VARCHAR(50) NOT NULL
                    )
                    """
                )
                cursor.execute(
                    """
                    CREATE INDEX IF NOT EXISTS idx_messages_sender_receiver_created_at
                    ON messages (sender_id, receiver_id, created_at)
                    """
                )
                cursor.execute(
                    """
                    CREATE INDEX IF NOT EXISTS idx_messages_receiver_sender_created_at
                    ON messages (receiver_id, sender_id, created_at)
                    """
                )
    finally:
        connection.close()


def map_message(row) -> dict:
    created_at = row["created_at"]
    if isinstance(created_at, datetime):
        created_at = created_at.isoformat()
    return {
        "id": row["id"],
        "sender_id": row["sender_id"],
        "receiver_id": row["receiver_id"],
        "content": row["content"],
        "timestamp": created_at,
        "created_at": created_at,
        "status": row["status"],
    }


def get_verified_token(credentials: HTTPAuthorizationCredentials = Depends(security)) -> VerifiedToken:
    try:
        with httpx.Client(timeout=AUTH_SERVICE_TIMEOUT_SECONDS) as client:
            response = client.get(
                f"{AUTH_SERVICE_URL}/verify",
                headers={"Authorization": f"Bearer {credentials.credentials}"},
            )
    except httpx.RequestError as exc:
        raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail="Auth service unavailable") from exc

    if response.status_code == status.HTTP_401_UNAUTHORIZED:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid token")

    if response.status_code != status.HTTP_200_OK:
        raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail="Auth service unavailable")

    token = VerifiedToken.model_validate(response.json())
    if not token.valid:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid token")
    return token


def get_user(user_id: str, not_found_detail: str) -> dict:
    try:
        with httpx.Client(timeout=USER_SERVICE_TIMEOUT_SECONDS) as client:
            response = client.get(f"{USER_SERVICE_URL}/users/{user_id}")
    except httpx.RequestError as exc:
        raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail="User service unavailable") from exc

    if response.status_code == status.HTTP_404_NOT_FOUND:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=not_found_detail)

    if response.status_code != status.HTTP_200_OK:
        raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail="User service unavailable")

    return response.json()


def authorize_participant(current_user: VerifiedToken, participant_ids: set[str]) -> None:
    if current_user.role == "admin":
        return

    if current_user.user_id not in participant_ids:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Forbidden")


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
            "service": "chat-service",
            "database": "connected",
            "timestamp": datetime.utcnow().isoformat(),
        }
    except psycopg2.Error:
        return JSONResponse(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            content={
                "status": "unhealthy",
                "service": "chat-service",
                "database": "disconnected",
                "timestamp": datetime.utcnow().isoformat(),
            },
        )


@app.post("/messages", response_model=ChatMessage, status_code=status.HTTP_201_CREATED)
def send_message(message: MessageCreate, current_user: VerifiedToken = Depends(get_verified_token)):
    sender_id = current_user.user_id
    if message.sender_id and message.sender_id != sender_id:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Sender does not match authenticated user")

    content = message.content.strip()
    if not content:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail="Message content cannot be empty")

    get_user(sender_id, "Sender not found")
    get_user(message.receiver_id, "Receiver not found")

    connection = get_db_connection_or_503()
    try:
        with connection:
            with connection.cursor(cursor_factory=RealDictCursor) as cursor:
                cursor.execute(
                    """
                    INSERT INTO messages (id, sender_id, receiver_id, content, status)
                    VALUES (%s, %s, %s, %s, %s)
                    RETURNING id, sender_id, receiver_id, content, created_at, status
                    """,
                    (f"msg_{uuid.uuid4().hex}", sender_id, message.receiver_id, content, "delivered"),
                )
                row = cursor.fetchone()
    finally:
        connection.close()

    MESSAGES_SENT.inc()
    return map_message(row)


@app.get("/messages/{user_id}", response_model=MessagesResponse)
def get_user_messages(
    user_id: str,
    limit: int = Query(default=CHAT_HISTORY_LIMIT, ge=1, le=500),
    current_user: VerifiedToken = Depends(get_verified_token),
):
    authorize_participant(current_user, {user_id})
    get_user(user_id, "User not found")

    connection = get_db_connection_or_503()
    try:
        with connection.cursor(cursor_factory=RealDictCursor) as cursor:
            cursor.execute(
                """
                SELECT id, sender_id, receiver_id, content, created_at, status
                FROM messages
                WHERE sender_id = %s OR receiver_id = %s
                ORDER BY created_at DESC
                LIMIT %s
                """,
                (user_id, user_id, limit),
            )
            rows = cursor.fetchall()
    finally:
        connection.close()

    return {"user_id": user_id, "messages": [map_message(row) for row in rows]}


@app.get("/conversations/{user1_id}/{user2_id}", response_model=ConversationResponse)
def get_conversation(
    user1_id: str,
    user2_id: str,
    limit: int = Query(default=CHAT_HISTORY_LIMIT, ge=1, le=500),
    current_user: VerifiedToken = Depends(get_verified_token),
):
    authorize_participant(current_user, {user1_id, user2_id})
    get_user(user1_id, "User not found")
    get_user(user2_id, "User not found")

    connection = get_db_connection_or_503()
    try:
        with connection.cursor(cursor_factory=RealDictCursor) as cursor:
            cursor.execute(
                """
                SELECT id, sender_id, receiver_id, content, created_at, status
                FROM messages
                WHERE (sender_id = %s AND receiver_id = %s)
                   OR (sender_id = %s AND receiver_id = %s)
                ORDER BY created_at DESC
                LIMIT %s
                """,
                (user1_id, user2_id, user2_id, user1_id, limit),
            )
            rows = cursor.fetchall()
    finally:
        connection.close()

    messages = [map_message(row) for row in reversed(rows)]
    return {"participants": [user1_id, user2_id], "messages": messages}


@app.get("/metrics")
def metrics():
    return Response(content=generate_latest(), media_type=CONTENT_TYPE_LATEST)


if __name__ == "__main__":
    import uvicorn

    uvicorn.run(app, host="0.0.0.0", port=8000)
