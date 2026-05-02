from fastapi import FastAPI

from app.api.routes.evaluations import router as evaluation_router
from app.api.routes.competitions import router as competition_router
from app.api.routes.health import router as health_router
from app.api.routes.members import router as member_router
from app.api.routes.opportunities import router as opportunity_router
from app.api.routes.philosophy import router as philosophy_router
from app.api.routes.projects import router as project_router
from app.api.routes.proposals import router as proposal_router
from app.api.routes.search import router as search_router
from app.api.routes.sessions import router as session_router
from app.api.routes.suggestions import router as suggestion_router
from app.core.config import get_settings

settings = get_settings()

app = FastAPI(title=settings.project_name)
app.include_router(health_router, prefix=settings.api_v1_prefix)
app.include_router(competition_router, prefix=settings.api_v1_prefix)
app.include_router(opportunity_router, prefix=settings.api_v1_prefix)
app.include_router(project_router, prefix=settings.api_v1_prefix)
app.include_router(evaluation_router, prefix=settings.api_v1_prefix)
app.include_router(member_router, prefix=settings.api_v1_prefix)
app.include_router(philosophy_router, prefix=settings.api_v1_prefix)
app.include_router(proposal_router, prefix=settings.api_v1_prefix)
app.include_router(search_router, prefix=settings.api_v1_prefix)
app.include_router(session_router, prefix=settings.api_v1_prefix)
app.include_router(suggestion_router, prefix=settings.api_v1_prefix)


@app.get("/", tags=["meta"])
def read_root() -> dict[str, str]:
    return {
        "project": settings.project_name,
        "status": "bootstrapped",
    }
