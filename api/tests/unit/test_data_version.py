"""Review B.10: the public cache's version moves on a write a public answer reads, not on
a sign-in's bookkeeping."""

from sqlalchemy import select

from app.cache import data_version
from app.db import SessionLocal
from app.models import AuditLog, Club
from app.models.auth import User
from app.models.base import utcnow


async def test_bookkeeping_leaves_the_version_alone_a_change_moves_it(seeded):
    async with SessionLocal() as session:
        before = data_version()
        session.add(AuditLog(entity_type="club", entity_id=1, action="viewed"))
        user = (await session.scalars(select(User).limit(1))).one()
        user.last_login_at = utcnow()
        await session.commit()
        assert data_version() == before

        club = (await session.scalars(select(Club).limit(1))).one()
        club.city = f"{club.city or ''}x"
        await session.commit()
        assert data_version() != before

        moved = data_version()
        user.last_login_at = utcnow()
        user.is_active = user.is_active  # no change
        await session.commit()
        assert data_version() == moved
