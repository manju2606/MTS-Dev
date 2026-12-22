"""Email queue behaviour against real PostgreSQL. Delivery is faked; nothing is sent."""

import os
import uuid
from datetime import date, datetime

import pytest
from sqlalchemy import select, text
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from app.core.config import settings
from app.infra.db.agentic_paper_models import (
    EmailNotificationORM,
    PaperPortfolioORM,
    PaperPositionORM,
    PaperTradeORM,
)
from app.services import agentic_notifications as notify

pytestmark = pytest.mark.asyncio(loop_scope="session")
URL = os.getenv(
    "TEST_DATABASE_URL", "postgresql+asyncpg://mts:mts_password@127.0.0.1:5435/mts_test"
)
engine = create_async_engine(URL)
Session = async_sessionmaker(engine, expire_on_commit=False)


async def _clean():
    async with engine.begin() as conn:
        await conn.execute(
            text(
                "TRUNCATE email_notifications, paper_trades, paper_positions, paper_portfolios "
            "RESTART IDENTITY CASCADE"
            )
        )


async def test_dedupe_key_prevents_double_send(monkeypatch):
    await _clean()
    monkeypatch.setattr(settings, "AGENTIC_PAPER_NOTIFY_EMAIL", "owner@example.invalid")
    async with Session() as db:
        first = await notify.enqueue(
            db, category="trade", subject="x", body_html="<p>x</p>", dedupe_key="k1"
        )
        second = await notify.enqueue(
            db, category="trade", subject="x", body_html="<p>x</p>", dedupe_key="k1"
        )
        await db.commit()
    assert first is not None and second is None
    async with Session() as db:
        assert len((await db.execute(select(EmailNotificationORM))).scalars().all()) == 1


async def test_no_recipient_configured_skips_quietly(monkeypatch):
    await _clean()
    monkeypatch.setattr(settings, "AGENTIC_PAPER_NOTIFY_EMAIL", None)
    async with Session() as db:
        assert await notify.enqueue(db, category="trade", subject="x", body_html="<p>x</p>") is None


async def test_flush_sends_and_retries_then_fails(monkeypatch):
    await _clean()
    monkeypatch.setattr(settings, "AGENTIC_PAPER_NOTIFY_EMAIL", "owner@example.invalid")
    calls = {"ok": 0, "bad": 0}

    async def good(**kw):
        calls["ok"] += 1

    async def bad(**kw):
        calls["bad"] += 1
        raise ConnectionError("smtp down")

    async with Session() as db:
        await notify.enqueue(db, category="trade", subject="good", body_html="<p>1</p>")
        await notify.flush_queue(db, sender=good)
        await db.commit()
    async with Session() as db:
        await notify.enqueue(db, category="trade", subject="bad", body_html="<p>2</p>")
        await db.commit()
    for _ in range(notify.MAX_ATTEMPTS):
        async with Session() as db:
            await notify.flush_queue(db, sender=bad)
            await db.commit()
    async with Session() as db:
        rows = {
            r.subject: r for r in (await db.execute(select(EmailNotificationORM))).scalars().all()
        }
    sent = next(r for s, r in rows.items() if "good" in s)
    failed = next(r for s, r in rows.items() if "bad" in s)
    assert sent.status == "SENT" and sent.sent_at is not None
    assert failed.status == "FAILED" and failed.attempts == notify.MAX_ATTEMPTS
    assert "smtp down" in failed.last_error
    assert calls == {"ok": 1, "bad": notify.MAX_ATTEMPTS}


async def test_performance_report_counts_only_realized_trades():
    await _clean()
    async with Session() as db:
        pid = uuid.uuid4()
        db.add(
            PaperPortfolioORM(
                id=pid,
                name="t",
                starting_capital=100000,
                cash=100000,
                peak_equity=100000,
                paused=False,
                emergency_stop=False,
                created_at=datetime.utcnow(),
                updated_at=datetime.utcnow(),
            )
        )
        await db.flush()
        from app.infra.db.agentic_paper_models import PaperOrderORM

        oid = uuid.uuid4()
        db.add(
            PaperOrderORM(
                id=oid,
                portfolio_id=pid,
                idempotency_key="k",
                symbol="A",
                sector="S",
                side="BUY",
                product="CNC",
                order_type="MARKET",
                strategy="SWING",
                requested_quantity=1,
                filled_quantity=1,
                fees=0,
                status="FILLED",
                created_at=datetime.utcnow(),
            )
        )
        await db.flush()
        posid = uuid.uuid4()
        db.add(
            PaperPositionORM(
                id=posid,
                portfolio_id=pid,
                entry_order_id=oid,
                symbol="A",
                sector="S",
                side="BUY",
                product="CNC",
                strategy="SWING",
                quantity=0,
                original_quantity=1,
                avg_entry=100,
                stop_loss=95,
                target1=110,
                target2=120,
                target1_hit=False,
                invested=0,
                realized_pnl=0,
                is_open=False,
                opened_at=datetime.utcnow(),
            )
        )
        await db.flush()
        for pnl in (500, -200):
            db.add(
                PaperTradeORM(
                    id=uuid.uuid4(),
                    portfolio_id=pid,
                    position_id=posid,
                    symbol="A",
                    strategy="SWING",
                    quantity=1,
                    entry_price=100,
                    exit_price=105,
                    exit_reason="TARGET1",
                    gross_pnl=pnl,
                    fees=0,
                    net_pnl=pnl,
                    closed_at=datetime.combine(date.today(), datetime.now().time()),
                )
            )
        await db.flush()
        rep = await notify.performance_report(db, pid, date.today(), date.today())
        await db.commit()
    assert rep["closed_trades"] == 2
    assert rep["net_pnl"] == 300
    assert rep["win_rate"] == 50.0
    assert rep["profit_factor"] == 2.5
