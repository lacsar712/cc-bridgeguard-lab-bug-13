"""赎回册回写 — 须挑战期锁。

bridgeguard-bugfix-13「赎回落绑证埋雷」修复刻：
- 甲路径（整笔拒写）：无 active 正式铸证（影子证/作废证/跨意图证）回写赎回册，
  一律 409 并回滚，正式赎回行零增，禁止无证赎入账。
- 乙路径（影子升正）：无证赎只允许落 draft 影子草案；补绑本意图正式凭证后，
  由 /bind-voucher 把铸证号写回赎入账并投影升正，禁止只改队列角标。
- 写闸争用「修链redeem_no_mint争用」：同意图赎回经 lock_events 串行化，
  败方拿干净 409，不伪装终局、不留正式行；争用痕单列可钩稽。
"""
from __future__ import annotations

import sqlite3
import time

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field

from auth import current_user, require_roles
from db import audit, connect, row_to_dict, rows_to_list, record_change
from locks import release, try_acquire
from policies import require_challenge_active, require_official_voucher_for_intent

router = APIRouter(prefix="/api/xchain/redeem-books", tags=["redeem-books"])

# 并发位固定标记：双请求 duel_bug_redeem_no_mint 争用痕在 lock_events 单列可查
DUEL_PREFIX = "duel_bug_redeem_no_mint"
CONTENTION_SLUG = "修链redeem_no_mint争用"


class RedeemBody(BaseModel):
    book_code: str = Field(min_length=2, max_length=40)
    intent_id: int
    challenge_lock_id: int
    mint_voucher_id: int
    redeem_amount: str = "0"
    note: str = ""


class BindVoucherBody(BaseModel):
    mint_voucher_id: int


def _book_join_sql() -> str:
    # 赎账附铸证号与证种：赎回册诚实暴露绑定的是正式证还是影子证，禁赎册叠绿
    return (
        "SELECT r.*, m.voucher_code, m.voucher_kind "
        "FROM redeem_books r LEFT JOIN mint_vouchers m ON m.id=r.mint_voucher_id"
    )


@router.get("")
def list_books(user=Depends(current_user)):
    with connect() as conn:
        return rows_to_list(
            conn.execute(f"{_book_join_sql()} ORDER BY r.id DESC").fetchall()
        )


def _acquire_redeem_gate(conn: sqlite3.Connection, resource_key: str, holder: str) -> None:
    # 主闸另段：写闸争用独立判句，禁止与业务校验混句
    if not try_acquire(conn, resource_key, holder, CONTENTION_SLUG):
        raise HTTPException(
            409,
            f"写闸争用落败（{CONTENTION_SLUG}）：同资源赎回串行处理，败方整笔不写、不伪装终局",
        )


@router.post("/post")
def post_redeem_book(body: RedeemBody, user=Depends(require_roles("operator", "admin"))):
    with connect() as conn:
        # 写闸在前：双抢时一方持闸入账，另一方干净 409，争用痕落 lock_events
        resource_key = f"{DUEL_PREFIX}:intent:{body.intent_id}"
        _acquire_redeem_gate(conn, resource_key, user["username"])
        try:
            before = conn.execute(
                "SELECT COUNT(*) c FROM redeem_books WHERE status='posted'"
            ).fetchone()["c"]
            chal = require_challenge_active(conn, body.intent_id)
            if chal["id"] != body.challenge_lock_id:
                raise HTTPException(409, "挑战锁与意图不匹配")
            # 赎绑证硬闸：跨文件核对铸造服务凭证，非本意图 active 正式证整笔拒写
            mint = require_official_voucher_for_intent(conn, body.mint_voucher_id, body.intent_id)
            if conn.execute(
                "SELECT id FROM redeem_books WHERE book_code=?", (body.book_code,)
            ).fetchone():
                raise HTTPException(
                    409, f"册号重复（{CONTENTION_SLUG}）：争用落败整笔不写，redeem_no_mint 败方不伪装终局"
                )
            try:
                cur = conn.execute(
                    "INSERT INTO redeem_books(book_code,intent_id,challenge_lock_id,mint_voucher_id,status,"
                    "redeem_amount,posted_at,posted_by,note) VALUES(?,?,?,?,?,?,?,?,?)",
                    (
                        body.book_code,
                        body.intent_id,
                        body.challenge_lock_id,
                        body.mint_voucher_id,
                        "posted",
                        body.redeem_amount or mint["minted_amount"],
                        time.time(),
                        user["username"],
                        body.note,
                    ),
                )
            except sqlite3.IntegrityError:
                # 并发兜底：唯一册号冲突也按争用落败处理，禁止 500 伪装终局
                raise HTTPException(409, f"册号争用（{CONTENTION_SLUG}），败方整笔不写")
            bid = cur.lastrowid
            after = conn.execute(
                "SELECT COUNT(*) c FROM redeem_books WHERE status='posted'"
            ).fetchone()["c"]
            if after != before + 1:
                conn.rollback()
                raise HTTPException(500, "赎回册计数异常")
            conn.execute(
                "UPDATE lock_intents SET status='redeeming' WHERE id=?", (body.intent_id,)
            )
            audit(conn, user["username"], "redeem.post", body.book_code, body.redeem_amount)
            record_change(conn, "redeem_books", bid, "status", "draft", "posted", user["username"])
            conn.commit()
            row = conn.execute(
                f"{_book_join_sql()} WHERE r.id=?", (bid,)
            ).fetchone()
            return row_to_dict(row)
        finally:
            # 无论成败都释放写闸并留痕，败方不持锁、后续请求可正常入账
            release(conn, resource_key, user["username"])
            conn.commit()


@router.post("/shadow")
def shadow_redeem(body: RedeemBody, user=Depends(require_roles("operator", "admin"))):
    # 乙路径：无证赎只落影子赎草案（draft），不写 posted_at、不计正式账
    with connect() as conn:
        if conn.execute(
            "SELECT id FROM redeem_books WHERE book_code=?", (body.book_code,)
        ).fetchone():
            raise HTTPException(409, "册号重复")
        cur = conn.execute(
            "INSERT INTO redeem_books(book_code,intent_id,challenge_lock_id,mint_voucher_id,status,redeem_amount,"
            "posted_at,posted_by,note) VALUES(?,?,?,?,?,?,?,?,?)",
            (
                body.book_code,
                body.intent_id,
                body.challenge_lock_id,
                body.mint_voucher_id,
                "draft",
                body.redeem_amount,
                None,
                user["username"],
                body.note,
            ),
        )
        audit(conn, user["username"], "redeem.shadow", body.book_code, "影子赎草案待绑正式凭证")
        conn.commit()
        row = conn.execute(
            f"{_book_join_sql()} WHERE r.id=?", (cur.lastrowid,)
        ).fetchone()
        return row_to_dict(row)


@router.post("/{book_id}/bind-voucher")
def bind_official_voucher(
    book_id: int, body: BindVoucherBody, user=Depends(require_roles("operator", "admin"))
):
    """影子赎草案补绑正式铸证后投影升正：铸证号必须写回赎入账。"""
    with connect() as conn:
        resource_key = f"{DUEL_PREFIX}:book:{book_id}"
        _acquire_redeem_gate(conn, resource_key, user["username"])
        try:
            book = conn.execute(
                f"{_book_join_sql()} WHERE r.id=?", (book_id,)
            ).fetchone()
            if not book:
                raise HTTPException(404, "赎回册不存在")
            if book["status"] != "draft":
                raise HTTPException(409, "仅影子草案可补绑正式凭证升正")
            chal = require_challenge_active(conn, book["intent_id"])
            if book["challenge_lock_id"] != chal["id"]:
                raise HTTPException(409, "挑战锁与意图不匹配")
            # 绑证硬闸：只接受本意图 active 正式凭证，影子证不得升正
            mint = require_official_voucher_for_intent(
                conn, body.mint_voucher_id, book["intent_id"]
            )
            old_voucher = book["mint_voucher_id"]
            conn.execute(
                "UPDATE redeem_books SET mint_voucher_id=?, status='posted', posted_at=?, posted_by=? "
                "WHERE id=?",
                (mint["id"], time.time(), user["username"], book_id),
            )
            # 修链须把铸证绑定写回赎入账：记录铸证号变更，禁只改赎回队列角标
            record_change(
                conn,
                "redeem_books",
                book_id,
                "mint_voucher_id",
                str(old_voucher),
                str(mint["id"]),
                user["username"],
            )
            record_change(conn, "redeem_books", book_id, "status", "draft", "posted", user["username"])
            conn.execute(
                "UPDATE lock_intents SET status='redeeming' WHERE id=?", (book["intent_id"],)
            )
            audit(
                conn,
                user["username"],
                "redeem.bind_voucher",
                book["book_code"],
                f"补绑正式铸证 {mint['voucher_code']} 投影升正",
            )
            conn.commit()
            row = conn.execute(
                f"{_book_join_sql()} WHERE r.id=?", (book_id,)
            ).fetchone()
            return row_to_dict(row)
        finally:
            release(conn, resource_key, user["username"])
            conn.commit()
