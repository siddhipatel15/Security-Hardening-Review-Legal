"""Top-level API v1 router aggregating domain and security routers."""

from fastapi import APIRouter

from app.api.v1 import audit, auth, health, inventory, orders, reservations, users

api_router = APIRouter(prefix="/api/v1")
api_router.include_router(auth.router)
api_router.include_router(users.router)
api_router.include_router(audit.router)
api_router.include_router(inventory.router)
api_router.include_router(orders.router)
api_router.include_router(reservations.router)
api_router.include_router(health.router, include_in_schema=False)
