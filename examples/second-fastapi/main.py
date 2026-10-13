"""Run uvicorn main:app --port 8001 after installing ../../backend."""
from typing import Annotated

from fastapi import Depends

from app.config.settings import Settings
from app.domain.models import User
from app.main import create_app
from app.presentation.api import require_permission

app = create_app(Settings())


@app.get("/invoices")
async def invoices(user: Annotated[User, Depends(require_permission("invoices:read"))]) -> dict[str, str]:
    return {"owner": user.id, "message": "Your invoice application is protected."}
