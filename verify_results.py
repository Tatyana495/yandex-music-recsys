import duckdb as d
from pathlib import Path
db=d.connect(config={'threads':4,'memory_limit':'1800MB'})
db.sql('PRAGMA disable_progress_bar')
for name,n in [('personal_als',30),('recommendations',10),('similar',10)]:
    p=f'recsys/recommendations/{name}.parquet'
    src,dst=('track_id','similar_track_id') if name=='similar' else ('user_id','track_id')
    import pyarrow.parquet as pq, numpy as np
    f=pq.ParquetFile(p)
    last=-1
    for b in f.iter_batches(batch_size=n*20000):
        u,t,s,r=[x.to_numpy().reshape(-1,n) for x in b.columns]
        assert np.all(u==u[:,:1]) and (np.diff(u[:,0])>0).all() and last<u[0,0]
        last=u[-1,0]
        assert np.all(r==np.arange(1,n+1)) and np.isfinite(s).all()
        assert np.all(np.diff(s,axis=1)<=1e-5)
        assert (np.diff(np.sort(t,axis=1),axis=1)>0).all()
        if name=='similar': assert (u!=t).all()
    print(name,f.metadata.num_rows,flush=True)
seen = db.sql("""SELECT count(*) AS seen FROM 'recsys/data/events.parquet' e
SEMI JOIN 'recsys/recommendations/recommendations.parquet' r USING(user_id,track_id)
WHERE started_at < DATE '2022-12-16'""").fetchone()[0]
assert seen == 0
print("Совпадений с историей:",seen)
