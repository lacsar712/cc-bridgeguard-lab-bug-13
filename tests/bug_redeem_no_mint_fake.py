"""乙路径红测 · 卷宗「赎回落绑证埋雷」/ 夹具钉死「redeem_no_mint 埋雷复现」。

盯两件事：
1. 无证赎只落影子赎草案（draft），赎册不得把草案映成已入账假绿；绑正式凭证后投影升正。
2. 账实漂移（posted 赎回行绑定的不是 active 正式铸证）时，总览口径灯必须诚实转红，
   禁止 paint_13 恒绿。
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
dbmod.DB_PATH = ROOT / "data" / "test_rnm_fake.db"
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
            "intent_code": f"INT-RNM-FK-{suffix}-{int(time.time())}",
            "bridge_id": 1,
            "src_chain_id": 1,
            "asset_symbol": "WETH",
            "amount_wei": "1000000000000000000",
            "depositor": "0xrnm-fake",
        },
    ).json()
    client.post(f"/api/xchain/lock-intents/{intent['id']}/lock", headers=h)
    return intent["id"]


def _witness(client, h, intent_id: int, sealed: bool) -> dict:
    witness = client.post(
        "/api/xchain/witnesses",
        headers=h,
        json={
            "witness_code": f"WIT-RNM-FK-{int(time.time()*1000) % 10_000_000}",
            "intent_id": intent_id,
            "relayer_id": 1,
            "proof_digest": "0xrnm-fk",
        },
    ).json()
    if sealed:
        client.post(f"/api/xchain/witnesses/{witness['id']}/seal", headers=h)
    return witness


def test_shadow_redeem_stays_draft_and_not_counted_posted():
    """无证赎走影子草案：draft 不计入 posted，赎册不映假绿。"""
    with _client() as client:
        h = _auth(client)
        intent_id = _locked_intent(client, h, "DR")
        witness = _witness(client, h, intent_id, sealed=False)
        shadow = client.post(
            "/api/xchain/mint-vouchers/shadow",
            headers=h,
            json={
                "voucher_code": f"MVT-RNM-FK-SH-{int(time.time())}",
                "intent_id": intent_id,
                "attestation_id": witness["id"],
                "dst_chain_id": 2,
                "minted_amount": "1",
            },
        ).json()
        chal = client.post(
            "/api/xchain/challenge-locks",
            headers=h,
            json={"lock_code": f"CHL-RNM-FK-{int(time.time())}", "intent_id": intent_id, "hours": 72},
        ).json()

        dash_before = client.get("/api/dashboard", headers=h).json()
        r = client.post(
            "/api/xchain/redeem-books/shadow",
            headers=h,
            json={
                "book_code": f"RDM-RNM-FK-DR-{int(time.time())}",
                "intent_id": intent_id,
                "challenge_lock_id": chal["id"],
                "mint_voucher_id": shadow["id"],
                "redeem_amount": "1",
                "note": SCENARIO,
            },
        )
        assert r.status_code == 200, r.text
        book = r.json()
        assert book["status"] == "draft"
        assert book["posted_at"] is None

        rows = client.get("/api/xchain/redeem-books", headers=h).json()
        listed = next(x for x in rows if x["id"] == book["id"])
        # 赎册必须诚实标注草案，禁止映成 posted 假绿
        assert listed["status"] == "draft"
        # 列表须带铸证口径字段，显式暴露绑定的是影子证而非正式证
        assert listed["voucher_kind"] == "shadow"
        dash_after = client.get("/api/dashboard", headers=h).json()
        assert dash_after["posted_redeems"] == dash_before["posted_redeems"], "影子草案不得计入赎回入账"


def test_draft_promotes_only_after_binding_official_voucher():
    """绑证后投影升正：草案补绑同意图 active 正式凭证后才允许 posted。"""
    with _client() as client:
        h = _auth(client)
        intent_id = _locked_intent(client, h, "PR")
        witness = _witness(client, h, intent_id, sealed=True)
        official = client.post(
            "/api/xchain/mint-vouchers/official",
            headers=h,
            json={
                "voucher_code": f"MVT-RNM-FK-OF-{int(time.time())}",
                "intent_id": intent_id,
                "attestation_id": witness["id"],
                "dst_chain_id": 2,
            },
        ).json()
        # 另开一个未封存见证，只够落影子证，先形成无证赎草案
        draft_witness = _witness(client, h, intent_id, sealed=False)
        shadow = client.post(
            "/api/xchain/mint-vouchers/shadow",
            headers=h,
            json={
                "voucher_code": f"MVT-RNM-FK-SD-{int(time.time())}",
                "intent_id": intent_id,
                "attestation_id": draft_witness["id"],
                "dst_chain_id": 2,
                "minted_amount": "1",
            },
        ).json()
        chal = client.post(
            "/api/xchain/challenge-locks",
            headers=h,
            json={"lock_code": f"CHL-RNM-PR-{int(time.time())}", "intent_id": intent_id, "hours": 72},
        ).json()
        draft = client.post(
            "/api/xchain/redeem-books/shadow",
            headers=h,
            json={
                "book_code": f"RDM-RNM-FK-PR-{int(time.time())}",
                "intent_id": intent_id,
                "challenge_lock_id": chal["id"],
                "mint_voucher_id": shadow["id"],
            },
        ).json()
        assert draft["status"] == "draft"

        # 升正必须回写赎入账（mint_voucher_id 改写），禁止只动队列角标
        r = client.post(
            f"/api/xchain/redeem-books/{draft['id']}/bind-voucher",
            headers=h,
            json={"mint_voucher_id": official["id"]},
        )
        assert r.status_code == 200, r.text
        promoted = r.json()
        assert promoted["status"] == "posted"
        assert promoted["mint_voucher_id"] == official["id"]
        assert promoted["posted_at"] is not None
        rows = client.get("/api/xchain/redeem-books", headers=h).json()
        listed = next(x for x in rows if x["id"] == draft["id"])
        assert listed["voucher_kind"] == "official"
        assert listed["voucher_code"] == official["voucher_code"]


def test_promote_rejects_non_official_voucher():
    """草案补绑影子证不得升正。"""
    with _client() as client:
        h = _auth(client)
        intent_id = _locked_intent(client, h, "RJ")
        witness = _witness(client, h, intent_id, sealed=False)
        shadow = client.post(
            "/api/xchain/mint-vouchers/shadow",
            headers=h,
            json={
                "voucher_code": f"MVT-RNM-RJ-{int(time.time())}",
                "intent_id": intent_id,
                "attestation_id": witness["id"],
                "dst_chain_id": 2,
            },
        ).json()
        chal = client.post(
            "/api/xchain/challenge-locks",
            headers=h,
            json={"lock_code": f"CHL-RNM-RJ-{int(time.time())}", "intent_id": intent_id, "hours": 72},
        ).json()
        draft = client.post(
            "/api/xchain/redeem-books/shadow",
            headers=h,
            json={
                "book_code": f"RDM-RNM-RJ-{int(time.time())}",
                "intent_id": intent_id,
                "challenge_lock_id": chal["id"],
                "mint_voucher_id": shadow["id"],
            },
        ).json()
        r = client.post(
            f"/api/xchain/redeem-books/{draft['id']}/bind-voucher",
            headers=h,
            json={"mint_voucher_id": shadow["id"]},
        )
        assert r.status_code == 409, r.text
        rows = client.get("/api/xchain/redeem-books", headers=h).json()
        assert next(x for x in rows if x["id"] == draft["id"])["status"] == "draft"


def test_dashboard_lamp_honest_under_drift():
    """账实漂移时口径灯禁止恒绿；漂移清除后恢复同账。"""
    with _client() as client:
        h = _auth(client)
        # 干净种子库：posted 赎行均绑正式证，灯应同账
        clean = client.get("/api/dashboard", headers=h).json()["paint_chip"]
        assert clean["aligned"] is True
        assert clean["chip"] != "口径已齐" or clean["aligned"] is True

        # 手工注入历史脏行：posted 赎回册绑定影子凭证（redeem_no_mint 漂移）
        intent_id = _locked_intent(client, h, "LF")
        witness = _witness(client, h, intent_id, sealed=False)
        shadow = client.post(
            "/api/xchain/mint-vouchers/shadow",
            headers=h,
            json={
                "voucher_code": f"MVT-RNM-LF-{int(time.time())}",
                "intent_id": intent_id,
                "attestation_id": witness["id"],
                "dst_chain_id": 2,
            },
        ).json()
        chal = client.post(
            "/api/xchain/challenge-locks",
            headers=h,
            json={"lock_code": f"CHL-RNM-LF-{int(time.time())}", "intent_id": intent_id, "hours": 72},
        ).json()
        with dbmod.connect() as conn:
            conn.execute(
                "INSERT INTO redeem_books(book_code,intent_id,challenge_lock_id,mint_voucher_id,status,"
                "redeem_amount,posted_at,posted_by,note) VALUES(?,?,?,?,?,?,?,?,?)",
                (
                    f"RDM-RNM-DRIFT-{int(time.time())}",
                    intent_id,
                    chal["id"],
                    shadow["id"],
                    "posted",
                    "1",
                    time.time(),
                    "operator",
                    SCENARIO,
                ),
            )
            conn.commit()

        drifted = client.get("/api/dashboard", headers=h).json()["paint_chip"]
        assert drifted["aligned"] is False, "漂移在案却仍报同账，即赎册假绿"
        assert drifted["chip"] != "口径已齐"
        assert drifted["drift_count"] >= 1

        # 脏行作废后灯恢复
        with dbmod.connect() as conn:
            conn.execute(
                "UPDATE redeem_books SET status='void' WHERE note=?",
                (SCENARIO,),
            )
            conn.commit()
        healed = client.get("/api/dashboard", headers=h).json()["paint_chip"]
        assert healed["aligned"] is True
