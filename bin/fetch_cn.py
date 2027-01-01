"""Download the two official ModelScope checkpoints, validating against upstream manifests."""
import concurrent.futures as ft
import fcntl, hashlib, json, os, subprocess, threading, time
from pathlib import Path

os.chdir(Path(__file__).resolve().parents[1])
work=Path('.runtime/downloads')
work.mkdir(parents=True,exist_ok=True)
lock=(work/'lock').open('a')
fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
(work/'pid').write_text(str(os.getpid()))
groups={
 'wan':('Wan-AI/Wan2.2-TI2V-5B','models/source','wan-original'),
 'mflux':('Tongyi-MAI/Z-Image-Turbo','models/zimage-source','zimage-original')}
block=96*1024**2
def size(p):
    try:return p.stat().st_size
    except FileNotFoundError:return 0

class Source:
    def __init__(self,group,repo,root,name,spec):
        self.group,self.name=group,name
        self.url=f'https://modelscope.cn/models/{repo}/resolve/master/{name}'
        self.length,self.sha=spec
        self.path=Path(root)/name
        self.path.parent.mkdir(parents=True,exist_ok=True)
        self.partial=Path(str(self.path)+'.part')
        self.guard=threading.Lock()
        self.log=work/(self.sha+'.ranges')
        self.done=False
        if self.path.exists():
            self.ranges={-1:self.length}
        else:
            if self.log.exists():
                self.ranges={int(k):v for k,v in json.loads(self.log.read_text()).items()}
            else:
                self.ranges={-1:size(self.partial)}
                self.save()
            self.partial.touch()
        self.start=self.ranges[-1]
        self.offsets=list(range(self.start,self.length,block))
    def save(self):
        temp=self.log.with_suffix('.tmp')
        temp.write_text(json.dumps(self.ranges))
        temp.replace(self.log)
    def get(self,offset):
        end=min(offset+block,self.length)
        start=offset+self.ranges.get(offset,0)
        if start>=end:return
        chunk=work/f'{self.sha}-{offset}.piece'
        for attempt in range(20):
            chunk.unlink(missing_ok=True)
            args=['curl','-4','--proxy','','--noproxy','*','-fsSL','--connect-timeout','10','--max-time','120',
                  '--speed-limit','2000000','--speed-time','15','-r',f'{start}-{end-1}','-o',str(chunk),'-w','%{http_code}',self.url]
            res=subprocess.run(args,capture_output=True,text=True)
            n=size(chunk)
            if 0<n<=end-start and (res.stdout=='206' or (res.stdout=='200' and start==0 and end==self.length)):
                with chunk.open('rb') as src,self.partial.open('r+b') as dst:
                    dst.seek(start)
                    while buf:=src.read(1024*1024):dst.write(buf)
                with self.guard:
                    self.ranges[offset]=self.ranges.get(offset,0)+n
                    self.save()
                start+=n
                chunk.unlink()
                if start==end:return
            else:
                if attempt%4==0:print('retry',self.name,start,res.stdout,res.returncode,flush=True)
                time.sleep(min(12,attempt+1))
        raise RuntimeError((self.name,start))
    def verify(self):
        src=self.path if self.path.exists() else self.partial
        with src.open('rb') as f:
            h=hashlib.file_digest(f,'sha256').hexdigest() if len(self.sha)==64 else hashlib.sha1(f'blob {self.length}\0'.encode()+f.read()).hexdigest()
        if h!=self.sha:raise ValueError('Hash mismatch: '+self.name)
        if src!=self.path:src.replace(self.path)
        self.done=True
        print(time.strftime('%F %T'),'verified',self.group,self.name,flush=True)
    def received(self):
        with self.guard:
            return min(self.length,sum(self.ranges.values())+sum(size(p) for p in work.glob(self.sha+'-*.piece')))

items=[]
for group,(repo,root,manifest) in groups.items():
    for name,spec in json.loads(Path('bin/manifests/'+manifest+'.json').read_text()).items():
        items.append(Source(group,repo,root,name,spec))
def report():
    info=dict(time=int(time.time()),source='ModelScope')
    for g in groups:
        subset=[x for x in items if x.group==g]
        info[g]=dict(bytes=sum(x.received() for x in subset),total=sum(x.length for x in subset),
                     fetched=all(x.done for x in subset),verified=(work/(g+'.ready')).exists())
    info['token']=dict(bytes=21415589,total=21415589,verified=True)
    tmp=work/'progress.tmp'
    tmp.write_text(json.dumps(info))
    tmp.replace(work/'progress.json')
def run(source):
    with ft.ThreadPoolExecutor(2) as pool:
        list(pool.map(source.get,source.offsets))
    source.verify()
report()
with ft.ThreadPoolExecutor(7) as pool:
    pending={pool.submit(run,x) for x in sorted(items,key=lambda x:x.length)}
    while pending:
        done,pending=ft.wait(pending,timeout=3)
        report()
        for f in done:f.result()
report()
print('All official source files verified.')
