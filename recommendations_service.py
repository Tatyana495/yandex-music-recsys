"""Персональные рекомендации и история прослушиваний."""
import os
import sqlite3
from contextlib import asynccontextmanager, closing
from pathlib import Path
from typing import Annotated

import pyarrow.parquet as pq
from fastapi import FastAPI, Query
from pydantic import BaseModel, Field

ROOT = Path(__file__).resolve().parent
DATA = Path(os.getenv("RECSYS_DIR", ROOT / "recsys")).resolve()
REC = DATA / "recommendations"
EVENTS = DATA / "data" / "events.parquet"
DB = Path(os.getenv("HISTORY_DB", ROOT / "history.sqlite3"))
Id = Annotated[int, Query(ge=0, le=2147483647)]
Limit = Annotated[int, Query(ge=1, le=10)]
popular = []


def ranked(name, column, filters=None):
    table = pq.read_table(REC / f"{name}.parquet", columns=[column, "rank"],
                          filters=filters, use_threads=False)
    return table.sort_by("rank")[column].to_pylist()


@asynccontextmanager
async def lifespan(app):
    expected = {
        EVENTS: {"user_id", "track_id", "started_at"},
        REC / "top_popular.parquet": {"track_id", "rank"},
        REC / "recommendations.parquet": {"user_id", "track_id", "rank"},
        REC / "similar.parquet": {"track_id", "similar_track_id", "rank"},
    }
    for path, fields in expected.items():
        if not path.is_file():
            raise RuntimeError(f"Нет файла {path}. См. README.md")
        missing = fields.difference(pq.read_schema(path).names)
        if missing:
            raise RuntimeError(f"{path}: отсутствуют столбцы {missing}")
    popular[:] = ranked("top_popular", "track_id")
    with closing(sqlite3.connect(DB)) as db:
        db.execute("CREATE TABLE IF NOT EXISTS plays "
                   "(seq INTEGER PRIMARY KEY, user_id INTEGER, track_id INTEGER, "
                   "UNIQUE(user_id, track_id))")
        db.execute("CREATE INDEX IF NOT EXISTS recent ON plays(user_id, seq DESC)")
        db.commit()
    yield


app = FastAPI(title="Рекомендации треков", lifespan=lifespan)


class Play(BaseModel):
    user_id: int = Field(ge=0, le=2147483647)
    track_id: int = Field(ge=0, le=2147483647)


@app.get("/health")
def health():
    return {"status": "ok"}


@app.post("/events", status_code=201)
def record(event: Play):
    # Повторное прослушивание поднимает трек на первое место.
    with closing(sqlite3.connect(DB, timeout=10)) as db, db:
        db.execute("INSERT OR REPLACE INTO plays(user_id,track_id) VALUES (?,?)",
                   (event.user_id, event.track_id))
    return event


def history(user_id):
    from datetime import datetime
    table = pq.read_table(EVENTS, columns=["track_id"], use_threads=False,
                          filters=[("user_id", "=", user_id),
                                   ("started_at", "<", datetime(2022, 12, 16))])
    with closing(sqlite3.connect(DB)) as db:
        recent = [row[0] for row in db.execute(
            "SELECT track_id FROM plays WHERE user_id=? ORDER BY seq DESC", (user_id,))]
    return set(table["track_id"].to_pylist()).union(recent), recent


def neighbors(track_id):
    return [t for t in ranked("similar", "similar_track_id",
                              [("track_id", "=", track_id)]) if t != track_id]


@app.get("/similar")
def similar(track_id: Id, k: Limit = 10):
    return {"track_id": track_id, "track_ids": neighbors(track_id)[:k]}


def mix(online, offline, blocked, k):
    used = set(blocked)
    result, sources = [], []

    def take(stream, source):
        for track in stream:
            if track not in used:
                used.add(track)
                result.append(track)
                sources.append(source)
                return True
        return False

    streams = [(iter(online), "online"), (iter(offline), "ranked")]
    fallback = iter(popular)
    for i in range(k):
        first, second = streams[i % 2], streams[1 - i % 2]
        if not (take(*first) or take(*second) or take(fallback, "popular")):
            break
    return result, sources


@app.get("/recommendations")
def recommend(user_id: Id, k: Limit = 10):
    blocked, recent = history(user_id)
    offline = ranked("recommendations", "track_id", [("user_id", "=", user_id)])
    # Обходим списки соседей по рангам, начиная с последнего события.
    lists = [neighbors(t) for t in recent[:3]]
    online = [items[i] for i in range(10) for items in lists if i < len(items)]
    tracks, sources = mix(online, offline, blocked, k)
    source = sources[0] if len(set(sources)) == 1 else ("mixed" if sources else "empty")
    return {"user_id": user_id, "source": source, "track_ids": tracks, "sources": sources}
