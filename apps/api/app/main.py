from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from app.core.settings import settings
from app.api.v1.routes import router as api_router
from app.api.v1.auth import router as auth_router
from app.api.v1.slots import router as slots_router

app = FastAPI(
    title=settings.project_name,
    version=settings.version,
)

# Add CORS middleware
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Include routers
app.include_router(api_router, prefix="/api/v1")
app.include_router(auth_router, prefix="/api")
app.include_router(slots_router, prefix="/api")

# Root health check
@app.get("/healthz")
async def root_health():
    return {"ok": True, "service": "api"}


if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host=settings.api_host, port=settings.api_port)
