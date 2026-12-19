"""Небольшой искусственный набор для запуска без S3."""
from datetime import datetime
from pathlib import Path

import pyarrow as pa
import pyarrow.parquet as pq

root = Path(__file__).resolve().parent / "demo_data"
rec = root / "recommendations"
rec.mkdir(parents=True, exist_ok=True)
(root / "data").mkdir(exist_ok=True)
# 20 и 21 нужно исключить, а трек 22 появился только в тестовой истории.
pq.write_table(pa.table({"user_id": [0, 0, 0], "track_id": [20, 21, 22],
                         "started_at": [datetime(2022, 11, 1), datetime(2022, 12, 15),
                                        datetime(2022, 12, 16)]}), root / "data/events.parquet")
pq.write_table(pa.table({"track_id": list(range(100, 120)), "rank": list(range(1, 21))}),
               rec / "top_popular.parquet")
pq.write_table(pa.table({"user_id": [0]*10, "track_id": list(range(10, 20)),
                         "rank": list(range(1, 11))}), rec / "recommendations.parquet")
pq.write_table(pa.table({"track_id": [10]*10 + [22]*10,
                         "similar_track_id": list(range(20, 30)) + list(range(30, 40)),
                         "rank": list(range(1, 11))*2}), rec / "similar.parquet")
