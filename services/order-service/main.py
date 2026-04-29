import os
import time
from datetime import datetime
from typing import List, Optional

import httpx
import psycopg2
from psycopg2.extras import RealDictCursor
from fastapi import Depends, FastAPI, HTTPException, status
from fastapi.responses import JSONResponse, Response
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from prometheus_client import CONTENT_TYPE_LATEST, Counter, Gauge, Histogram, generate_latest
from pydantic import BaseModel, Field

app = FastAPI(title="Order Service", version="1.0.0")

REQUEST_COUNT = Counter("order_requests_total", "Total requests", ["method", "endpoint", "status"])
REQUEST_DURATION = Histogram("order_request_duration_seconds", "Request duration")
ORDERS_CREATED = Counter("orders_created_total", "Total orders created")
DB_CONNECTION_ERRORS = Counter("order_db_connection_errors_total", "Total DB connection errors")
DB_CONNECTED = Gauge("order_database_connected", "Database connectivity status for the Order Service")

security = HTTPBearer()


def require_env(name: str) -> str:
    value = os.getenv(name)
    if value is None or value == "":
        raise RuntimeError(f"Environment variable {name} is required")
    return value


DB_CONFIG = {
    "host": require_env("DB_HOST"),
    "port": int(require_env("DB_PORT")),
    "database": require_env("DB_NAME"),
    "user": require_env("DB_USER"),
    "password": require_env("DB_PASSWORD"),
}
AUTH_SERVICE_URL = require_env("AUTH_SERVICE_URL")
AUTH_SERVICE_TIMEOUT_SECONDS = float(require_env("AUTH_SERVICE_TIMEOUT_SECONDS"))
PRODUCT_SERVICE_URL = require_env("PRODUCT_SERVICE_URL")
PRODUCT_SERVICE_TIMEOUT_SECONDS = float(require_env("PRODUCT_SERVICE_TIMEOUT_SECONDS"))


class VerifiedToken(BaseModel):
    valid: bool
    username: str
    user_id: str
    email: str
    role: str


class ProductSnapshot(BaseModel):
    id: int
    name: str
    description: str
    price: float
    stock: int
    category: str


class OrderItem(BaseModel):
    product_id: int = Field(gt=0)
    quantity: int = Field(gt=0)
    price: Optional[float] = None


class OrderCreate(BaseModel):
    user_id: Optional[str] = Field(default=None, min_length=1, max_length=100)
    items: List[OrderItem] = Field(min_length=1)


@app.middleware("http")
async def metrics_middleware(request, call_next):
    start_time = time.time()
    response = await call_next(request)
    duration = time.time() - start_time
    REQUEST_COUNT.labels(method=request.method, endpoint=request.url.path, status=response.status_code).inc()
    REQUEST_DURATION.observe(duration)
    return response


def get_db_connection():
    try:
        connection = psycopg2.connect(**DB_CONFIG)
        DB_CONNECTED.set(1)
        return connection
    except psycopg2.Error as exc:
        DB_CONNECTED.set(0)
        DB_CONNECTION_ERRORS.inc()
        raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail="Database connection failed") from exc


def init_db():
    try:
        connection = psycopg2.connect(**DB_CONFIG)
        DB_CONNECTED.set(1)
    except psycopg2.Error as exc:
        DB_CONNECTED.set(0)
        DB_CONNECTION_ERRORS.inc()
        print(f"Database initialization failed: {exc}")
        return

    try:
        with connection:
            with connection.cursor() as cursor:
                cursor.execute(
                    """
                    CREATE TABLE IF NOT EXISTS orders (
                        id SERIAL PRIMARY KEY,
                        user_id VARCHAR(100) NOT NULL,
                        product_id INTEGER NOT NULL,
                        quantity INTEGER NOT NULL,
                        unit_price DECIMAL(10,2) NOT NULL,
                        total_price DECIMAL(10,2) NOT NULL,
                        status VARCHAR(50) DEFAULT 'pending',
                        created_at TIMESTAMPTZ DEFAULT CURRENT_TIMESTAMP
                    )
                    """
                )
                cursor.execute(
                    "ALTER TABLE orders ADD COLUMN IF NOT EXISTS unit_price DECIMAL(10,2) NOT NULL DEFAULT 0"
                )
    finally:
        connection.close()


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


def get_product(product_id: int) -> ProductSnapshot:
    try:
        with httpx.Client(timeout=PRODUCT_SERVICE_TIMEOUT_SECONDS) as client:
            response = client.get(f"{PRODUCT_SERVICE_URL}/products/{product_id}")
    except httpx.RequestError as exc:
        raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail="Product service unavailable") from exc

    if response.status_code == status.HTTP_404_NOT_FOUND:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Product not found")

    if response.status_code != status.HTTP_200_OK:
        raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail="Product service unavailable")

    return ProductSnapshot.model_validate(response.json())


def resolve_order_user_id(current_user: VerifiedToken, requested_user_id: Optional[str]) -> str:
    if current_user.role == "admin" and requested_user_id:
        return requested_user_id

    if requested_user_id and requested_user_id != current_user.user_id:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Cannot create an order for another user")

    return current_user.user_id


@app.on_event("startup")
async def startup():
    init_db()


@app.get("/health")
def health_check():
    try:
        connection = get_db_connection()
        connection.close()
        return {
            "status": "healthy",
            "service": "order-service",
            "database": "connected",
            "timestamp": datetime.utcnow().isoformat(),
        }
    except HTTPException:
        DB_CONNECTED.set(0)
        return JSONResponse(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            content={
                "status": "unhealthy",
                "service": "order-service",
                "database": "disconnected",
                "timestamp": datetime.utcnow().isoformat(),
            },
        )


@app.post("/orders")
def create_order(order: OrderCreate, current_user: VerifiedToken = Depends(get_verified_token)):
    resolved_user_id = resolve_order_user_id(current_user, order.user_id)
    connection = get_db_connection()
    created_orders = []

    try:
        with connection:
            with connection.cursor(cursor_factory=RealDictCursor) as cursor:
                for item in order.items:
                    product = get_product(item.product_id)
                    if item.quantity > product.stock:
                        raise HTTPException(
                            status_code=status.HTTP_409_CONFLICT,
                            detail=f"Insufficient stock for product {product.id}",
                        )

                    unit_price = round(product.price, 2)
                    total = round(item.quantity * unit_price, 2)
                    cursor.execute(
                        """
                        INSERT INTO orders (user_id, product_id, quantity, unit_price, total_price, status)
                        VALUES (%s, %s, %s, %s, %s, %s)
                        RETURNING id, user_id, product_id, quantity, unit_price, total_price, status, created_at
                        """,
                        (resolved_user_id, item.product_id, item.quantity, unit_price, total, "confirmed"),
                    )
                    created_orders.append(cursor.fetchone())
                    ORDERS_CREATED.inc()
    except HTTPException:
        connection.rollback()
        raise
    except Exception as exc:
        connection.rollback()
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail="Failed to create order") from exc
    finally:
        connection.close()

    return {"message": "Order created successfully", "orders": created_orders}


@app.get("/orders/{user_id}")
def get_user_orders(user_id: str, current_user: VerifiedToken = Depends(get_verified_token)):
    if current_user.role != "admin" and user_id != current_user.user_id:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Forbidden")

    connection = get_db_connection()
    try:
        with connection.cursor(cursor_factory=RealDictCursor) as cursor:
            cursor.execute(
                """
                SELECT id, user_id, product_id, quantity, unit_price, total_price, status, created_at
                FROM orders
                WHERE user_id = %s
                ORDER BY created_at DESC
                """,
                (user_id,),
            )
            orders = cursor.fetchall()
    except Exception as exc:
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail="Failed to fetch orders") from exc
    finally:
        connection.close()

    return {"user_id": user_id, "orders": orders}


@app.get("/metrics")
def metrics():
    return Response(content=generate_latest(), media_type=CONTENT_TYPE_LATEST)


if __name__ == "__main__":
    import uvicorn

    uvicorn.run(app, host="0.0.0.0", port=8000)
