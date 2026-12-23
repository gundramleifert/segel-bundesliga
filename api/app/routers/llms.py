"""Story B-26: ``/llms.txt`` — the site described for an AI assistant (llmstxt.org),
generated from the published data (``app/services/llms.py``)."""

from __future__ import annotations

from fastapi import APIRouter, Depends
from fastapi.responses import PlainTextResponse
from sqlalchemy.ext.asyncio import AsyncSession

from app.db import get_session
from app.services import llms

router = APIRouter(tags=["public"])


@router.get(
    "/llms.txt",
    response_class=PlainTextResponse,
    summary="The site described for AI assistants (llmstxt.org)",
)
async def get_llms_txt(session: AsyncSession = Depends(get_session)) -> PlainTextResponse:
    """Published data only; markdown as llmstxt.org lays it out."""
    return PlainTextResponse(
        await llms.render(session), headers={"Cache-Control": "public, max-age=300"}
    )
