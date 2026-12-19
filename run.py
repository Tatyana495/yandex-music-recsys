"""Download the public data and execute the notebook in its own directory."""
import argparse
import os
from pathlib import Path
import shutil
from urllib.request import urlopen
import nbformat
from nbclient import NotebookClient
from dotenv import load_dotenv
import pyarrow.parquet as pq

os.chdir(Path(__file__).resolve().parent)
load_dotenv('.env')
parser = argparse.ArgumentParser()
parser.add_argument('--local',action='store_true',help='Use local disk instead of S3')
args = parser.parse_args()
if args.local:
    os.environ['S3_BUCKET_NAME'] = os.environ['S3_BUCKET'] = ''
elif not (os.getenv('S3_BUCKET_NAME') or os.getenv('S3_BUCKET')):
    parser.error('Укажите S3_BUCKET_NAME в .env либо добавьте --local')
for name in ('tracks','catalog_names','interactions'):
    path = Path(name+'.parquet')
    if not path.exists():
        temp = path.with_suffix('.partial')
        with urlopen('https://storage.yandexcloud.net/mle-data/ym/'+path.name,timeout=180) as r, temp.open('wb') as f:
            shutil.copyfileobj(r,f,1024*1024)
        pq.ParquetFile(temp)
        temp.replace(path)
    print(path,pq.ParquetFile(path).metadata.num_rows,flush=True)
path = Path('recommendations.ipynb')
nb = nbformat.read(path,as_version=4)
NotebookClient(nb,timeout=7200,kernel_name='python3').execute()
nbformat.validate(nb)
temp = Path('completed.ipynb')
nbformat.write(nb,temp)
temp.replace(path)
print('Готово:',path)
