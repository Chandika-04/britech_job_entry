from fastapi import APIRouter

from app.api.routes.customers import router as customers_router
from app.api.routes.health import router as health_router
from app.api.routes.operations import router as operations_router
from app.api.routes.po import router as po_router
from app.api.routes.settings import router as settings_router
from app.api.routes.shopkeeper import router as shopkeeper_router
from app.api.routes.upload import router as upload_router

api_router = APIRouter()
api_router.include_router(health_router)
api_router.include_router(upload_router)
api_router.include_router(po_router)
api_router.include_router(shopkeeper_router)
api_router.include_router(operations_router)
api_router.include_router(settings_router)
api_router.include_router(customers_router)
