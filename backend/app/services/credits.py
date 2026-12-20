"""Kreditlar hisobi (serverda). Qurilma anonim ID bilan aniqlanadi — ism, telefon va boshqa profil ma'lumotlari saqlanmaydi.

Har oy boshida tarif bo'yicha kreditlar yangilanadi. To'lov tizimi (Click, Payme) hali ulanmagan.
"""
from __future__ import annotations

import re
import sqlite3
import threading
import time

from app.config import TARIFFS, settings

DB = settings.cache_dir / "credits.sqlite"
_lock = threading.Lock()
_ID_RE = re.compile(r"^[A-Za-z0-9\-_]{8,64}$")


def _con() -> sqlite3.Connection:
    con = sqlite3.connect(DB, timeout=10)
    con.execute("""CREATE TABLE IF NOT EXISTS accounts (
        device_id TEXT PRIMARY KEY, tariff TEXT, balance INTEGER, period TEXT, updated_at TEXT)""")
    return con


def _period() -> str:
    return time.strftime("%Y-%m")


def valid_id(device_id: str | None) -> bool:
    return bool(device_id and _ID_RE.match(device_id))


def get(device_id: str) -> dict:
    with _lock:
        con = _con()
        try:
            row = con.execute("SELECT tariff, balance, period FROM accounts WHERE device_id=?", (device_id,)).fetchone()
            if row is None:
                t = TARIFFS["nihol"]
                row = ("nihol", t.monthly_credits, _period())
                con.execute("INSERT INTO accounts VALUES (?,?,?,?,?)", (device_id, *row, time.strftime("%Y-%m-%dT%H:%M:%S")))
                con.commit()
            tariff, balance, period = row
            if period != _period():  # yangi oy — kreditlar yangilanadi
                balance = TARIFFS[tariff].monthly_credits
                period = _period()
                con.execute("UPDATE accounts SET balance=?, period=?, updated_at=? WHERE device_id=?",
                            (balance, period, time.strftime("%Y-%m-%dT%H:%M:%S"), device_id))
                con.commit()
            t = TARIFFS[tariff]
            return {"tariff": tariff, "balance": balance, "period": period, "monthly": t.monthly_credits,
                    "allows": sorted(t.allows)}
        finally:
            con.close()


def cost_of(kind: str, voice: bool = False) -> int:
    base = {"law_short": 1}.get(kind, settings.credit_costs.get(kind, 1))
    return base + (settings.credit_costs["voice"] if voice else 0)


def allowed(device_id: str, kind: str) -> bool:
    acc = get(device_id)
    k = "simple" if kind in ("simple",) else kind
    return k in acc["allows"]


def charge(device_id: str, amount: int) -> dict:
    """Kreditni yechadi. Yetmasa — o'zgartirmaydi va ok=False qaytaradi."""
    acc = get(device_id)
    with _lock:
        if acc["balance"] < amount:
            return {**acc, "ok": False, "needed": amount}
        con = _con()
        try:
            con.execute("UPDATE accounts SET balance=balance-?, updated_at=? WHERE device_id=?",
                        (amount, time.strftime("%Y-%m-%dT%H:%M:%S"), device_id))
            con.commit()
        finally:
            con.close()
    acc = get(device_id)
    return {**acc, "ok": True, "charged": amount}


def refund(device_id: str, amount: int) -> None:
    with _lock:
        con = _con()
        try:
            con.execute("UPDATE accounts SET balance=balance+? WHERE device_id=?", (amount, device_id))
            con.commit()
        finally:
            con.close()


def demo_activate(device_id: str, tariff: str) -> dict:
    """Demo rejim: to'lovsiz tarifni yoqish (xakaton namoyishi uchun). Haqiqiy to'lov — tez orada."""
    if not settings.demo_mode:
        raise PermissionError("demo_disabled")
    if tariff not in TARIFFS:
        raise ValueError("unknown_tariff")
    get(device_id)
    with _lock:
        con = _con()
        try:
            con.execute("UPDATE accounts SET tariff=?, balance=?, period=?, updated_at=? WHERE device_id=?",
                        (tariff, TARIFFS[tariff].monthly_credits, _period(), time.strftime("%Y-%m-%dT%H:%M:%S"), device_id))
            con.commit()
        finally:
            con.close()
    return get(device_id)
