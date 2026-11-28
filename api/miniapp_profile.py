"""Profile totals and shared generation leaderboard; set contents stay private."""
import hmac
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, Header, HTTPException
from pydantic import BaseModel, field_validator
from sqlalchemy import case, func, select

from api.miniapp_auth import TelegramUser, current_user
from api.miniapp_models import MiniAppMember, MiniAppSet
from config.settings import get_settings
from database.db import SessionLocal

router = APIRouter(prefix="/miniapp-api")


class SubscriptionSync(BaseModel):
    user_id: int
    expires_at: datetime

    @field_validator("expires_at")
    @classmethod
    def require_timezone(cls, value: datetime) -> datetime:
        if value.tzinfo is None:
            raise ValueError("expires_at must include a timezone")
        return value.astimezone(timezone.utc)


async def remember_member(session, user):
    if user.id <= 0:
        return
    await upsert_member(session, user.id, user.first_name[:128])


async def upsert_member(session, user_id: int, first_name: str, expires_at=None) -> None:
    dialect = session.bind.dialect.name
    if dialect == "sqlite":
        from sqlalchemy.dialects.sqlite import insert
    elif dialect == "postgresql":
        from sqlalchemy.dialects.postgresql import insert
    else:
        raise RuntimeError(f"Unsupported database dialect for member upsert: {dialect}")

    values = {"user_id": user_id, "first_name": first_name[:128]}
    updates = {"first_name": first_name[:128]}
    if expires_at is not None:
        values["subscription_expires_at"] = expires_at
        updates["subscription_expires_at"] = expires_at
    statement = insert(MiniAppMember).values(**values).on_conflict_do_update(
        index_elements=[MiniAppMember.user_id], set_=updates,
    )
    await session.execute(statement)


async def profile_data(session, user_id, local=False):
    subscription_exempt = user_id in get_settings().admin_user_ids
    member = await session.get(MiniAppMember, user_id)
    expires_at = member.subscription_expires_at if member and not subscription_exempt else None
    if expires_at and expires_at.tzinfo is None:
        expires_at = expires_at.replace(tzinfo=timezone.utc)
    totals = (await session.execute(select(
        func.count(MiniAppSet.id), func.coalesce(func.sum(MiniAppSet.total_duration_sec), 0),
        func.coalesce(func.sum(case((MiniAppSet.favorite.is_(True), 1), else_=0)), 0)
    ).where(MiniAppSet.user_id == user_id))).one()
    genres = (await session.execute(select(MiniAppSet.genre, func.count().label("n"))
                                    .where(MiniAppSet.user_id == user_id).group_by(MiniAppSet.genre)
                                    .order_by(func.count().desc(), MiniAppSet.genre))).all()
    counts = select(MiniAppSet.user_id.label("uid"), func.count().label("generations"))\
        .where(MiniAppSet.user_id > 0).group_by(MiniAppSet.user_id).subquery()
    ranked = select(counts.c.uid, counts.c.generations,
                    func.rank().over(order_by=counts.c.generations.desc()).label("place")).subquery()
    ranked_names = select(ranked, MiniAppMember.first_name).outerjoin(
        MiniAppMember, MiniAppMember.user_id == ranked.c.uid)
    top = (await session.execute(ranked_names.order_by(ranked.c.place, ranked.c.uid).limit(20))).all()
    own = (await session.execute(ranked_names.where(ranked.c.uid == user_id))).first() if not local else None
    participants = await session.scalar(select(func.count()).select_from(counts))

    def entry(row):
        return {"name": row.first_name or "Участник пула", "generations": row.generations,
                "rank": row.place, "is_me": row.uid == user_id}

    return {"stats": {"generations": totals[0], "minutes": round(totals[1] / 60), "favorites": totals[2],
                      "favorite_genre": genres[0][0] if genres else None},
            "leaderboard": [entry(row) for row in top] if not local else [],
            "me": entry(own) if own else None,
            "participants": participants if not local else 0, "local": local,
            "subscription": {"expires_at": expires_at.isoformat() if expires_at else None,
                             "exempt": subscription_exempt}}


@router.get("/profile")
async def profile(user: TelegramUser = Depends(current_user)):
    async with SessionLocal() as session:
        await remember_member(session, user)
        await session.commit()
        return await profile_data(session, user.id, get_settings().miniapp_local)


@router.post("/internal/subscription")
async def sync_subscription(payload: SubscriptionSync, token: str = Header(default="", alias="X-Subscription-Sync-Token")):
    expected = get_settings().subscription_sync_token
    if not expected or not hmac.compare_digest(token, expected):
        raise HTTPException(401, "Unauthorized")
    async with SessionLocal() as session:
        await upsert_member(session, payload.user_id, "Участник", payload.expires_at)
        await session.commit()
    return {"ok": True, "user_id": payload.user_id, "expires_at": payload.expires_at.isoformat()}
