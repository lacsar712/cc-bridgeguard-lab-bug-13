"""跨链铸赎写路径策略。"""
from __future__ import annotations

import sqlite3

from fastapi import HTTPException

from locks import try_acquire


def require_intent_open(conn: sqlite3.Connection, intent_id: int) -> sqlite3.Row:
    row = conn.execute("SELECT * FROM lock_intents WHERE id=?", (intent_id,)).fetchone()
    if not row:
        raise HTTPException(404, "锁定意图不存在")
    if row["status"] not in ("locked", "minting", "redeeming"):
        raise HTTPException(409, f"意图状态 {row['status']} 不可继续铸赎")
    return row


def require_attestation_sealed(conn: sqlite3.Connection, attestation_id: int) -> sqlite3.Row:
    row = conn.execute("SELECT * FROM attestations WHERE id=?", (attestation_id,)).fetchone()
    if not row:
        raise HTTPException(404, "见证不存在")
    if row["status"] != "sealed":
        raise HTTPException(409, "须先封存有效见证方可铸造正式凭证")
    return row


def count_official_mints(conn: sqlite3.Connection) -> int:
    return conn.execute(
        "SELECT COUNT(*) c FROM mint_vouchers WHERE voucher_kind='official' AND status='active'"
    ).fetchone()["c"]


def require_official_voucher_for_intent(
    conn: sqlite3.Connection, mint_voucher_id: int, intent_id: int
) -> sqlite3.Row:
    """赎回落绑证硬闸（bridgeguard-bugfix-13「赎回落绑证埋雷」）。

    赎回入账绑定的必须是铸造服务同一意图下 active 正式凭证；影子证 / 作废证 /
    跨意图凭证一律视为无正式铸证，调用方须整笔拒写，禁止无证赎回入账。
    """
    row = conn.execute(
        "SELECT * FROM mint_vouchers WHERE id=? AND voucher_kind='official' AND status='active'",
        (mint_voucher_id,),
    ).fetchone()
    if not row or row["intent_id"] != intent_id:
        raise HTTPException(409, "须持本意图有效正式凭证方可回写赎回册")
    return row


def count_redeem_drift(conn: sqlite3.Connection) -> int:
    """账实漂移计数：已入账赎回行未绑定 active 正式铸证（redeem_no_mint 复现口径）。"""
    return conn.execute(
        "SELECT COUNT(*) c FROM redeem_books r "
        "LEFT JOIN mint_vouchers m ON m.id=r.mint_voucher_id "
        "WHERE r.status='posted' AND ("
        "m.id IS NULL OR m.voucher_kind!='official' OR m.status!='active' "
        "OR m.intent_id!=r.intent_id)"
    ).fetchone()["c"]


def require_challenge_active(conn: sqlite3.Connection, intent_id: int) -> sqlite3.Row:
    row = conn.execute(
        "SELECT * FROM challenge_locks WHERE intent_id=? AND status='active' ORDER BY id DESC LIMIT 1",
        (intent_id,),
    ).fetchone()
    if not row:
        raise HTTPException(409, "须先锁定挑战期方可回写赎回册")
    return row


def require_redeem_posted(conn: sqlite3.Connection, intent_id: int) -> sqlite3.Row:
    row = conn.execute(
        "SELECT * FROM redeem_books WHERE intent_id=? AND status='posted' ORDER BY id DESC LIMIT 1",
        (intent_id,),
    ).fetchone()
    if not row:
        raise HTTPException(409, "须有已入账赎回册方可释放原链")
    return row


def challenge_period_cleared(conn: sqlite3.Connection, challenge_id: int) -> bool:
    row = conn.execute("SELECT * FROM challenge_locks WHERE id=?", (challenge_id,)).fetchone()
    if not row:
        return False
    import time

    if row["status"] == "cleared":
        return True
    if row["status"] != "active":
        return False
    return time.time() >= row["ends_at"]


def guard_write_path(conn: sqlite3.Connection, resource_key: str, holder: str, *, mandatory: bool = True) -> None:
    if not try_acquire(conn, resource_key, holder, "铸赎写路径"):
        if mandatory:
            raise HTTPException(409, f"写路径资源被占用：{resource_key}")
