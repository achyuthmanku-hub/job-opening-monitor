import logging

from fastapi import FastAPI

from api.auth import auth_enabled
from api.routes import (
    auth,
    companies,
    health,
    insights,
    jobs,
    operations,
    profiles,
    tasks,
    tracker,
    ui,
)

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(levelname)s %(name)s %(message)s",
)
logger = logging.getLogger(__name__)

app = FastAPI(
    title="Job Intelligence Monitor",
    description=(
        "Upload a resume, get personalized job matches from a shared Fortune 500 / ATS job pool."
    ),
    version="0.7.0",
)


@app.on_event("startup")
def warn_if_auth_disabled() -> None:
    if not auth_enabled():
        logger.warning(
            "API_AUTH_ENABLED is false — every write endpoint is unauthenticated. "
            "Use this only for local development."
        )


app.include_router(health.router)
app.include_router(insights.router)
app.include_router(tracker.router)
app.include_router(auth.router)
app.include_router(companies.router)
app.include_router(jobs.router)
app.include_router(operations.router)
app.include_router(profiles.router)
app.include_router(tasks.router)
app.include_router(ui.router)
