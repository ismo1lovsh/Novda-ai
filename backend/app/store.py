"""Ma'lumotlar ombori: DuckDB faylini ishga tushishda xotiraga yuklaydi (fayl qulflanmaydi).

Geokodlash fonda davom etayotgan bo'lsa, `refresh_geocode()` yangi koordinatalarni qo'shadi.
"""
from __future__ import annotations

import json
import threading
import time
from dataclasses import dataclass, field
from pathlib import Path

import duckdb
import pandas as pd

from app.config import settings

TABLES = [
    "prices", "pharmacies", "pharmacy_region_stats", "districts", "district_neighbors", "regions_geo",
    "siat_indicators", "osm_pharmacies", "osm_health", "osm_places", "law_docs", "law_chunks", "meta_tables",
]

PRECISION_RANK = {"uy": 4, "ko'cha": 3, "MFY": 2, "tuman": 1}


class DataMissing(RuntimeError):
    pass


@dataclass
class Store:
    path: Path
    frames: dict[str, pd.DataFrame] = field(default_factory=dict)
    loaded_at: str = ""
    geo_refreshed_at: str | None = None
    _lock: threading.Lock = field(default_factory=threading.Lock)

    @classmethod
    def load(cls, path: Path | None = None) -> "Store":
        path = Path(path or settings.db_path)
        if not path.exists():
            raise DataMissing(
                f"Baza topilmadi: {path}. Avval:  cd backend; ..\\.venv\\Scripts\\python -m etl.build_all"
            )
        con = duckdb.connect(str(path), read_only=True)
        try:
            existing = {r[0] for r in con.execute("SELECT table_name FROM information_schema.tables").fetchall()}
            frames = {t: con.execute(f'SELECT * FROM "{t}"').df() for t in TABLES if t in existing}
            if "build_report" in existing:
                rep = con.execute("SELECT report_json FROM build_report").fetchone()
                frames["_build_report"] = pd.DataFrame([{"json": rep[0] if rep else "{}"}])
        finally:
            con.close()
        s = cls(path=path, frames=frames, loaded_at=time.strftime("%Y-%m-%dT%H:%M:%S"))
        s._prepare()
        s.refresh_geocode()
        return s

    # ------------------------------------------------------------------
    def _prepare(self) -> None:
        d = self.frames.get("districts")
        if d is not None:
            d["district_id"] = d["district_key"] + "|" + d["region"]
        ph = self.frames.get("pharmacies")
        if ph is not None:
            ph["id"] = ph["id"].astype(str)

    def df(self, name: str) -> pd.DataFrame:
        if name not in self.frames:
            raise DataMissing(f"Jadval yo'q: {name}")
        return self.frames[name]

    @property
    def build_report(self) -> dict:
        f = self.frames.get("_build_report")
        if f is None or not len(f):
            return {}
        try:
            return json.loads(f.iloc[0]["json"])
        except Exception:  # noqa: BLE001
            return {}

    def refresh_geocode(self) -> int:
        """Fon geokodlash natijalarini (data/cache/geocode.sqlite) dorixonalar jadvaliga qo'shadi."""
        try:
            from etl.geocode import load_results
        except Exception:  # noqa: BLE001
            return 0
        geo = load_results()
        if not len(geo):
            return 0
        with self._lock:
            ph = self.frames["pharmacies"]
            g = geo.set_index("pharmacy_id")
            idx = ph["id"].isin(g.index)
            if not idx.any():
                return 0
            sub = g.loc[ph.loc[idx, "id"]]
            new_rank = sub["precision"].map(PRECISION_RANK).fillna(0).to_numpy()
            old_rank = ph.loc[idx, "precision"].map(PRECISION_RANK).fillna(0).to_numpy()
            better = new_rank >= old_rank
            rows = ph.index[idx][better]
            src = sub[better]
            ph.loc[rows, "lat"] = src["lat"].to_numpy()
            ph.loc[rows, "lon"] = src["lon"].to_numpy()
            ph.loc[rows, "precision"] = src["precision"].to_numpy()
            ph.loc[rows, "geo_method"] = src["method"].to_numpy()
            ph.loc[rows, "geo_matched"] = src["matched"].to_numpy()
            self.geo_refreshed_at = time.strftime("%Y-%m-%dT%H:%M:%S")
            return int(len(rows))

    def geocode_summary(self) -> dict:
        ph = self.frames.get("pharmacies")
        if ph is None:
            return {}
        counts = ph["precision"].fillna("yo'q").value_counts().to_dict()
        status = {}
        try:
            from etl.geocode import DB_PATH, connect, get_status
            if DB_PATH.exists():
                con = connect()
                status = get_status(con)
                con.close()
        except Exception:  # noqa: BLE001
            pass
        return {"precision_counts": counts, "total": int(len(ph)), "status": status,
                "refreshed_at": self.geo_refreshed_at}


_store: Store | None = None
_store_lock = threading.Lock()


def get_store() -> Store:
    global _store
    with _store_lock:
        if _store is None:
            _store = Store.load()
        return _store


def set_store(s: Store | None) -> None:
    global _store
    with _store_lock:
        _store = s
