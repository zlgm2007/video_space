"""Create MLX weights from verified local ModelScope source files, one component per process."""
import gc,json,os,sys
from pathlib import Path
import mlx.core as mx
os.chdir(Path(__file__).resolve().parents[1])
mx.set_cache_limit(512*1024**2)
source=Path('models/source')
out=Path('models/Wan2.2-TI2V-5B-MLX')
out.mkdir(exist_ok=True,parents=True)

def wan(part):
    from mlx_video.models.wan_2.convert import sanitize_wan_t5_weights, sanitize_wan_transformer_weights, _quantize_predicate
    from mlx_video.models.wan_2.config import WanModelConfig
    from mlx_video.models.wan_2.vae22 import sanitize_wan22_vae_weights
    import torch
    import mlx.nn as nn
    from safetensors.torch import save_file
    from safetensors import safe_open
    torch.set_num_threads(2)
    target=out/(part+'.safetensors')
    temp=out/(part+'.tmp.safetensors')
    if part=='t5_encoder':
        weights=torch.load(source/'models_t5_umt5-xxl-enc-bf16.pth',weights_only=True,map_location='cpu',mmap=True)
        weights=sanitize_wan_t5_weights(weights)
        assert len(weights)==242 and weights['token_embedding.weight'].shape==(256384,4096)
        save_file({k:v.bfloat16().contiguous() for k,v in weights.items()},str(temp))
    elif part=='vae':
        weights=torch.load(source/'Wan2.2_VAE.pth',weights_only=True,map_location='cpu',mmap=True)
        ws={k:mx.array(v.float().numpy()) for k,v in weights.items()}
        del weights
        ws=sanitize_wan22_vae_weights(ws,include_encoder=True)
        assert any(k.startswith('encoder.') for k in ws) and any(k.startswith('decoder.') for k in ws)
        mx.save_safetensors(str(temp),ws)
    elif part=='model':
        shards=sorted(source.glob('diffusion_pytorch_model-*.safetensors'))
        assert len(shards)==3
        result={}
        for path in shards:
            print('Converting',path,flush=True)
            with safe_open(str(path),framework='pt',device='cpu') as f:
                for key in f.keys():
                    raw=mx.array(f.get_tensor(key).float().numpy())
                    for k,v in sanitize_wan_transformer_weights({key:raw}).items():
                        v=v.astype(mx.bfloat16)
                        layer=k.removesuffix('.weight')
                        if k.endswith('.weight') and _quantize_predicate(layer,nn.Linear):
                            q,s,b=mx.quantize(v,group_size=64,bits=4)
                            mx.eval(q,s,b)
                            result[k]=q
                            result[layer+'.scales']=s
                            result[layer+'.biases']=b
                        else:
                            mx.eval(v)
                            result[k]=v
        assert sum(k.endswith('.scales') for k in result)==300
        mx.save_safetensors(str(temp),result)
        config=WanModelConfig.wan22_ti2v_5b().to_dict()
        config['quantization']={'bits':4,'group_size':64}
        (out/'config.json').write_text(json.dumps(config,ensure_ascii=False,indent=2))
    else:raise ValueError(part)
    with safe_open(str(temp),framework='pt',device='cpu') as f:
        print(part,len(f.keys()),temp.stat().st_size)
    temp.replace(target)

def mflux():
    from mflux.models.z_image.variants.z_image import ZImage
    from mlx.utils import tree_flatten
    model=ZImage(model_path=str(Path('models/zimage-source').resolve()),quantize=4)
    # Materialize the quantized tensors in order, bounding the live FP32 inputs.
    for name in ('vae','text_encoder','transformer'):
        print('Evaluating',name,flush=True)
        for k,v in tree_flatten(getattr(model,name).parameters()):
            mx.eval(v)
        gc.collect()
        mx.clear_cache()
    dest=Path('models/z-image-turbo-mflux-q4')
    model.save_model(str(dest.resolve()))
    for part in ('transformer','text_encoder','vae'):
        idx=json.loads((dest/part/'model.safetensors.index.json').read_text())
        assert idx['metadata']['quantization_level']=='4'
        assert all((dest/part/k).stat().st_size for k in set(idx['weight_map'].values()))

if __name__=='__main__':
    if sys.argv[1]=='mflux':mflux()
    else:wan(sys.argv[1])
    print('MLX peak GB',round(mx.get_peak_memory()/1e9,2))
