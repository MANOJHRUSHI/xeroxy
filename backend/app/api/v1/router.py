from fastapi import APIRouter

from app.api.v1 import admin, agent, auth, customer, owner, payments, shops

api_router = APIRouter()
api_router.include_router(auth.router)
api_router.include_router(shops.router)
api_router.include_router(customer.router)
api_router.include_router(payments.router)
api_router.include_router(agent.router)
api_router.include_router(owner.router)
api_router.include_router(admin.router)
