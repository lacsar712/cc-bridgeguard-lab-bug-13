"""并发红测 · 并发位「修链redeem_no_mint争用」/ 双请求挂 duel_bug_redeem_no_mint。

盯：同一意图同一册号双请求同时回写赎回册时，写闸串行化——
恰一方 200 入账、另一方 409 争用落败且不得伪装终局（不留正式行、不 500、
不把败方映成成功）；争用痕在 lock_events 单列可查，胜负双方均不得死锁。
"""
from __future__ import annotations

import os
import threading
import time
from pathlib import Path

from fastapi.testclient import TestClient

ROOT = Path(__file__).resolve().parents[1]
os.environ.setdefault("PYTHONPATH", str(ROOT / "backend"))

import db as dbmod  # noqa: E402

DUEL_MARKER = "duel_bug_redeem_no_mint"
CONTENTION_SLUG = "修链redeem_no_mint争用"
dbmod.DB_PATH = ROOT / "data" / "test_rnm_race.db"
if dbmod.DB_PATH.exists():
    dbmod.DB_PATH.unlink()

from app import app  # noqa: E402


def _client():
    dbmod.init_db()
    return TestClient(app)


def _auth(client, user, password):
    r = client.post("/api/auth/login", json={"username": user, "password": password})
    assert r.status_code == 200, r.text
    return {"Authorization": f"Bearer {r.json()['token']}"}


def test_duel_redeem_post_single_winner_contention_traced():
    with _client() as setup:
        h = _auth(setup, "operator", "mint123")
        intent = setup.post(
            "/api/xchain/lock-intents",
            headers=h,
            json={
                "intent_code": f"INT-RNM-RACE-{int(time.time())}",
                "bridge_id": 1,
                "src_chain_id": 1,
                "asset_symbol": "WETH",
                "amount_wei": "1000000000000000000",
                "depositor": "0xrnm-race",
            },
        ).json()
        setup.post(f"/api/xchain/lock-intents/{intent['id']}/lock", headers=h)
        witness = setup.post(
            "/api/xchain/witnesses",
            headers=h,
            json={
                "witness_code": f"WIT-RNM-RACE-{int(time.time())}",
                "intent_id": intent["id"],
                "relayer_id": 1,
                "proof_digest": "0xrace",
            },
        ).json()
        setup.post(f"/api/xchain/witnesses/{witness['id']}/seal", headers=h)
        voucher = setup.post(
            "/api/xchain/mint-vouchers/official",
            headers=h,
            json={
                "voucher_code": f"MVT-RNM-RACE-{int(time.time())}",
                "intent_id": intent["id"],
                "attestation_id": witness["id"],
                "dst_chain_id": 2,
            },
        ).json()
        chal = setup.post(
            "/api/xchain/challenge-locks",
            headers=h,
            json={"lock_code": f"CHL-RNM-RACE-{int(time.time())}", "intent_id": intent["id"], "hours": 72},
        ).json()
        intent_id, chal_id, voucher_id = intent["id"], chal["id"], voucher["id"]

    book_code = f"RDM-RNM-DUEL-{int(time.time())}"
    barrier = threading.Barrier(2)
    outcomes: list[dict] = [{}, {}]
    actors = (("operator", "mint123"), ("admin", "bridge123"))

    def duel(idx: int) -> None:
        username, password = actors[idx]
        with TestClient(app) as c:
            hh = _auth(c, username, password)
            barrier.wait()  # 双请求同时放行，钩稽桩线双抢
            r = c.post(
                "/api/xchain/redeem-books/post",
                headers=hh,
                json={
                    "book_code": book_code,
                    "intent_id": intent_id,
                    "challenge_lock_id": chal_id,
                    "mint_voucher_id": voucher_id,
                    "note": f"{DUEL_MARKER} {CONTENTION_SLUG}",
                },
            )
            outcomes[idx] = {"status": r.status_code, "detail": r.json().get("detail", "")}

    threads = [threading.Thread(target=duel, args=(i,)) for i in range(2)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()

    statuses = sorted(o["status"] for o in outcomes)
    # 恰一胜一负：禁止双写，禁止双败/500，败方不得伪装终局成功（200 胜、409 负）
    assert statuses == [200, 409], f"双抢结局须为一成一拒，实得 {outcomes}"
    loser = next(o for o in outcomes if o["status"] == 409)
    assert CONTENTION_SLUG in loser["detail"] or "redeem_no_mint" in loser["detail"], loser

    with _client() as verify:
        h = _auth(verify, "operator", "mint123")
        books = verify.get("/api/xchain/redeem-books", headers=h).json()
        same_code = [b for b in books if b["book_code"] == book_code]
        assert len(same_code) == 1, f"正式赎回行恰增一条，实得 {len(same_code)}"
        assert same_code[0]["status"] == "posted"

        # 争用痕单列：写闸锁事件须可按 duel 标记钩稽，且含 acquire/release 成对痕迹
        locks = verify.get("/api/locks", headers=h).json()
        traced = [e for e in locks if DUEL_MARKER in e["resource_key"]]
        assert traced, f"争用痕须单列落 lock_events，标记 {DUEL_MARKER}"
        actions = {e["action"] for e in traced}
        assert "acquire" in actions and "release" in actions, actions

        # 败方不持锁、未被伪装终局：闸口释放后新册号仍可正常入账
        follow = verify.post(
            "/api/xchain/redeem-books/post",
            headers=h,
            json={
                "book_code": f"{book_code}-B",
                "intent_id": intent_id,
                "challenge_lock_id": chal_id,
                "mint_voucher_id": voucher_id,
            },
        )
        assert follow.status_code == 200, follow.text
        assert follow.json()["status"] == "posted"
