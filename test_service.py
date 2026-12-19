"""Запуск отдельного Uvicorn и проверка ответов по HTTP."""
import os
import socket
import subprocess
import sys
import tempfile
import time
from datetime import datetime
from pathlib import Path

import httpx
import pyarrow.parquet as pq

ROOT = Path(__file__).resolve().parent
DATA = Path(os.getenv("RECSYS_DIR", ROOT / "recsys")).resolve()
REC = DATA / "recommendations"


def check(condition, message):
    if not condition:
        raise AssertionError(message)


def run(url):
    with httpx.Client(base_url=url, timeout=30, trust_env=False) as client:
        def get(user, k=10):
            response = client.get("/recommendations", params={"user_id": user, "k": k})
            response.raise_for_status()
            body = response.json()
            tracks = body["track_ids"]
            check(body["user_id"] == user and len(tracks) == len(set(tracks)) == k,
                  "Неверный пользователь, размер выдачи или дубликаты")
            return body

        def play(user, track):
            response = client.post("/events", json={"user_id": user, "track_id": track})
            check(response.status_code == 201, response.text)

        def ids(name, filters=None, column="track_id"):
            return pq.read_table(REC / (name + ".parquet"), filters=filters).sort_by(
                "rank")[column].to_pylist()

        cold = get(2000000)
        check(cold["track_ids"] == ids("top_popular")[:10] and cold["source"] == "popular",
              "Неверный общий топ")
        print("1. OK | Новый пользователь | GET /recommendations |", cold)

        seen = set(pq.read_table(DATA / "data/events.parquet", columns=["track_id"],
                                  filters=[("user_id", "=", 0),
                                           ("started_at", "<", datetime(2022, 12, 16))])
                   ["track_id"].to_pylist())
        check(bool(seen), "Отсутствует история пользователя 0")
        offline = ids("recommendations", [("user_id", "=", 0)])
        warm = get(0)
        check(warm["track_ids"] == offline[:10] and warm["source"] == "ranked"
              and seen.isdisjoint(warm["track_ids"]), "Ошибка персонального списка")
        print("2. OK | Без онлайн-истории | GET /recommendations |", warm)

        seed = offline[0]
        play(0, seed)
        print("POST /events | 201 | user_id=0 track_id=", seed)
        mixed = get(0)
        tracks = mixed["track_ids"]
        seen.add(seed)
        expected = [t for t in ids("similar", [("track_id", "=", seed)], "similar_track_id")
                    if t not in seen]
        check(expected and tracks[0] == expected[0] and seen.isdisjoint(tracks),
              "Не учтена история или неверно выбран ближайший сосед")
        check(mixed["source"] == "mixed" and mixed["sources"][:2] == ["online", "ranked"]
              and tracks[1] == next(t for t in offline if t not in seen and t != tracks[0]),
              "Нарушен порядок смешивания")
        print("3. OK | После прослушивания | GET /recommendations |", mixed)

        play(0, seed)
        check(get(0) == mixed, "Повтор события изменил список соседей")
        play(0, tracks[0])
        check((seen | {tracks[0]}).isdisjoint(get(0)["track_ids"]), "Повтор прослушанного")
        check(get(2000000) == cold, "События другого пользователя изменили выдачу")
        check(get(0, 3)["track_ids"] == get(0)["track_ids"][:3], "Неверное ограничение k")
        check(client.get("/recommendations?user_id=0&k=11").status_code == 422, "Проверка k")
        check(client.post("/events", json={"user_id": -1, "track_id": 5}).status_code == 422,
              "Принят отрицательный user_id")
        play(2000000, 2147483647)
        check(get(2000000) == cold, "Неверная выдача при отсутствии соседей")
        print("OK | Повтор, два события, изоляция историй, k, ошибки ввода, нет соседей")


def main():
    print("Набор данных:", DATA.name, flush=True)
    with tempfile.TemporaryDirectory() as tmp:
        with socket.socket() as sock:
            sock.bind(("127.0.0.1", 0))
            port = sock.getsockname()[1]
        url = f"http://127.0.0.1:{port}"
        env = dict(os.environ, HISTORY_DB=str(Path(tmp) / "test.sqlite3"), RECSYS_DIR=str(DATA))
        process = subprocess.Popen([sys.executable, "-m", "uvicorn", "recommendations_service:app",
                                    "--host", "127.0.0.1", "--port", str(port), "--log-level", "warning"],
                                   cwd=ROOT, env=env)
        try:
            with httpx.Client(trust_env=False, timeout=2) as client:
                for _ in range(300):
                    if process.poll() is not None:
                        raise RuntimeError("Uvicorn завершился при запуске")
                    try:
                        if client.get(url + "/health").status_code == 200:
                            break
                    except httpx.TransportError:
                        pass
                    time.sleep(0.1)
                else:
                    raise TimeoutError("Сервис не ответил")
            run(url)
        finally:
            process.terminate()
            try:
                process.wait(timeout=10)
            except subprocess.TimeoutExpired:
                process.kill()
                process.wait()
    print("Все три сценария и дополнительные проверки пройдены.")


if __name__ == "__main__":
    main()
