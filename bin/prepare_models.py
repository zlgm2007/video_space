"""Convert verified checkpoints in separate processes, serially, to fit 24 GB."""
import os,fcntl,subprocess,json,sys,time
from pathlib import Path
os.chdir(Path(__file__).resolve().parents[1])
work=Path('.runtime/downloads')
work.mkdir(exist_ok=True,parents=True)
lock=(work/'convert.lock').open('a')
fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
runs=[
 ('vae',['models/source/Wan2.2_VAE.pth'],'models/Wan2.2-TI2V-5B-MLX/vae.safetensors'),
 ('t5_encoder',['models/source/models_t5_umt5-xxl-enc-bf16.pth'],'models/Wan2.2-TI2V-5B-MLX/t5_encoder.safetensors'),
 ('model',[f'models/source/diffusion_pytorch_model-{i:05d}-of-00003.safetensors' for i in range(1,4)],'models/Wan2.2-TI2V-5B-MLX/model.safetensors'),
 ('mflux',['models/zimage-source/'+n for n in json.loads(Path('bin/manifests/zimage-original.json').read_text())],'models/z-image-turbo-mflux-q4/tokenizer/tokenizer.json')]
def complete(part,dest):
    if part=='mflux':return (work/'mflux.ready').exists() and Path(dest).exists()
    return Path(dest).exists() and Path(dest).stat().st_size>1_000_000_000
while True:
    pending=False
    for part,inputs,dest in runs:
        if complete(part,dest):continue
        if not all(Path(p).is_file() for p in inputs):
            pending=True
            continue
        python='.venv/bin/python' if part=='mflux' else '.wan/bin/python'
        print(time.strftime('%F %T'),part,flush=True)
        with open('.runtime/convert-'+part+'.log','w') as log:
            subprocess.run(['/usr/bin/time','-l',python,'-u','bin/convert_local.py',part],
                           stdout=log,stderr=subprocess.STDOUT,check=True,
                           env={**os.environ,'HF_HUB_OFFLINE':'1'})
        if not Path(dest).exists():raise FileNotFoundError(dest)
        if part=='mflux':(work/'mflux.ready').touch()
    if all(complete(p,d) for p,_,d in runs[:3]):(work/'wan.ready').touch()
    if not pending:break
    if '--watch' not in sys.argv:sys.exit('请先完成模型下载')
    time.sleep(10)
print('全部模型已转换',flush=True)
