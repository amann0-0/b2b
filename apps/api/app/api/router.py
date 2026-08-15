"""API router aggregation."""
from __future__ import annotations

from fastapi import APIRouter

from app.api.routes import (
    account,
    auth,
    datasets,
    exports,
    jobs,
    organizations,
    projects,
    records,
    reviews,
    rules,
)

api_router = APIRouter(prefix="/api/v1")
api_router.include_router(auth.router)
api_router.include_router(organizations.router)
api_router.include_router(projects.router)
api_router.include_router(datasets.router)
api_router.include_router(records.router)
api_router.include_router(rules.router)
api_router.include_router(jobs.router)
api_router.include_router(reviews.router)
api_router.include_router(exports.router)
api_router.include_router(account.router)

all_routers = [api_router]
