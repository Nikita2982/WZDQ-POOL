"""Record 30-day access expiry when a user joins the subscription channel."""
import logging
from datetime import timedelta
from html import escape
from zoneinfo import ZoneInfo

from aiogram import Bot, Router
from aiogram.exceptions import TelegramAPIError
from aiogram.types import ChatMemberUpdated

from api.miniapp_profile import upsert_member
from config.settings import get_settings
from database.db import SessionLocal
from subscription import ALLOWED_STATUSES, CHANNEL_ID, _normalize_channel_id

logger = logging.getLogger(__name__)
router = Router(name="subscription_events")


@router.chat_member()
async def record_subscription_start(event: ChatMemberUpdated) -> None:
    if event.chat.id != _normalize_channel_id(CHANNEL_ID):
        return

    previous_status = event.old_chat_member.status
    current_member = event.new_chat_member
    if previous_status in ALLOWED_STATUSES or current_member.status != "member":
        return

    user = current_member.user
    settings = get_settings()
    if user.is_bot or user.id in settings.admin_user_ids:
        return

    expires_at = event.date + timedelta(days=30)
    async with SessionLocal() as session:
        await upsert_member(session, user.id, user.first_name or "Участник", expires_at)
        await session.commit()

    logger.info("Recorded 30-day channel access for user_id=%s", user.id)
    try:
        member_count = await event.bot.get_chat_member_count(event.chat.id)
    except TelegramAPIError:
        member_count = None
    name = f"@{escape(user.username)}" if user.username else escape(user.first_name or "Участник")
    expires_local = expires_at.astimezone(ZoneInfo("Europe/Moscow"))
    stats = f"Сейчас в канале: {member_count}.\n" if member_count is not None else ""
    message = (
        "➕ Новый участник канала доступа\n"
        f"Пользователь: {name} (ID {user.id})\n"
        f"Начало подписки: {event.date.astimezone(ZoneInfo('Europe/Moscow')).strftime('%d.%m.%Y %H:%M')} МСК\n"
        f"Окончание подписки: {expires_local.strftime('%d.%m.%Y %H:%M')} МСК\n"
        f"Сумма подписки: {settings.subscription_price_rub} ₽\n"
        f"{stats}"
    )
    if not settings.subscription_report_bot_token:
        logger.error("Dedicated subscription report bot is not configured; refusing to send via WZDQ bot")
        return
    report_bot = Bot(token=settings.subscription_report_bot_token)
    try:
        for admin_id in settings.subscription_report_admin_ids:
            if admin_id == user.id:
                continue
            try:
                await report_bot.send_message(chat_id=admin_id, text=message)
                logger.info("Subscription report sent via dedicated bot to admin_id=%s", admin_id)
            except TelegramAPIError:
                logger.exception("Could not send subscription report via dedicated bot to admin_id=%s", admin_id)
    finally:
        await report_bot.session.close()
