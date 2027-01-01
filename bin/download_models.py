"""Resumable, hash-verified Hugging Face downloads for the local workstation."""
import concurrent.futures as futures
import fcntl, hashlib, json, os, shutil, subprocess, sys, threading, time
from pathlib import Path
from huggingface_hub.constants import HF_HUB_CACHE

ROOT = Path(__file__).resolve().parents[1]
os.chdir(ROOT)
work = ROOT/'.runtime/downloads'
work.mkdir(parents=True,exist_ok=True)
lock = (work/'lock').open('a')
try:
    fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
except BlockingIOError:
    sys.exit('已有下载任务运行中')
(work/'pid').write_text(str(os.getpid()))
block = 8*1024**2
tasks = []
records = {}
start = time.monotonic()

def digest(file, expected):
    h = hashlib.sha256() if len(expected)==64 else hashlib.sha1()
    if len(expected)==40:
        h.update(f'blob {file.stat().st_size}\0'.encode())
    with file.open('rb') as stream:
        for chunk in iter(lambda:stream.read(4*1024**2),b''):
            h.update(chunk)
    return h.hexdigest()==expected

def size(file):
    try:return file.stat().st_size
    except FileNotFoundError:return 0

class Item:
    def __init__(self,group,meta,key,length,sha):
        self.group,self.key,self.length,self.sha=group,key,length,sha
        self.url=f"https://huggingface.co/{meta['repo']}/resolve/{meta['rev']}/{key}"
        self.dir=work/sha
        self.dir.mkdir(exist_ok=True)
        self.done=False
        self.link=None
        if group=='wan':
            self.path=ROOT/'models/Wan2.2-TI2V-5B-MLX'/Path(key).name
        else:
            self.cache=Path(HF_HUB_CACHE)/('models--'+meta['repo'].replace('/','--'))
            self.path=self.cache/'blobs'/sha
            self.revision=meta['rev']
            self.link=self.cache/'snapshots'/self.revision/key
        self.path.parent.mkdir(exist_ok=True,parents=True)
        self.parts=[self.dir/str(n) for n in range((length+block-1)//block)]
        for i,p in enumerate(self.parts):
            incoming=p.with_suffix('.incoming')
            if incoming.exists() and size(p)+size(incoming)<=min(block,length-i*block):
                with p.open('ab') as out,incoming.open('rb') as src:shutil.copyfileobj(src,out)
                incoming.unlink()
        self.remaining=len(self.parts)
        self.failures=0
        self.guard=threading.Lock()
        if self.path.exists():
            if size(self.path)!=length or not digest(self.path,sha):
                raise ValueError('已存在文件校验失败 '+str(self.path))
            self.publish()
        else:
            # Reuse partial files left by the Hugging Face downloader.
            if self.link and not any(p.exists() for p in self.parts):
                partial=max(self.path.parent.glob(sha+'*.incomplete'),key=size,default=None)
                if partial and size(partial)<=length:
                    with partial.open('rb') as stream:
                        for p in self.parts:
                            data=stream.read(block)
                            if not data:break
                            p.write_bytes(data)
    def publish(self):
        if self.link:
            self.link.parent.mkdir(parents=True,exist_ok=True)
            if not self.link.exists():
                self.link.symlink_to(os.path.relpath(self.path,self.link.parent))
            ref=self.cache/'refs/main'
            ref.parent.mkdir(parents=True,exist_ok=True)
            if not ref.exists():ref.write_text(self.revision)
        self.done=True
        print(time.strftime('%F %T'),'verified',self.group,self.key,flush=True)
    def finish(self):
        tmp=self.path.with_name(self.path.name+'.assembling')
        with tmp.open('wb') as out:
            for p in self.parts:
                with p.open('rb') as src:shutil.copyfileobj(src,out,1024**2)
        if not digest(tmp,self.sha):
            self.failures+=1
            if self.failures>2:raise ValueError('校验失败 '+self.key)
            print('校验失败，重新下载', self.key, flush=True)
            tmp.unlink()
            for p in self.parts:p.unlink(missing_ok=True)
            self.remaining=len(self.parts)
            with futures.ThreadPoolExecutor(4) as retry:
                list(retry.map(self.fetch,range(len(self.parts))))
            return
        tmp.replace(self.path)
        self.publish()
        for p in self.parts:p.unlink(missing_ok=True)
    def downloaded(self):
        return self.length if self.done else min(self.length,sum(size(p) for p in self.parts))
    def fetch(self,i):
        p=self.parts[i]
        limit=min(block,self.length-i*block)
        attempt=0
        while size(p)!=limit:
            before=size(p)
            if before>limit:
                p.unlink();continue
            temp=p.with_suffix('.incoming')
            mirror=attempt%3!=2
            proxy='' if mirror else 'http://127.0.0.1:1087'
            url=self.url.replace('huggingface.co','hf-mirror.com') if mirror else self.url
            temp.unlink(missing_ok=True)
            args=['curl','--proxy',proxy,'--noproxy','*' if mirror else '','-fsSL','--connect-timeout','25',
                  '--speed-limit','48000','--speed-time','30','--max-time','420','-o',str(temp),'-w','%{http_code}']
            if self.length>block or before:
                args+=['--range',f'{i*block+before}-{i*block+limit-1}']
            result=subprocess.run(args+[url],capture_output=True,text=True)
            n=size(temp)
            if (result.stdout=='206' or (result.stdout=='200' and before==0 and limit==self.length)) and 0<n<=limit-before:
                with p.open('ab') as out,temp.open('rb') as src:shutil.copyfileobj(src,out)
            temp.unlink(missing_ok=True)
            attempt=attempt+1 if size(p)==before else 0
            if size(p)==before:
                if attempt%5==0:print('retry',self.group,self.key,i,result.stdout,result.returncode)
                time.sleep(min(120,attempt*4))
        with self.guard:
            self.remaining-=1
            last=self.remaining==0
        if last:self.finish()

for group in ['token','wan','mflux']:
    meta=json.loads((ROOT/f'bin/manifests/{group}-files.json').read_text())
    for key,(length,sha) in meta['files'].items():
        if group=='token' and key not in ('config.json','tokenizer_config.json','special_tokens_map.json','spiece.model','tokenizer.json'):continue
        item=Item(group,meta,key,length,sha)
        tasks.append(item)
        records.setdefault(group,[]).append(item)

def report():
    state={}
    for group,items in records.items():
        received=sum(t.downloaded() for t in items)
        incoming=sum(size(p) for t in items for p in t.dir.glob('*.incoming'))
        total=sum(t.length for t in items)
        state[group]=dict(bytes=min(total,received+incoming),total=total,verified=all(t.done for t in items))
    state['time']=int(time.time())
    tmp=work/'progress.tmp'
    tmp.write_text(json.dumps(state));tmp.replace(work/'progress.json')

def download(items,threads):
    with futures.ThreadPoolExecutor(threads) as pool:
        todo=[pool.submit(t.fetch,i) for t in sorted(items,key=lambda t:t.length) if not t.done for i in range(len(t.parts))]
        for future in futures.as_completed(todo):future.result()

with futures.ThreadPoolExecutor(2) as pool:
    pending=[pool.submit(download,records['token']+records['wan'],14),pool.submit(download,records['mflux'],10)]
    while pending:
        report()
        done,pending=futures.wait(pending,timeout=5)
        for f in done:f.result()
    report()
print('全部权重已通过校验')
