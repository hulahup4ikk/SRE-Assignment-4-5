from fastapi import FastAPI, HTTPException
from pydantic import BaseModel
from typing import List, Optional
from datetime import datetime
from prometheus_client import Counter, Histogram, generate_latest, CONTENT_TYPE_LATEST
from fastapi.responses import Response
import time

app = FastAPI(title="Product Service", version="1.0.0")

REQUEST_COUNT = Counter('product_requests_total', 'Total requests', ['method', 'endpoint', 'status'])
REQUEST_DURATION = Histogram('product_request_duration_seconds', 'Request duration')
PRODUCTS_TOTAL = Counter('products_total', 'Total products in catalog')

@app.middleware("http")
async def metrics_middleware(request, call_next):
    start_time = time.time()
    response = await call_next(request)
    duration = time.time() - start_time
    REQUEST_COUNT.labels(method=request.method, endpoint=request.url.path, status=response.status_code).inc()
    REQUEST_DURATION.observe(duration)
    return response

products_db = [
    {"id": 1, "name": "Laptop Pro X1", "description": "High-performance laptop", "price": 1299.99, "stock": 50, "category": "Electronics"},
    {"id": 2, "name": "Wireless Mouse", "description": "Ergonomic wireless mouse", "price": 29.99, "stock": 200, "category": "Accessories"},
    {"id": 3, "name": "USB-C Hub", "description": "7-in-1 USB-C hub", "price": 59.99, "stock": 100, "category": "Accessories"},
    {"id": 4, "name": "Mechanical Keyboard", "description": "RGB mechanical keyboard", "price": 149.99, "stock": 75, "category": "Accessories"},
    {"id": 5, "name": "4K Monitor", "description": "27-inch 4K UHD monitor", "price": 399.99, "stock": 30, "category": "Electronics"},
]

class Product(BaseModel):
    id: int
    name: str
    description: str
    price: float
    stock: int
    category: str

class ProductCreate(BaseModel):
    name: str
    description: str
    price: float
    stock: int
    category: str

@app.get("/health")
def health_check():
    return {"status": "healthy", "service": "product-service", "timestamp": datetime.utcnow().isoformat()}

@app.get("/products", response_model=List[Product])
def get_products(category: Optional[str] = None, skip: int = 0, limit: int = 100):
    result = products_db
    if category:
        result = [p for p in result if p["category"] == category]
    return result[skip:skip + limit]

@app.get("/products/{product_id}", response_model=Product)
def get_product(product_id: int):
    product = next((p for p in products_db if p["id"] == product_id), None)
    if not product:
        raise HTTPException(status_code=404, detail="Product not found")
    return product

@app.post("/products", response_model=Product)
def create_product(product: ProductCreate):
    new_id = max(p["id"] for p in products_db) + 1
    new_product = {**product.dict(), "id": new_id}
    products_db.append(new_product)
    PRODUCTS_TOTAL.inc()
    return new_product

@app.get("/products/{product_id}/stock")
def check_stock(product_id: int):
    product = next((p for p in products_db if p["id"] == product_id), None)
    if not product:
        raise HTTPException(status_code=404, detail="Product not found")
    return {"product_id": product_id, "stock": product["stock"], "available": product["stock"] > 0}

@app.get("/metrics")
def metrics():
    return Response(content=generate_latest(), media_type=CONTENT_TYPE_LATEST)

if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=8000)
