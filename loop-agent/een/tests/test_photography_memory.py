"""AI 摄影师结构化审美记忆测试。"""
from __future__ import annotations

import json

import pytest
from een.sdk.db import crud
from een.sdk.db.engine import db_session
from een.sdk.db.models import MessageRow


@pytest.mark.asyncio
async def test_preference_memory_is_shared_across_account_sessions(setup_db):
    async with db_session() as db:
        account = await crud.create_account(db, "photographer-user")
        await crud.create_session(db, "photo-session-1", account.id)
        await crud.create_session(db, "photo-session-2", account.id)
        await crud.record_photography_feedback(
            db,
            account_id=account.id,
            session_key="photo-session-1",
            feedback_text="我喜欢自然柔和的光",
            signals=[
                {
                    "dimension": "lighting",
                    "value": "soft_light",
                    "sentiment": 1.0,
                    "confidence": 0.9,
                    "source": "explicit",
                    "reason": "用户明确表示喜欢",
                    "scene": "portrait",
                }
            ],
            selection_context={"scene": "portrait"},
        )

    async with db_session() as db:
        session = await crud.get_session(db, "photo-session-2")
        profile = await crud.list_aesthetic_preferences(db, session.account_id)

    assert len(profile) == 1
    assert profile[0].scene == "portrait"
    assert profile[0].value == "soft_light"
    assert profile[0].score == pytest.approx(1.0)
    assert profile[0].confidence > 0


@pytest.mark.asyncio
async def test_correction_replaces_stale_preference_evidence(setup_db):
    async with db_session() as db:
        account = await crud.create_account(db, "correction-user")
        await crud.create_session(db, "photo-session", account.id)
        for _ in range(3):
            await crud.record_photography_feedback(
                db,
                account_id=account.id,
                session_key="photo-session",
                feedback_text="早期弱推断",
                signals=[
                    {
                        "dimension": "color",
                        "value": "high_saturation",
                        "sentiment": 0.6,
                        "confidence": 0.4,
                        "source": "inferred",
                        "reason": "从选择行为弱推断",
                    }
                ],
            )
        await crud.record_photography_feedback(
            db,
            account_id=account.id,
            session_key="photo-session",
            feedback_text="我其实不喜欢高饱和，这是误判",
            signals=[
                {
                    "dimension": "color",
                    "value": "high_saturation",
                    "sentiment": -1.0,
                    "confidence": 1.0,
                    "source": "correction",
                    "reason": "用户明确推翻旧判断",
                }
            ],
        )

    async with db_session() as db:
        profile = await crud.list_aesthetic_preferences(db, account.id)

    assert profile[0].scene == "global"
    assert profile[0].score == pytest.approx(-1.0)
    assert profile[0].confidence == pytest.approx(1.0)
    assert profile[0].evidence_count == 1


@pytest.mark.asyncio
async def test_scene_preferences_do_not_collide(setup_db):
    async with db_session() as db:
        account = await crud.create_account(db, "scene-user")
        await crud.create_session(db, "s1", account.id)
        await crud.record_photography_feedback(
            db,
            account_id=account.id,
            session_key="s1",
            feedback_text="人像爱柔光",
            signals=[
                {
                    "dimension": "lighting",
                    "value": "soft_light",
                    "sentiment": 1.0,
                    "confidence": 1.0,
                    "source": "explicit",
                    "reason": "人像",
                    "scene": "portrait",
                }
            ],
        )
        await crud.record_photography_feedback(
            db,
            account_id=account.id,
            session_key="s1",
            feedback_text="街拍爱硬光",
            signals=[
                {
                    "dimension": "lighting",
                    "value": "hard_light",
                    "sentiment": 1.0,
                    "confidence": 1.0,
                    "source": "explicit",
                    "reason": "街拍",
                    "scene": "street",
                }
            ],
        )

    async with db_session() as db:
        portrait = await crud.list_aesthetic_preferences(
            db, account.id, scene="portrait"
        )
        street = await crud.list_aesthetic_preferences(db, account.id, scene="street")
        all_rows = await crud.list_aesthetic_preferences(db, account.id)

    assert len(portrait) == 1 and portrait[0].value == "soft_light"
    assert len(street) == 1 and street[0].value == "hard_light"
    assert len(all_rows) == 2


@pytest.mark.asyncio
async def test_delete_and_clear_preferences(setup_db):
    async with db_session() as db:
        account = await crud.create_account(db, "delete-user")
        await crud.create_session(db, "s1", account.id)
        await crud.record_photography_feedback(
            db,
            account_id=account.id,
            session_key="s1",
            feedback_text="test",
            signals=[
                {
                    "dimension": "tone",
                    "value": "filmic",
                    "sentiment": 1.0,
                    "confidence": 1.0,
                    "source": "explicit",
                    "reason": "x",
                }
            ],
        )
        rows = await crud.list_aesthetic_preferences(db, account.id)
        pref_id = rows[0].id
        ok = await crud.delete_aesthetic_preference(db, account.id, pref_id)
        assert ok
        remaining = await crud.list_aesthetic_preferences(db, account.id)
        assert remaining == []

        await crud.record_photography_feedback(
            db,
            account_id=account.id,
            session_key="s1",
            feedback_text="again",
            signals=[
                {
                    "dimension": "tone",
                    "value": "high_contrast",
                    "sentiment": 0.5,
                    "confidence": 0.8,
                    "source": "explicit",
                    "reason": "y",
                }
            ],
        )
        n = await crud.clear_aesthetic_preferences(db, account.id)
        assert n == 1


@pytest.mark.asyncio
async def test_get_session_attachment_by_stable_id(setup_db):
    async with db_session() as db:
        account = await crud.create_account(db, "att-user")
        await crud.create_session(db, "att-session", account.id)
        msg = MessageRow(
            session_key="att-session",
            seq=1,
            role="user",
            content="see",
            attachments_json=json.dumps(
                [
                    {
                        "type": "image",
                        "id": "img_abcd1234",
                        "data": "data:image/png;base64,aaa",
                        "mime_type": "image/png",
                    }
                ]
            ),
        )
        db.add(msg)
        await db.flush()

        found = await crud.get_session_attachment_by_stable_id(
            db, "att-session", "img_abcd1234"
        )
        missing = await crud.get_session_attachment_by_stable_id(
            db, "att-session", "img_deadbeef"
        )

    assert found is not None
    assert found["id"] == "img_abcd1234"
    assert missing is None
