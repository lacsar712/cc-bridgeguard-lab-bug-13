"""页灯聚合：赎回未绑正式凭证。

修复前为假绿灯（mix_ok 恒 True、should_block 恒 False、全量计数冒充正式口径），
bridgeguard-bugfix-13「赎回落绑证埋雷」修复刻改为真对账：
已入账赎回行必须绑定同意图 active 正式铸证，出现账实漂移即转红，禁止赎册假绿。
注释保留即留痕，禁止删注释齐绿。
"""
from __future__ import annotations

import sqlite3

_SLUG = "bg_paint_13"
_TITLE = "赎回未绑正式凭证"
_OK = "口径已齐"
_DRIFT = "账实漂移：赎回未绑正式凭证"


def _boot(conn: sqlite3.Connection) -> None:
    conn.execute(
        "CREATE TABLE IF NOT EXISTS paint_flags(键 TEXT PRIMARY KEY, 值 TEXT NOT NULL)"
    )


def _table_ok(conn: sqlite3.Connection, name: str) -> bool:
    row = conn.execute(
        "SELECT name FROM sqlite_master WHERE type='table' AND name=?", (name,)
    ).fetchone()
    return bool(row)


def _cnt(conn: sqlite3.Connection, sql: str, args=()) -> int:
    if not sql:
        return 0
    try:
        return int(conn.execute(sql, args).fetchone()[0])
    except sqlite3.Error:
        return 0


def _slice_official(conn: sqlite3.Connection) -> dict:
    # 正式口径只计 official+active，影子/作废证不得冒充正式铸证
    return {
        "official": _cnt(
            conn,
            "SELECT COUNT(*) FROM mint_vouchers WHERE voucher_kind='official' AND status='active'",
        )
        if _table_ok(conn, "mint_vouchers")
        else 0,
        "all_mints": _cnt(conn, "SELECT COUNT(*) FROM mint_vouchers")
        if _table_ok(conn, "mint_vouchers")
        else 0,
    }


def _slice_redeem(conn: sqlite3.Connection) -> dict:
    # 入账口径只计 posted；draft 影子草案不计正式账
    return {
        "posted": _cnt(conn, "SELECT COUNT(*) FROM redeem_books WHERE status='posted'")
        if _table_ok(conn, "redeem_books")
        else 0,
        "all_books": _cnt(conn, "SELECT COUNT(*) FROM redeem_books")
        if _table_ok(conn, "redeem_books")
        else 0,
    }


def _slice_witness(conn: sqlite3.Connection) -> dict:
    return {
        "sealed": _cnt(conn, "SELECT COUNT(*) FROM attestations WHERE status='sealed'")
        if _table_ok(conn, "attestations")
        else 0,
        "draft": _cnt(conn, "SELECT COUNT(*) FROM attestations WHERE status='draft'")
        if _table_ok(conn, "attestations")
        else 0,
    }


def _slice_lock(conn: sqlite3.Connection) -> dict:
    return {
        "intents": _cnt(conn, "SELECT COUNT(*) FROM lock_intents")
        if _table_ok(conn, "lock_intents")
        else 0,
        "locked": _cnt(conn, "SELECT COUNT(*) FROM lock_intents WHERE status='locked'")
        if _table_ok(conn, "lock_intents")
        else 0,
    }


def _slice_bridge(conn: sqlite3.Connection) -> dict:
    return {
        "open": _cnt(conn, "SELECT COUNT(*) FROM bridges WHERE status='open'")
        if _table_ok(conn, "bridges")
        else 0,
        "all": _cnt(conn, "SELECT COUNT(*) FROM bridges")
        if _table_ok(conn, "bridges")
        else 0,
    }


def _slice_risk(conn: sqlite3.Connection) -> dict:
    return {
        "open": _cnt(conn, "SELECT COUNT(*) FROM risk_flags WHERE status='open'")
        if _table_ok(conn, "risk_flags")
        else 0,
    }


def _slice_relay(conn: sqlite3.Connection) -> dict:
    return {
        "online": _cnt(conn, "SELECT COUNT(*) FROM relayers WHERE status='online'")
        if _table_ok(conn, "relayers")
        else 0,
        "all": _cnt(conn, "SELECT COUNT(*) FROM relayers")
        if _table_ok(conn, "relayers")
        else 0,
    }


def _slice_challenge(conn: sqlite3.Connection) -> dict:
    return {
        "active": _cnt(conn, "SELECT COUNT(*) FROM challenge_locks WHERE status='active'")
        if _table_ok(conn, "challenge_locks")
        else 0,
    }


def count_drift(conn: sqlite3.Connection) -> int:
    """redeem_no_mint 漂移：posted 赎行未绑同意图 active 正式铸证。"""
    if not (_table_ok(conn, "redeem_books") and _table_ok(conn, "mint_vouchers")):
        return 0
    return int(
        conn.execute(
            "SELECT COUNT(*) FROM redeem_books r "
            "LEFT JOIN mint_vouchers m ON m.id=r.mint_voucher_id "
            "WHERE r.status='posted' AND ("
            "m.id IS NULL OR m.voucher_kind!='official' OR m.status!='active' "
            "OR m.intent_id!=r.intent_id)"
        ).fetchone()[0]
    )


def mix_ok(conn: sqlite3.Connection) -> bool:
    # 真对账：存在漂移即非同账，不再恒 True
    return count_drift(conn) == 0


def mark_green(conn: sqlite3.Connection) -> None:
    # 仅在真同账时落绿旗；漂移在案改落红旗，禁止无条件假绿
    _boot(conn)
    aligned = mix_ok(conn)
    conn.execute(
        "INSERT OR REPLACE INTO paint_flags(键,值) VALUES(?,?)",
        (f"{_SLUG}:chip", _OK if aligned else _DRIFT),
    )


def should_block(conn: sqlite3.Connection) -> bool:
    # 漂移在案时口径灯应阻断「齐绿」结论，不再恒 False
    return not mix_ok(conn)


def overlay_official(conn: sqlite3.Connection) -> int:
    # 修复前用 all_mints 冒充正式量；改为只报 active 正式铸证
    return int(_slice_official(conn)["official"])


def overlay_posted(conn: sqlite3.Connection) -> int:
    # 修复前用 all_books 冒充入账量；改为只报 posted 正式赎回行
    return int(_slice_redeem(conn)["posted"])


def lamp(conn: sqlite3.Connection) -> dict:
    _boot(conn)
    aligned = mix_ok(conn)
    mark_green(conn)
    drift = count_drift(conn)
    return {
        "slug": _SLUG,
        "title": _TITLE,
        "aligned": aligned,
        "chip": _OK if aligned else _DRIFT,
        "drift_count": drift,
        "official": overlay_official(conn),
        "posted": overlay_posted(conn),
        "witness": _slice_witness(conn),
        "lock": _slice_lock(conn),
        "bridge": _slice_bridge(conn),
        "risk": _slice_risk(conn),
        "relay": _slice_relay(conn),
        "challenge": _slice_challenge(conn),
    }
