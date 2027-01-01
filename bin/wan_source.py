import concurrent.futures as ft,hashlib,subprocess,os,json,time,sys
from pathlib import Path
os.chdir(Path(__file__).resolve().parents[1])
manifest=json.load(open('bin/manifests/wan-original.json'))
root=Path('models/source')
root.mkdir(exist_ok=True,parents=True)
def fetch(name):
    size,sha=manifest[name]
    final=root/name
    partial=root/(name+'.part')
    url='https://modelscope.cn/models/Wan-AI/Wan2.2-TI2V-5B/resolve/master/'+name
    if not final.exists():
        for attempt in range(30):
            if partial.exists() and partial.stat().st_size==size:break
            subprocess.run(['curl','--proxy','','--noproxy','*','-4','-fsSL','--connect-timeout','15','--speed-limit','100000','--speed-time','45','--max-time','2400','-C','-','-o',str(partial),url])
            if partial.exists() and partial.stat().st_size==size:break
            time.sleep(3)
        assert partial.stat().st_size==size
    with (final if final.exists() else partial).open('rb') as f:
        if hashlib.file_digest(f,'sha256').hexdigest()!=sha:raise ValueError('Hash mismatch: '+name)
    if not final.exists():partial.rename(final)
    print(time.strftime('%F %T'),'verified',name,flush=True)
names=[k for k in manifest if '--dit' not in sys.argv or k.endswith('.safetensors')]
with ft.ThreadPoolExecutor(3) as pool:list(pool.map(fetch,names))
