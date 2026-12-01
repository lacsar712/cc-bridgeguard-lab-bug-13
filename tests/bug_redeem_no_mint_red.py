"""甲路径红测 · 卷宗「赎回落绑证埋雷」/ 夹具钉死「redeem_no_mint 埋雷复现」。

盯：无正式铸证（影子凭证 / 跨意图正式凭证）仍赎回入账时，整笔拒写，
正式赎回行零增。红阶段现网接口放行 200，本测必红；修复后硬闸回滚转绿。
"""
from __future__ import annotations

import os
import time
from pathlib import Path

from fastapi.testclient import TestClient

ROOT = Path(__file__).resolve().parents[1]
os.environ.setdefault("PYTHONPATH", str(ROOT / "backend"))

import db as dbmod  # noqa: E402

SCENARIO = "redeem_no_mint 埋雷复现"
dbmod.DB_PATH = ROOT / "data" / "test_rnm_red.db"
if dbmod.DB_PATH.exists():
    dbmod.DB_PATH.unlink()

from app import app  # noqa: E402


def _client():
    dbmod.init_db()
    return TestClient(app)


def _auth(client, user="operator", password="mint123"):
    r = client.post("/api/auth/login", json={"username": user, "password": password})
    assert r.status_code == 200, r.text
    return {"Authorization": f"Bearer {r.json()['token']}"}


def _locked_intent(client, h, suffix: str) -> int:
    intent = client.post(
        "/api/xchain/lock-intents",
        headers=h,
        json={
            "intent_code": f"INT-RNM-RED-{suffix}-{int(time.time())}",
            "bridge_id": 1,
            "src_chain_id": 1,
            "asset_symbol": "WETH",
            "amount_wei": "1000000000000000000",
            "depositor": "0xrnm-red",
        },
    ).json()
    client.post(f"/api/xchain/lock-intents/{intent['id']}/lock", headers=h)
    return intent["id"]


def _challenge(client, h, intent_id: int, suffix: str) -> int:
    r = client.post(
        "/api/xchain/challenge-locks",
        headers=h,
        json={"lock_code": f"CHL-RNM-RED-{suffix}-{int(time.time())}", "intent_id": intent_id, "hours": 72},
    )
    assert r.status_code == 200, r.text
    return r.json()["id"]


def _shadow_voucher(client, h, intent_id: int, attestation_id: int, suffix: str) -> int:
    r = client.post(
        "/api/xchain/mint-vouchers/shadow",
        headers=h,
        json={
            "voucher_code": f"MVT-RNM-SH-{suffix}-{int(time.time())}",
            "intent_id": intent_id,
            "attestation_id": attestation_id,
            "dst_chain_id": 2,
            "minted_amount": "1",
        },
    )
    assert r.status_code == 200, r.text
    return r.json()["id"]


def _posted_count(client, h) -> int:
    rows = client.get("/api/xchain/redeem-books", headers=h).json()
    return sum(1 for r in rows if r["status"] == "posted")


def test_shadow_voucher_redeem_whole_write_rejected():
    """场景 redeeme_no_mint：持影子凭证（无正式铸证）回写赎回册 → 整笔拒写、正式行零增。"""
    with _client() as client:
        h = _auth(client)
        intent_id = _locked_intent(client, h, "SH")
        witness = client.post(
            "/api/xchain/witnesses",
            headers=h,
            json={
                "witness_code": f"WIT-RNM-RED-{int(time.time())}",
                "intent_id": intent_id,
                "relayer_id": 1,
                "proof_digest": "0xrnm",
            },
        ).json()
        # 见证保持 draft 不封存，只能落影子凭证
        shadow_vid = _shadow_voucher(client, h, intent_id, witness["id"], "SH")
        chal_id = _challenge(client, h, intent_id, "SH")

        before = _posted_count(client, h)
        book_code = f"RDM-RNM-RED-SH-{int(time.time())}"
        r = client.post(
            "/api/xchain/redeem-books/post",
            headers=h,
            json={
                "book_code": book_code,
                "intent_id": intent_id,
                "challenge_lock_id": chal_id,
                "mint_voucher_id": shadow_vid,
                "redeem_amount": "1",
                "note": SCENARIO,
            },
        )
        assert r.status_code == 409, f"{SCENARIO}：影子凭证不得入账，实得 {r.status_code} {r.text}"
        after = _posted_count(client, h)
        assert after == before, f"{SCENARIO}：正式赎回行必须零增，before={before} after={after}"
        rows = client.get("/api/xchain/redeem-books", headers=h).json()
        assert all(row["book_code"] != book_code for row in rows), "拒写须回滚，赎回册不得留残行"


def test_cross_intent_official_voucher_redeem_rejected():
    """跨意图挪用他人正式凭证同样视为无证赎回 → 409 且零增。"""
    with _client() as client:
        h = _auth(client)
        intent_id = _locked_intent(client, h, "X")
        chal_id = _challenge(client, h, intent_id, "X")
        # 夹具中 id=1 的正式凭证属于 intent_id=1，与新意图不匹配
        foreign_voucher = client.get("/api/xchain/mint-vouchers", headers=h).json()
        official_1 = next(v for v in foreign_voucher if v["id"] == 1 and v["voucher_kind"] == "official")
        assert official_1["intent_id"] != intent_id

        before = _posted_count(client, h)
        book_code = f"RDM-RNM-RED-X-{int(time.time())}"
        r = client.post(
            "/api/xchain/redeem-books/post",
            headers=h,
            json={
                "book_code": book_code,
                "intent_id": intent_id,
                "challenge_lock_id": chal_id,
                "mint_voucher_id": official_1["id"],
                "note": SCENARIO,
            },
        )
        assert r.status_code == 409, f"跨意图正式凭证须拒写，实得 {r.status_code} {r.text}"
        assert _posted_count(client, h) == before


def test_official_voucher_chain_still_posts():
    """反例守门：完整链（封存见证→正式铸证→挑战锁）仍可正常入账，防硬闸误杀。"""
    with _client() as client:
        h = _auth(client)
        intent_id = _locked_intent(client, h, "OK")
        witness = client.post(
            "/api/xchain/witnesses",
            headers=h,
            json={
                "witness_code": f"WIT-RNM-OK-{int(time.time())}",
                "intent_id": intent_id,
                "relayer_id": 1,
                "proof_digest": "0xok",
            },
        ).json()
        seal = client.post(f"/api/xchain/witnesses/{witness['id']}/seal", headers=h)
        assert seal.status_code == 200
        mint = client.post(
            "/api/xchain/mint-vouchers/official",
            headers=h,
            json={
                "voucher_code": f"MVT-RNM-OK-{int(time.time())}",
                "intent_id": intent_id,
                "attestation_id": witness["id"],
                "dst_chain_id": 2,
            },
        )
        assert mint.status_code == 200, mint.text
        chal_id = _challenge(client, h, intent_id, "OK")

        before = _posted_count(client, h)
        r = client.post(
            "/api/xchain/redeem-books/post",
            headers=h,
            json={
                "book_code": f"RDM-RNM-OK-{int(time.time())}",
                "intent_id": intent_id,
                "challenge_lock_id": chal_id,
                "mint_voucher_id": mint.json()["id"],
            },
        )
        assert r.status_code == 200, r.text
        body = r.json()
        assert body["status"] == "posted"
        assert body["mint_voucher_id"] == mint.json()["id"]
        assert _posted_count(client, h) == before + 1
