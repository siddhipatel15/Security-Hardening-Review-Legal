"""Top-level API v1 router aggregating domain routers."""

from fastapi import APIRouter

from app.api.v1 import health, inventory, orders, reservations

api_router = APIRouter(prefix="/api/v1")
api_router.include_router(inventory.router)
api_router.include_router(orders.router)
api_router.include_router(reservations.router)
api_router.include_router(health.router, include_in_schema=False)
