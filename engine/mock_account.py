from __future__ import annotations

import queue
import random
import threading
import uuid
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace

from playerokapi.enums import (
    ChatStatuses,
    ChatTypes,
    ItemDealDirections,
    ItemDealStatuses,
    ItemStatuses,
    PriorityTypes,
    ReviewStatuses,
    TransactionDirections,
    TransactionOperations,
    TransactionProviderIds,
    TransactionStatuses,
    UserTypes,
)
from playerokapi.listener.events import (
    NewDealEvent,
    NewMessageEvent,
    NewReviewEvent,
)


def _iso_ago(minutes: int = 0) -> str:
    return (datetime.now(timezone.utc) - timedelta(minutes=minutes)).isoformat().replace("+00:00", "Z")


def _ns(**kw):
    return SimpleNamespace(**kw)


class MockAccount:
    """In-memory Playerok Account simulator for Demo Mode and testing."""

    def __init__(self):
        self.id = "acc-demo-001"
        self.username = "WaveSeller_Demo"
        self.email = "demo@wavedesk.local"
        self.role = UserTypes.USER
        self.support_chat_id = "chat-support"
        self.system_chat_id = "chat-system"
        self.unread_chats_counter = 2
        self.is_blocked = False
        self.is_blocked_for = None
        self.created_at = _iso_ago(60 * 24 * 180)
        self.has_frozen_balance = False
        self.can_publish_items = True

        self._event_q: queue.Queue = queue.Queue()
        self._stop = threading.Event()

        self._balance = _ns(
            id="bal-1",
            value=4850.0,
            frozen=0.0,
            available=3900.0,
            withdrawable=3900.0,
            pending_income=950.0,
        )
        self._stats = _ns(
            items=_ns(total=12, finished=48),
            deals=_ns(
                outgoing=_ns(total=52, finished=49),
                incoming=_ns(total=4, finished=4),
            ),
        )
        self.profile = _ns(
            id=self.id,
            username=self.username,
            email=self.email,
            balance=self._balance,
            stats=self._stats,
            role=self.role,
            avatar_url="",
            is_online=True,
            is_blocked=False,
            is_blocked_for=None,
            is_verified=True,
            rating=4.95,
            reviews_count=46,
            created_at=self.created_at,
            support_chat_id=self.support_chat_id,
            system_chat_id=self.system_chat_id,
            has_frozen_balance=False,
            has_enabled_notifications=True,
            unread_chats_counter=2,
        )

        self._me_user = _ns(
            id=self.id,
            username=self.username,
            role=UserTypes.USER,
            avatar_url="",
            is_online=True,
            is_blocked=False,
            rating=4.95,
            reviews_count=46,
            created_at=self.created_at,
        )
        self._buyers = [
            _ns(id="u-101", username="alex_play", role=UserTypes.USER, avatar_url="", is_online=True, is_blocked=False, rating=5.0, reviews_count=12, created_at=_iso_ago(5000)),
            _ns(id="u-102", username="mira_gg", role=UserTypes.USER, avatar_url="", is_online=False, is_blocked=False, rating=4.8, reviews_count=7, created_at=_iso_ago(9000)),
            _ns(id="u-103", username="kiber_fox", role=UserTypes.USER, avatar_url="", is_online=True, is_blocked=False, rating=4.9, reviews_count=19, created_at=_iso_ago(12000)),
        ]

        game_brawl = _ns(id="g-1", name="Brawl Stars")
        game_roblox = _ns(id="g-2", name="Roblox")
        game_steam = _ns(id="g-3", name="Steam")
        cat_gems = _ns(id="c-1", name="Гемы / Донат")
        cat_acc = _ns(id="c-2", name="Аккаунты / Ключи")

        self._items = [
            _ns(
                id="itm-1", slug="brawl-pass-plus-instant", name="Brawl Pass Plus • Моментально",
                description="Быстрая выдача, гарантия", price=690, raw_price=650,
                priority=PriorityTypes.PREMIUM, priority_position=2, sequence=3,
                status=ItemStatuses.APPROVED, seller_type=UserTypes.USER, views_counter=142, fee_multiplier=1.06,
                game=game_brawl, category=cat_gems, user=self._me_user, attachment=None,
                approval_date=_iso_ago(300), created_at=_iso_ago(1440),
            ),
            _ns(
                id="itm-2", slug="robux-800-code", name="800 Robux • Код активации",
                description="Официальный цифровой код", price=890, raw_price=840,
                priority=PriorityTypes.PREMIUM, priority_position=1, sequence=5,
                status=ItemStatuses.APPROVED, seller_type=UserTypes.USER, views_counter=98, fee_multiplier=1.06,
                game=game_roblox, category=cat_gems, user=self._me_user, attachment=None,
                approval_date=_iso_ago(500), created_at=_iso_ago(2880),
            ),
            _ns(
                id="itm-3", slug="steam-random-key", name="Steam Random Premium Key",
                description="Ключ активации Steam", price=149, raw_price=140,
                priority=PriorityTypes.DEFAULT, priority_position=12, sequence=12,
                status=ItemStatuses.EXPIRED, seller_type=UserTypes.USER, views_counter=64, fee_multiplier=1.06,
                game=game_steam, category=cat_acc, user=self._me_user, attachment=None,
                approval_date=_iso_ago(4320), created_at=_iso_ago(10000),
            ),
            _ns(
                id="itm-4", slug="minecraft-java-bedrock", name="Minecraft Java & Bedrock • Ключ",
                description="Лицензионный ключ", price=1290, raw_price=1210,
                priority=PriorityTypes.DEFAULT, priority_position=4, sequence=4,
                status=ItemStatuses.SOLD, seller_type=UserTypes.USER, views_counter=211, fee_multiplier=1.06,
                game=game_steam, category=cat_acc, user=self._me_user, attachment=None,
                approval_date=_iso_ago(200), created_at=_iso_ago(3000),
            ),
        ]

        self._messages: dict[str, list] = {
            "chat-1": [
                _ns(id="m-1", text="Привет! Подскажите, код работает в РФ?", created_at=_iso_ago(35), is_read=True, images=[], user=self._buyers[0], deal=None),
                _ns(id="m-2", text="Да, регион Global, активируется без проблем!", created_at=_iso_ago(30), is_read=True, images=[], user=self._me_user, deal=None),
                _ns(id="m-3", text="Отлично, сейчас оформлю заказ", created_at=_iso_ago(5), is_read=False, images=[], user=self._buyers[0], deal=None),
            ],
            "chat-2": [
                _ns(id="m-4", text="Спасибо, всё пришло моментально!", created_at=_iso_ago(120), is_read=True, images=[], user=self._buyers[1], deal=None),
            ],
            "chat-3": [
                _ns(id="m-5", text="Здравствуйте, когда сможете выдать?", created_at=_iso_ago(12), is_read=False, images=[], user=self._buyers[2], deal=None),
            ],
        }

        self._chats = [
            _ns(
                id="chat-1", type=ChatTypes.PM, status=ChatStatuses.FINISHED,
                unread_messages_counter=1, bookmarked=False, is_texting_allowed=True,
                owner=self._me_user, users=[self._me_user, self._buyers[0]],
                last_message=self._messages["chat-1"][-1], deals=[], started_at=_iso_ago(40), finished_at=None,
            ),
            _ns(
                id="chat-2", type=ChatTypes.PM, status=ChatStatuses.FINISHED,
                unread_messages_counter=0, bookmarked=False, is_texting_allowed=True,
                owner=self._me_user, users=[self._me_user, self._buyers[1]],
                last_message=self._messages["chat-2"][-1], deals=[], started_at=_iso_ago(200), finished_at=None,
            ),
            _ns(
                id="chat-3", type=ChatTypes.PM, status=ChatStatuses.NEW,
                unread_messages_counter=1, bookmarked=False, is_texting_allowed=True,
                owner=self._me_user, users=[self._me_user, self._buyers[2]],
                last_message=self._messages["chat-3"][-1], deals=[], started_at=_iso_ago(15), finished_at=None,
            ),
        ]

        self._deals = [
            _ns(
                id="deal-9001", status=ItemDealStatuses.PAID, status_expiration_date=_iso_ago(-60),
                status_description="Ожидает отправки", direction=ItemDealDirections.OUT,
                obtaining="Автовыдача", has_problem=False, report_problem_enabled=True,
                completed_user=None, props=None, previous_status=None, completed_at=None,
                created_at=_iso_ago(18), logs=[], transaction=None,
                user=self._buyers[2], chat=self._chats[2], item=self._items[0], review=None,
                obtaining_fields=[], comment_from_buyer="Быстрее пожалуйста",
            ),
            _ns(
                id="deal-9002", status=ItemDealStatuses.SENT, status_expiration_date=_iso_ago(-120),
                status_description="Ожидает подтверждения покупателя", direction=ItemDealDirections.OUT,
                obtaining="Код", has_problem=False, report_problem_enabled=True,
                completed_user=None, props=None, previous_status=ItemDealStatuses.PAID, completed_at=None,
                created_at=_iso_ago(95), logs=[], transaction=None,
                user=self._buyers[0], chat=self._chats[0], item=self._items[1], review=None,
                obtaining_fields=[], comment_from_buyer="",
            ),
            _ns(
                id="deal-9003", status=ItemDealStatuses.CONFIRMED, status_expiration_date=None,
                status_description="Сделка завершена", direction=ItemDealDirections.OUT,
                obtaining="Ключ", has_problem=False, report_problem_enabled=False,
                completed_user=self._buyers[1], props=None, previous_status=ItemDealStatuses.SENT,
                completed_at=_iso_ago(110), created_at=_iso_ago(150), logs=[], transaction=None,
                user=self._buyers[1], chat=self._chats[1], item=self._items[3],
                review=_ns(
                    id="rev-1", status=ReviewStatuses.APPROVED, text="Моментальная выдача, топ продавец!",
                    rating=5, created_at=_iso_ago(108), updated_at=_iso_ago(108),
                    deal=None, creator=self._buyers[1], moderator=None, user=self._me_user,
                ),
                obtaining_fields=[], comment_from_buyer="",
            ),
        ]
        self._deals[2].review.deal = self._deals[2]

        self._reviews = [self._deals[2].review]
        self._transactions = [
            _ns(
                id="tx-501", operation=TransactionOperations.SELL, direction=TransactionDirections.IN,
                provider_id=TransactionProviderIds.LOCAL, provider=None, user=self._me_user, creator=self._buyers[1],
                status=TransactionStatuses.CONFIRMED, status_description="Зачислено", status_expiration_date=None,
                value=1210.0, fee=80.0, created_at=_iso_ago(110), verified_at=_iso_ago(110),
                verified_by=None, completed_at=_iso_ago(110), completed_by=None,
                payment_method_id=None, is_suspicious=False, sbp_bank_name=None,
            ),
            _ns(
                id="tx-502", operation=TransactionOperations.WITHDRAW, direction=TransactionDirections.OUT,
                provider_id=TransactionProviderIds.SBP, provider=None, user=self._me_user, creator=self._me_user,
                status=TransactionStatuses.CONFIRMED, status_description="Выплачено", status_expiration_date=None,
                value=2500.0, fee=0.0, created_at=_iso_ago(1800), verified_at=_iso_ago(1790),
                verified_by=None, completed_at=_iso_ago(1780), completed_by=None,
                payment_method_id=None, is_suspicious=False, sbp_bank_name="Т-Банк",
            ),
        ]

    def stop(self) -> None:
        self._stop.set()
        self._event_q.put(None)

    def get(self):
        return self

    def get_user(self, id=None, username=None):
        return self._me_user

    def get_chats(self, count=24, type=None, status=None, after_cursor=None):
        chats = list(self._chats)
        if status is not None:
            chats = [c for c in chats if c.status == status]
        return _ns(chats=chats[:count], page_info=_ns(has_next_page=False, end_cursor=None), total_count=len(chats))

    def get_chat(self, chat_id: str):
        return next((c for c in self._chats if c.id == chat_id), self._chats[0])

    def get_chat_by_username(self, username: str):
        for c in self._chats:
            if any(u.username.lower() == username.lower() for u in c.users):
                return c
        return self._chats[0]

    def get_chat_messages(self, chat_id: str, count: int = 24, after_cursor=None):
        msgs = list(self._messages.get(chat_id, []))
        return _ns(messages=msgs[-count:], page_info=_ns(has_next_page=False, end_cursor=None), total_count=len(msgs))

    def mark_chat_as_read(self, chat_id: str):
        chat = self.get_chat(chat_id)
        chat.unread_messages_counter = 0
        for m in self._messages.get(chat_id, []):
            m.is_read = True
        return True

    def send_message(self, chat_id: str, text: str | None = None, photo_file_paths=None, mark_chat_as_read: bool = True):
        chat = self.get_chat(chat_id)
        imgs = [_ns(id=f"img-{i}", url=p) for i, p in enumerate(photo_file_paths or [], 1)]
        msg = _ns(
            id=f"m-{uuid.uuid4().hex[:6]}",
            text=text or (f"[Фото: {len(imgs)}]" if imgs else ""),
            created_at=_iso_ago(0),
            is_read=True,
            images=imgs,
            user=self._me_user,
            deal=None,
        )
        self._messages.setdefault(chat.id, []).append(msg)
        chat.last_message = msg
        if mark_chat_as_read:
            chat.unread_messages_counter = 0
        return msg

    def get_deals(self, statuses=None, direction=None, count=24, after_cursor=None):
        deals = list(self._deals)
        if statuses:
            deals = [d for d in deals if d.status in statuses]
        return _ns(deals=deals[:count], page_info=_ns(has_next_page=False, end_cursor=None), total_count=len(deals))

    def get_deal(self, deal_id: str):
        return next((d for d in self._deals if d.id == deal_id), self._deals[0])

    def update_deal(self, deal_id: str, new_status: ItemDealStatuses):
        deal = self.get_deal(deal_id)
        deal.previous_status = deal.status
        deal.status = new_status
        if new_status == ItemDealStatuses.CONFIRMED:
            deal.completed_at = _iso_ago(0)
            deal.status_description = "Сделка подтверждена"
        elif new_status == ItemDealStatuses.SENT:
            deal.status_description = "Продавец подтвердил выполнение"
        elif new_status == ItemDealStatuses.ROLLED_BACK:
            deal.status_description = "Возврат оформлен"
        return deal

    def report_deal_problem(self, deal_id: str, description: str, problem_type_id=None):
        deal = self.get_deal(deal_id)
        deal.has_problem = True
        deal.status_description = f"Проблема: {description[:40]}"
        return True

    def get_message_templates(self, type=None, count=24, after_cursor=None):
        tpls = [
            _ns(id="mt-1", title="Покупатель не выходит на связь", text="Покупатель не отвечает на сообщения."),
            _ns(id="mt-2", title="Неверные данные аккаунта", text="Покупатель указал некорректные данные."),
        ]
        return _ns(message_templates=tpls, page_info=_ns(has_next_page=False, end_cursor=None), total_count=len(tpls))

    def get_items(self, game_id=None, category_id=None, obtaining_type_id=None, statuses=None, count=24, after_cursor=None):
        competitors = [
            _ns(id="cmp-1", slug="c-1", name="Brawl Pass Plus • Быстро", price=649, raw_price=610, priority=PriorityTypes.PREMIUM, priority_position=1, views_counter=320, fee_multiplier=1.06, status=ItemStatuses.APPROVED, user=_ns(id="u-c1", username="TopStore_GG")),
            _ns(id="cmp-2", slug="c-2", name="Brawl Pass Plus Автовыдача", price=679, raw_price=640, priority=PriorityTypes.PREMIUM, priority_position=2, views_counter=210, fee_multiplier=1.06, status=ItemStatuses.APPROVED, user=_ns(id="u-c2", username="FastGems")),
            _ns(id="cmp-3", slug="c-3", name="Бравл Пасс Плюс 24/7", price=699, raw_price=658, priority=PriorityTypes.DEFAULT, priority_position=4, views_counter=85, fee_multiplier=1.06, status=ItemStatuses.APPROVED, user=_ns(id="u-c3", username="PixelShop")),
            _ns(id="cmp-4", slug="c-4", name="Brawl Pass Plus Гарантия", price=720, raw_price=678, priority=PriorityTypes.DEFAULT, priority_position=6, views_counter=40, fee_multiplier=1.06, status=ItemStatuses.APPROVED, user=_ns(id="u-c4", username="ProGamer")),
        ]
        return _ns(items=competitors[:count], page_info=_ns(has_next_page=False, end_cursor=None), total_count=len(competitors))

    def get_my_items(self, game_id=None, category_id=None, obtaining_type_id=None, statuses=None, count=24, after_cursor=None):
        items = list(self._items)
        if statuses:
            items = [i for i in items if i.status in statuses]
        return _ns(items=items[:count], page_info=_ns(has_next_page=False, end_cursor=None), total_count=len(items))

    def get_item(self, id=None, slug=None):
        return next((i for i in self._items if i.id == id or (slug and i.slug == slug)), self._items[0])

    def get_item_priority_statuses(self, item_id: str, item_price=None):
        return [
            _ns(id="ps-def", price=0, name="Обычный", type=PriorityTypes.DEFAULT, period="Бессрочно", price_range=None),
            _ns(id="ps-prem", price=49, name="Премиум + Топ", type=PriorityTypes.PREMIUM, period="24ч", price_range=None),
        ]

    def increase_item_priority_status(self, item_id: str, priority_status_id: str, payment_method_id=None, transaction_provider_id=None):
        item = self.get_item(item_id)
        item.priority = PriorityTypes.PREMIUM
        item.sequence = 1
        item.priority_position = 1
        return item

    def publish_item(self, item_id: str, priority_status_id: str, transaction_provider_id=None):
        item = self.get_item(item_id)
        item.status = ItemStatuses.APPROVED
        return item

    def create_item(self, game_category_id=None, obtaining_type_id=None, name="Новый лот", price=100, description="", options=None, data_fields=None, attachments=None):
        new_it = _ns(
            id=f"itm-{random.randint(100, 999)}",
            slug=f"item-{uuid.uuid4().hex[:5]}",
            name=name,
            description=description,
            price=int(price),
            raw_price=int(int(price) * 0.94),
            priority=PriorityTypes.DEFAULT,
            priority_position=10,
            sequence=10,
            status=ItemStatuses.APPROVED,
            seller_type=UserTypes.USER,
            views_counter=0,
            fee_multiplier=1.06,
            game=_ns(id="g-1", name="Custom"),
            category=_ns(id="c-1", name="Digital"),
            user=self._me_user,
            attachment=None,
            approval_date=_iso_ago(0),
            created_at=_iso_ago(0),
        )
        self._items.insert(0, new_it)
        return new_it

    def update_item(self, id: str, name: str | None = None, price: int | None = None, description: str | None = None, **kwargs):
        item = self.get_item(id)
        if name is not None:
            item.name = name
        if price is not None:
            item.price = int(price)
            item.raw_price = int(int(price) * 0.94)
        if description is not None:
            item.description = description
        return item

    def remove_item(self, id: str) -> bool:
        self._items = [i for i in self._items if i.id != id]
        return True

    def get_my_reviews(self, status=None, comment_required=None, rating=None, **kwargs):
        revs = list(self._reviews)
        if rating:
            revs = [r for r in revs if r.rating == rating]
        return _ns(reviews=revs, page_info=_ns(has_next_page=False, end_cursor=None), total_count=len(revs))

    def get_transactions(self, status=None, operation=None, count=24, **kwargs):
        txs = list(self._transactions)
        return _ns(transactions=txs[:count], page_info=_ns(has_next_page=False, end_cursor=None), total_count=len(txs))

    def get_verified_cards(self, count=24, after_cursor=None, direction=None):
        cards = [
            _ns(
                id="card-1",
                card_first_six="220070",
                card_last_four="4821",
                card_type=_ns(name="MIR"),
                is_chosen=True,
            )
        ]
        return _ns(bank_cards=cards, page_info=_ns(has_next_page=False, end_cursor=None), total_count=len(cards))

    def get_sbp_bank_members(self):
        return [
            _ns(id="100000000004", name="Т-Банк (Тинькофф)", icon=""),
            _ns(id="100000000111", name="Сбербанк", icon=""),
            _ns(id="100000000008", name="Альфа-Банк", icon=""),
        ]

    def request_withdrawal(self, provider, account, value, payment_method_id=None, sbp_bank_member_id=None):
        tx = _ns(
            id=f"tx-{random.randint(600, 999)}",
            operation=TransactionOperations.WITHDRAW,
            direction=TransactionDirections.OUT,
            provider_id=provider,
            provider=None,
            user=self._me_user,
            creator=self._me_user,
            status=TransactionStatuses.PENDING,
            status_description="В обработке",
            status_expiration_date=None,
            value=float(value),
            fee=0.0,
            created_at=_iso_ago(0),
            verified_at=None,
            verified_by=None,
            completed_at=None,
            completed_by=None,
            payment_method_id=None,
            is_suspicious=False,
            sbp_bank_name="СБП",
        )
        self._transactions.insert(0, tx)
        self._balance.withdrawable = max(0.0, self._balance.withdrawable - float(value))
        self._balance.available = self._balance.withdrawable
        return tx

    def simulate_incoming_event(self, kind: str = "random") -> None:
        if kind == "random":
            kind = random.choice(["message", "command", "deal", "review"])
        buyer = random.choice(self._buyers)
        chat = next((c for c in self._chats if buyer in c.users), self._chats[0])

        if kind in ("message", "command"):
            text = "!гарантия" if kind == "command" else random.choice([
                "Привет! Товар ещё в наличии?",
                "!помощь",
                "!продавец",
                "Можно оплатить прямо сейчас?",
            ])
            msg = _ns(
                id=f"m-{uuid.uuid4().hex[:6]}",
                text=text,
                created_at=_iso_ago(0),
                is_read=False,
                images=[],
                user=buyer,
                deal=None,
            )
            self._messages.setdefault(chat.id, []).append(msg)
            chat.last_message = msg
            chat.unread_messages_counter += 1
            self._event_q.put(NewMessageEvent(msg, chat))
        elif kind == "deal":
            item = random.choice(self._items[:2])
            deal = _ns(
                id=f"deal-{random.randint(9100, 9999)}",
                status=ItemDealStatuses.PAID,
                status_expiration_date=_iso_ago(-60),
                status_description="Оплачено",
                direction=ItemDealDirections.OUT,
                obtaining="Автовыдача",
                has_problem=False,
                report_problem_enabled=True,
                completed_user=None,
                props=None,
                previous_status=None,
                completed_at=None,
                created_at=_iso_ago(0),
                logs=[],
                transaction=None,
                user=buyer,
                chat=chat,
                item=item,
                review=None,
                obtaining_fields=[],
                comment_from_buyer="",
            )
            self._deals.insert(0, deal)
            self._balance.pending_income += item.price
            self._balance.value += item.price
            self._event_q.put(NewDealEvent(deal, chat))
        elif kind == "review":
            deal = self._deals[0]
            rev = _ns(
                id=f"rev-{random.randint(10, 999)}",
                status=ReviewStatuses.APPROVED,
                text="Быстро, чётко, спасибо!",
                rating=5,
                created_at=_iso_ago(0),
                updated_at=_iso_ago(0),
                deal=deal,
                creator=buyer,
                moderator=None,
                user=self._me_user,
            )
            deal.review = rev
            self._reviews.insert(0, rev)
            self._event_q.put(NewReviewEvent(deal, chat))

    def listen_events(self, stop_event: threading.Event):
        while not stop_event.is_set() and not self._stop.is_set():
            try:
                ev = self._event_q.get(timeout=0.5)
                if ev is None:
                    break
                yield ev
            except queue.Empty:
                continue
