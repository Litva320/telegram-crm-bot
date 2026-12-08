from app.features.admin.router import router as admin_router
from app.features.calls.router import router as calls_router
from app.features.cards.actions_router import router as cards_actions_router
from app.features.cards.create_router import router as cards_create_router
from app.features.cards.list_router import router as cards_list_router
from app.features.operators.router import router as operators_router
from app.features.reports.router import router as reports_router
from app.shared.router import router as shared_router

routers = (
    shared_router,
    operators_router,
    reports_router,
    cards_list_router,
    cards_create_router,
    cards_actions_router,
    calls_router,
    admin_router,
)

__all__ = ["routers"]
