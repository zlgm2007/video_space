"""Fetch the official source for local MFLUX quantization."""
import concurrent.futures as ft,hashlib,subprocess,os,json,time
from pathlib import Path
os.chdir(Path(__file__).resolve().parents[1])
manifest=json.load(open('bin/manifests/zimage-original.json'))
root=Path('models/zimage-source')
def fetch(name):
    size,sha=manifest[name]
    final=root/name
    final.parent.mkdir(exist_ok=True,parents=True)
    partial=final.with_suffix(final.suffix+'.part')
    url='https://modelscope.cn/models/Tongyi-MAI/Z-Image-Turbo/resolve/master/'+name
    if not final.exists():
        for attempt in range(25):
            if partial.exists() and partial.stat().st_size==size:break
            subprocess.run(['curl','--proxy','','--noproxy','*','-4','-fsSL','--connect-timeout','15','--speed-limit','400000','--speed-time','30','--max-time','1800','-C','-','-o',str(partial),url])
            if partial.exists() and partial.stat().st_size==size:break
            time.sleep(3)
        assert partial.stat().st_size==size
    with (final if final.exists() else partial).open('rb') as f:
        h=hashlib.file_digest(f,'sha256').hexdigest() if len(sha)==64 else hashlib.sha1(f'blob {size}\0'.encode()+f.read()).hexdigest()
        if h!=sha:raise ValueError('Hash mismatch: '+name)
    if not final.exists():partial.rename(final)
    print(time.strftime('%F %T'),'verified',name,flush=True)
with ft.ThreadPoolExecutor(4) as pool:list(pool.map(fetch,sorted(manifest,key=lambda k:manifest[k][0])))
