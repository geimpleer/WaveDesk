from __future__ import annotations

from dataclasses import dataclass

import pytz
from datetime import datetime

from playerokapi.enums import ChatStatuses, ChatTypes, ItemDealStatuses, UserTypes


def _role_ru(role) -> str:
    mapping = {
        UserTypes.USER: "Пользователь",
        UserTypes.MODERATOR: "Модератор",
        UserTypes.BOT: "Бот",
        UserTypes.CHECKER: "Проверяющий",
    }
    return mapping.get(role, "-")


def _fmt_dt(iso_dt: str | None) -> str:
    if not iso_dt:
        return "-"
    try:
        if iso_dt.endswith("Z"):
            iso_dt = iso_dt[:-1] + "+00:00"
        dt = datetime.fromisoformat(iso_dt).astimezone(pytz.timezone("Europe/Moscow"))
        return dt.strftime("%d.%m %H:%M:%S")
    except Exception:
        return str(iso_dt)


@dataclass
class MsgAccount:
    id: str
    username: str
    email: str
    role: str
    avatar_url: str
    rating: int | str
    reviews_count: int | str
    created_at: str


@dataclass
class MsgUser:
    id: str
    username: str
    role: str
    avatar_url: str
    is_online: str
    is_blocked: str
    rating: int | str
    reviews_count: int | str
    created_at: str


@dataclass
class MsgItem:
    id: str
    slug: str
    name: str
    description: str
    price: int | float | str
    raw_price: int | float | str
    game: str
    category: str


@dataclass
class MsgDeal:
    id: str
    status: str
    user: MsgUser | None
    item: MsgItem | None
    created_at: str
    completed_at: str


@dataclass
class MsgChat:
    id: str
    type: str
    status: str
    unread_messages_counter: int


def msg_account(data) -> MsgAccount | None:
    if not data:
        return None
    return MsgAccount(
        id=data.id or "-",
        username=data.username or "-",
        email=getattr(data, "email", None) or "-",
        role=_role_ru(getattr(data, "role", None)),
        avatar_url=getattr(data, "avatar_url", None) or "-",
        rating=getattr(data, "rating", None) or "-",
        reviews_count=getattr(data, "reviews_count", None) or "-",
        created_at=_fmt_dt(getattr(data, "created_at", None)),
    )


def msg_user(data) -> MsgUser | None:
    if not data:
        return None
    return MsgUser(
        id=data.id or "-",
        username=data.username or "-",
        role=_role_ru(getattr(data, "role", None)),
        avatar_url=getattr(data, "avatar_url", None) or "-",
        is_online="Онлайн" if getattr(data, "is_online", False) else "Оффлайн",
        is_blocked="Заблокирован" if getattr(data, "is_blocked", False) else "Свободен",
        rating=getattr(data, "rating", None) or "-",
        reviews_count=getattr(data, "reviews_count", None) or "-",
        created_at=_fmt_dt(getattr(data, "created_at", None)),
    )


def msg_user_from_chat(chat, my_account_id: str) -> MsgUser | None:
    if chat is None:
        return None
    user = next((u for u in (getattr(chat, "users", None) or []) if u.id != my_account_id), None)
    return msg_user(user)


def msg_item(data) -> MsgItem | None:
    if not data:
        return None
    game = getattr(data, "game", None)
    cat = getattr(data, "category", None)
    return MsgItem(
        id=data.id or "-",
        slug=getattr(data, "slug", None) or "-",
        name=getattr(data, "name", None) or "-",
        description=getattr(data, "description", None) or "-",
        price=getattr(data, "price", None) if getattr(data, "price", None) is not None else "-",
        raw_price=getattr(data, "raw_price", None) if getattr(data, "raw_price", None) is not None else "-",
        game=game.name if game and getattr(game, "name", None) else "-",
        category=cat.name if cat and getattr(cat, "name", None) else "-",
    )


def msg_deal(data) -> MsgDeal | None:
    if not data:
        return None
    status_map = {
        ItemDealStatuses.PAID: "Оплачено",
        ItemDealStatuses.PENDING: "В ожидании",
        ItemDealStatuses.SENT: "Товар отправлен",
        ItemDealStatuses.CONFIRMED: "Выполнено",
        ItemDealStatuses.CONFIRMED_AUTOMATICALLY: "Подтверждено автоматически",
        ItemDealStatuses.ROLLED_BACK: "Возврат",
    }
    return MsgDeal(
        id=data.id or "-",
        status=status_map.get(getattr(data, "status", None), "-"),
        user=msg_user(getattr(data, "user", None)),
        item=msg_item(getattr(data, "item", None)),
        created_at=_fmt_dt(getattr(data, "created_at", None)),
        completed_at=_fmt_dt(getattr(data, "completed_at", None)),
    )


def msg_chat(data) -> MsgChat | None:
    if not data:
        return None
    type_map = {
        ChatTypes.PM: "Личный",
        ChatTypes.NOTIFICATIONS: "Уведомления",
        ChatTypes.SUPPORT: "Поддержка",
    }
    status_map = {
        ChatStatuses.NEW: "Новый",
        ChatStatuses.FINISHED: "Активен",
    }
    return MsgChat(
        id=data.id or "-",
        type=type_map.get(getattr(data, "type", None), "-"),
        status=status_map.get(getattr(data, "status", None), "-"),
        unread_messages_counter=getattr(data, "unread_messages_counter", 0) or 0,
    )
