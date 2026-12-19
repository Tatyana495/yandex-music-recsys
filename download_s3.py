"""Загрузить недостающие файлы сервиса из личного бакета."""
import os
from pathlib import Path

import boto3
from dotenv import load_dotenv
import pyarrow.parquet as pq

root = Path(__file__).resolve().parent
load_dotenv(root / ".env")
bucket = os.getenv("S3_BUCKET_NAME") or os.getenv("S3_BUCKET")
if not bucket:
    raise SystemExit("Укажите S3_BUCKET_NAME в .env")
s3 = boto3.client("s3", endpoint_url=os.getenv("S3_ENDPOINT_URL") or "https://storage.yandexcloud.net",
                  region_name="ru-central1")
for name in ("data/events", "recommendations/top_popular",
             "recommendations/recommendations", "recommendations/similar"):
    key = f"recsys/{name}.parquet"
    path = root / key
    path.parent.mkdir(parents=True, exist_ok=True)
    size = s3.head_object(Bucket=bucket, Key=key)["ContentLength"]
    if not path.exists():
        temp = path.with_suffix(".partial")
        s3.download_file(bucket, key, str(temp))
        if temp.stat().st_size != size:
            raise RuntimeError(f"Файл загружен не полностью: {key}")
        pq.ParquetFile(temp)
        temp.replace(path)
    if path.stat().st_size != size:
        raise RuntimeError(f"Размер местного файла отличается от S3: {key}. Проверьте версию.")
    print(key, pq.ParquetFile(path).metadata.num_rows)
