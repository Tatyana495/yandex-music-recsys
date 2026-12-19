"""Check the six objects against the outputs of this run, without modifying S3."""
import hashlib
import os
from pathlib import Path
import boto3
import pyarrow.parquet as pq
from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parent
EXPECTED = {
    'data/items': 1_000_000, 'data/events': 222_629_898,
    'recommendations/top_popular': 1000,
    'recommendations/personal_als': 40_276_980,
    'recommendations/similar': 9_996_950,
    'recommendations/recommendations': 13_425_660,
}

def digest(stream):
    checksum = hashlib.sha256()
    for block in iter(lambda: stream.read(8 * 1024 * 1024), b''):
        checksum.update(block)
    return checksum.hexdigest()

def verify(client, bucket, root=ROOT, expected=EXPECTED):
    passed = 0
    for name, rows in expected.items():
        key = f'recsys/{name}.parquet'
        path = root / key
        try:
            meta = client.head_object(Bucket=bucket, Key=key)
            size = meta['ContentLength']
            if size <= 0 or size != path.stat().st_size:
                raise ValueError('Размер не совпадает')
            if pq.ParquetFile(path).metadata.num_rows != rows:
                raise ValueError('Неверное число строк')
            with path.open('rb') as local:
                wanted = digest(local)
            response = client.get_object(Bucket=bucket, Key=key, IfMatch=meta['ETag'])
            with response['Body'] as remote:
                if digest(remote) != wanted:
                    raise ValueError('Не совпадает SHA-256')
            print(f'OK  {key}  {rows} строк  {size} байт  SHA-256 {wanted}',flush=True)
            passed += 1
        except Exception as error:
            code = getattr(error,'response',{}).get('Error',{}).get('Code')
            detail = str(error) if isinstance(error,ValueError) else code or type(error).__name__
            print(f'ОШИБКА  {key}  {detail}',flush=True)
    print(f'Проверено успешно: {passed}/{len(expected)}')
    if passed != len(expected):
        raise SystemExit(1)

if __name__ == '__main__':
    load_dotenv(ROOT/'.env')
    bucket = os.getenv('S3_BUCKET_NAME') or os.getenv('S3_BUCKET')
    if not bucket:
        raise SystemExit('Укажите S3_BUCKET_NAME в .env')
    client = boto3.client('s3', endpoint_url=os.getenv('S3_ENDPOINT_URL') or 'https://storage.yandexcloud.net',
                          region_name='ru-central1')
    verify(client,bucket)
