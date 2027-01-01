import http from 'node:http'
import fs from 'node:fs'
import {homedir} from 'node:os'
import {spawn} from 'node:child_process'
import {setTimeout as sleep} from 'node:timers/promises'
import {randomUUID} from 'node:crypto'
process.chdir(import.meta.dirname)
const base=process.env.COMFY_DIR||homedir()+'/Documents/ComfyUI', api=process.env.COMFY_URL||'http://127.0.0.1:8000'
const cli='.venv/bin/mflux-generate-z-image-turbo', port=Number(process.env.PORT||9077)
function hasMflux(){
 try{fs.accessSync(cli,fs.constants.X_OK);return true}catch{return false}
}
const wanDir=process.env.WAN_DIR||'models/Wan2.2-TI2V-5B-MLX'
const localImage='models/z-image-turbo-mflux-q4'
const transferSamples=[]
function downloads(){
 let info
 try{info=JSON.parse(fs.readFileSync('.runtime/downloads/progress.json','utf8'))}catch{return null}
 if(info.source==='ModelScope'){
   info.wan.verified=fs.existsSync('.runtime/downloads/wan.ready')&&wanState().weights
   info.mflux.verified=fs.existsSync('.runtime/downloads/mflux.ready')&&fs.existsSync(localImage+'/transformer/model.safetensors.index.json')
 }
 const bytes=info.wan.bytes+info.mflux.bytes+info.token.bytes
 const previous=transferSamples.at(-1)
 if(!previous||info.time>previous.time)transferSamples.push({time:info.time,bytes})
 while(transferSamples.length>1&&transferSamples[0].time<info.time-60)transferSamples.shift()
 const first=transferSamples[0]
 info.stale=Date.now()/1000-info.time>45
 info.rate=info.stale||info.time===first.time?0:Math.max(0,(bytes-first.bytes)/(info.time-first.time))
 return info
}
function wanState(){
 const module=['models.wan_2','wan_2','wan2'].find(m=>fs.existsSync('.wan/lib/python3.12/site-packages/mlx_video/'+m.replace('.','/')+'/generate.py'))
 let weights=false
 try{const config=JSON.parse(fs.readFileSync(wanDir+'/config.json'))
 weights=config.in_dim===48&&config.quantization?.bits===4&&['model','vae','t5_encoder'].every(f=>fs.statSync(wanDir+'/'+f+'.safetensors').size>1e6)}catch{}
 return {module,weights}
}
const files=['diffusion_models/ltxv-2b-0.9.8-distilled-q8_0.gguf','text_encoders/t5xxl_fp8_e4m3fn.safetensors','vae/LTXV-13B-0.9.8-distilled-VAE.safetensors']
fs.mkdirSync('data',{recursive:true})
const jobs=fs.existsSync('data/jobs.json')?JSON.parse(fs.readFileSync('data/jobs.json')):[]
const STAGE_PLANS={
 mflux:['排队','准备权重','绘制首帧','保存首帧','完成'],
 wan:['排队','准备模型','生成中','写入视频','完成'],
 zimage:['排队','等待执行','绘制首帧','保存首帧','完成'],
 ltx:['排队','等待执行','生成中','编码 MP4','完成'],
}
const ENGINE_LABEL={mflux:'MFLUX · Z-Image',wan:'Wan 2.2 · MLX',zimage:'Z-Image · ComfyUI',ltx:'LTX-Video · ComfyUI'}
const planOf=j=>STAGE_PLANS[j.engine]||STAGE_PLANS.ltx
let saveTimer=null
function save(){clearTimeout(saveTimer);saveTimer=null;fs.writeFileSync('data/jobs.tmp',JSON.stringify(jobs));fs.renameSync('data/jobs.tmp','data/jobs.json')}
function scheduleSave(){if(!saveTimer)saveTimer=setTimeout(()=>{try{save()}catch{}},400)}
function log(j,level,msg){
 if(!Array.isArray(j.logs))j.logs=[]
 const text=String(msg??'').slice(0,500),t=Date.now(),tailEntry=j.logs.at(-1)
 if(tailEntry&&tailEntry.msg===text&&t-tailEntry.t<1200)return
 j.logs.push({t,level,msg:text})
 if(j.logs.length>400)j.logs.splice(0,j.logs.length-400)
 scheduleSave()
}
function setStage(j,stageIndex,stage,base,max,rate=0,status){
 j.stageIndex=stageIndex;j.stage=stage;j.progressBase=base;j.progressMax=max;j.progressAt=Date.now();j.progressRate=rate;j.progress=base
 if(status)j.status=status
 scheduleSave()
}
function update(j,status,level='step'){
 if(j.status!==status){j.status=status;log(j,level,status)}
 scheduleSave()
}
function fileTime(p){try{return Math.round(fs.statSync(p).mtimeMs)}catch{return null}}
function inferTimes(j){
 if(j.startedAt==null&&j.done){
  const candidates=[fileTime('data/'+j.id+'.json'),j.frame?fileTime('data/'+j.frame):null].filter(Boolean)
  if(candidates.length){j.startedAt=Math.min(...candidates);j.timeInferred=true}
 }
 if(j.finishedAt==null&&j.done){
  const t=j.result?fileTime('data/'+j.result):null
  if(t){j.finishedAt=t;j.timeInferred=true}
 }
 if(j.startedAt===undefined)j.startedAt=null
 if(j.finishedAt===undefined)j.finishedAt=null
 if(typeof j.createdAt!=='number')j.createdAt=j.startedAt??j.finishedAt??null
}
function seedLegacyLog(j){
 if(j.logs?.length)return
 j.logs=[]
 const ok=j.done&&j.status==='已完成'
 const start=j.startedAt??j.createdAt??null,end=j.finishedAt??null
 if(start!=null)j.logs.push({t:start,level:'step',msg:'开始执行 · '+(ENGINE_LABEL[j.engine]||j.engine)+' · '+j.w+'×'+j.h})
 j.logs.push({t:end??start,level:ok?'success':j.done?'warn':'info',msg:(ok?'任务完成':j.done?('任务状态：'+j.status):'任务记录')+(j.result?' · 产物 data/'+j.result:'')})
 j.logs.push({t:end??start,level:'info',msg:'历史任务：以上日志由现有记录与文件时间补全'})
}
for(const j of jobs){
 if(!Array.isArray(j.logs))j.logs=[]
 if(!j.done){
  j.done=true;j.finishedAt=Date.now();j.stageIndex=4;j.stage='已中断';j.progress=j.progressBase=100;j.progressMax=100;j.progressAt=j.finishedAt;j.progressRate=0
  update(j,'服务重启，请核对 ComfyUI 历史','warn')
 }
 inferTimes(j)
 if(!j.logs.length)seedLegacyLog(j)
 if(typeof j.progress!=='number')j.progress=j.done?100:0
 if(typeof j.stageIndex!=='number')j.stageIndex=j.done?planOf(j).length-1:0
 if(typeof j.stage!=='string')j.stage=j.done?(j.status==='已完成'?'已完成':'已结束'):planOf(j)[0]
}
if(jobs.length)save()
function pub(j,queuePos,now=Date.now()){
 const p=planOf(j),doneOk=j.done&&j.status==='已完成'
 let pct=typeof j.progress==='number'?j.progress:0
 if(!j.done&&j.startedAt&&j.progressRate>0){
  const elapsed=Math.max(0,(now-(j.progressAt||now))/1000)
  pct=Math.min(j.progressMax??100,(j.progressBase??pct)+j.progressRate*elapsed)
 }
 pct=Math.max(0,Math.min(100,Math.round(pct*10)/10))
 const state=j.done?(doneOk?'done':'failed'):(j.startedAt?'running':'queued')
 const end=j.finishedAt??(j.done?null:null)
 return {...j,
  stages:p,
  stage:j.done?(doneOk?'已完成':'失败'):(j.stage||p[0]),
  stageIndex:typeof j.stageIndex==='number'?j.stageIndex:(j.done?p.length-1:0),
  progress:pct,
  state,
  queuePosition:queuePos??null,
  elapsedMs:j.startedAt?((j.done&&end?end:now)-j.startedAt):null,
  durationMs:j.startedAt&&end?end-j.startedAt:null,
  logs:(Array.isArray(j.logs)?j.logs:[]).map(x=>({t:x.t??null,level:x.level||'info',msg:String(x.msg??'')})),
 }
}
async function comfy(path,body){
 const r=await fetch(api+path,{signal:AbortSignal.timeout(15000),...(body?{method:'POST',body:body instanceof FormData?body:JSON.stringify(body),headers:body instanceof FormData?{}:{'Content-Type':'application/json'}}:{})})
 if(!r.ok)throw Error((await r.text()).slice(0,500))
 return r.json()
}
function graph(j){
 const g={},n=(id,class_type,inputs)=>{g[id]={class_type,inputs};return [String(id),0]}
 if(j.engine==='zimage'){
  const model=n(1,'UNETLoader',{unet_name:'z-image-turbo-fp8-e4m3fn.safetensors',weight_dtype:'default'})
  const clip=n(2,'CLIPLoader',{clip_name:'qwen_3_4b.safetensors',type:'lumina2',device:'default'})
  const vae=n(3,'VAELoader',{vae_name:'ae.safetensors'})
  const positive=n(4,'CLIPTextEncode',{clip,text:j.prompt})
  const negative=n(5,'CLIPTextEncode',{clip,text:''})
  const latent_image=n(6,'EmptySD3LatentImage',{width:j.w,height:j.h,batch_size:1})
  const shifted=n(7,'ModelSamplingAuraFlow',{model,shift:3})
  const samples=n(8,'KSampler',{model:shifted,positive,negative,latent_image,seed:j.seed,steps:8,cfg:1,sampler_name:'res_multistep',scheduler:'simple',denoise:1})
  n(10,'SaveImage',{images:n(9,'VAEDecode',{samples,vae}),filename_prefix:'frames/space_'+j.id})
  return g
 }
 const model=n(2,'UnetLoaderGGUF',{unet_name:files[0].split('/')[1]})
 const clip=n(3,'CLIPLoader',{clip_name:files[1].split('/')[1],type:'ltxv',device:'default'})
 const vae=n(4,'VAELoader',{vae_name:files[2].split('/')[1]})
 const cond=n(7,'LTXVConditioning',{positive:n(5,'CLIPTextEncode',{clip,text:j.prompt}),negative:n(6,'CLIPTextEncode',{clip,text:''}),frame_rate:24})
 const size={width:j.w,height:j.h,length:j.frames,batch_size:1}
 const latent=j.frame?(n(8,'LTXVImgToVideo',{...size,positive:cond,negative:['7',1],vae,image:n(1,'LoadImage',{image:j.input}),strength:1}),['8',2]):n(8,'EmptyLTXVLatentVideo',size)
 const shifted=n(9,'ModelSamplingLTXV',{model,latent,max_shift:2.05,base_shift:.95})
 const samples=n(10,'KSampler',{model:shifted,positive:j.frame?['8',0]:cond,negative:[j.frame?'8':'7',1],latent_image:latent,seed:j.seed,steps:8,cfg:1,sampler_name:'euler',scheduler:'normal',denoise:1})
 n(12,'SaveWEBM',{images:n(11,'VAEDecode',{samples,vae}),filename_prefix:'video/space_'+j.id,codec:'vp9',fps:24,crf:22})
 return g
}
function run(cmd,args,onLine){
 return new Promise((resolve,reject)=>{
 const offline=(cmd===cli&&args.includes('--model'))||cmd==='.wan/bin/python'&&fs.existsSync('.runtime/downloads/wan.ready')
 const p=spawn(cmd,args,{env:offline?{...process.env,HF_HUB_OFFLINE:'1'}:process.env,stdio:['ignore','ignore','pipe']});let err='',buf=''
 p.stderr.on('data',b=>{
  const s=b.toString();err=(err+s).slice(-600)
  if(!onLine)return
  buf+=s
  let i
  while((i=buf.search(/[\r\n]/))>=0){
   const line=buf.slice(0,i).replace(/\x1b\[[0-9;]*[A-Za-z]/g,'').trim()
   buf=buf.slice(i+1)
   if(line)try{onLine(line)}catch{}
  }
  if(buf.length>2000)buf=buf.slice(-1000)
 })
 p.on('error',reject);p.on('close',code=>{
  if(buf&&onLine){const line=buf.replace(/\x1b\[[0-9;]*[A-Za-z]/g,'').trim();if(line)try{onLine(line)}catch{}}
  code?reject(Error(err.replace(/\x1b\[[0-9;]*[A-Za-z]/g,'').replace(/\s+/g,' ').trim()||'进程退出 '+code)):resolve()
 })
 })
}
function pipeLogger(j,prefix=''){
 let lastLine='',lastAt=0
 return line=>{
  const now=Date.now()
  if(line===lastLine||now-lastAt<900)return
  lastLine=line;lastAt=now
  log(j,'output',prefix+line)
 }
}
async function render(j){
 if(['wan','mflux'].includes(j.engine)&&base.endsWith('/.runtime')){
  await fetch(api+'/free',{method:'POST',body:JSON.stringify({unload_models:true,free_memory:true}),headers:{'Content-Type':'application/json'},signal:AbortSignal.timeout(3000)}).catch(()=>{})
  log(j,'info','已请求 ComfyUI 释放显存，为本地模型让路')
  await sleep(1200)
 }
 const out='data/'+j.id
 if(j.engine==='mflux'){
  setStage(j,1,'准备权重',6,10,0,'MFLUX · 准备权重与绘制首帧')
  log(j,'step','加载 MFLUX · Z-Image Turbo 权重')
  const hasLocal=fs.existsSync(localImage+'/transformer/model.safetensors.index.json')
  setStage(j,2,'绘制首帧',12,85,70/45,'MFLUX · 绘制首帧中')
  log(j,'step','开始绘制首帧 · 9 步 · '+j.w+'×'+j.h+' · seed '+j.seed)
  await run(cli,[...(hasLocal?['--model',localImage,'--base-model','z-image-turbo']:[]),'--prompt',j.prompt,'--width',String(j.w),'--height',String(j.h),'--steps','9','-q','4','--seed',String(j.seed),'--output',out+'.png'],pipeLogger(j,'[mflux] '))
  fs.accessSync(out+'.png');j.result=j.id+'.png'
  setStage(j,3,'保存首帧',92,98,0,'保存首帧')
  log(j,'info','首帧已写入 data/'+j.result)
  return
 }
 if(j.engine==='wan'){
  setStage(j,1,'准备模型',6,10,0,'MLX · 加载 Wan 模型')
  log(j,'step','加载 Wan 2.2 TI2V-5B 4 bit 权重')
  setStage(j,2,'生成中',12,85,70/120,'MLX · Wan 生成中')
  log(j,'step','开始生成视频 · 24 步 · '+j.frames+' 帧 · '+j.w+'×'+j.h+' · seed '+j.seed)
  await run('.wan/bin/python',[...(wanState().module==='models.wan_2'?['bin/wan_generate.py']:['-m','mlx_video.'+wanState().module+'.generate']),'--model-dir',wanDir,'--prompt',j.prompt,'--width',String(j.w),'--height',String(j.h),'--steps','24','--num-frames',String(j.frames),'--seed',String(j.seed),'--output-path',out+'.mp4',...(j.frame?['--image','data/'+j.frame]:[])],pipeLogger(j,'[mlx] '))
  fs.accessSync(out+'.mp4');j.result=j.id+'.mp4'
  setStage(j,3,'写入视频',92,98,0,'写入视频文件')
  log(j,'info','视频已写入 data/'+j.result)
  return
 }
 if(j.frame){
  const form=new FormData()
  form.set('image',new Blob([fs.readFileSync('data/'+j.frame)],{type:'image/png'}),j.id+'.png')
  j.input=(await comfy('/upload/image',form)).name
  log(j,'info','首帧已上传 ComfyUI · '+j.input)
 }
 const prompt=graph(j)
 fs.writeFileSync(out+'.json',JSON.stringify(prompt,null,2))
 j.pid=(await comfy('/prompt',{prompt})).prompt_id
 log(j,'info','已提交 ComfyUI · prompt_id '+j.pid)
 setStage(j,1,'等待执行',4,10,0,'ComfyUI · 等待执行')
 const isImg=j.engine==='zimage',est=isImg?18:50
 let misses=0,running=false,lastTick=0,pendingLogged=false
 for(;;){
  await sleep(2500)
  const h=(await comfy('/history/'+j.pid))[j.pid]
  if(h){
   if(!h.status.completed)throw Error(h.status.messages.find(x=>x[0]==='execution_error')?.[1]?.exception_message||'生成已中断')
   break
  }
  const q=await comfy('/queue')
  if(q.queue_running.some(x=>x[1]===j.pid)){
   if(!running){
    running=true;lastTick=Date.now()
    setStage(j,2,isImg?'绘制首帧':'生成中',12,85,70/est,isImg?'Z-Image · 绘制首帧':'LTXV · 生成中')
    log(j,'step','ComfyUI 开始执行 · 8 步采样'+(isImg?'':' · '+j.frames+' 帧'))
   }else if(Date.now()-lastTick>15000){
    lastTick=Date.now()
    log(j,'info','生成中 · 已运行 '+Math.round((Date.now()-j.startedAt)/1000)+' 秒')
   }
  }else if(!q.queue_pending.some(x=>x[1]===j.pid)){
   if(++misses>3)throw Error('任务已移出 ComfyUI 队列')
  }else if(!pendingLogged){
   pendingLogged=true
   log(j,'info','ComfyUI 队列等待中 · 前方 '+q.queue_running.length+' 个任务')
  }
 }
 log(j,'success','ComfyUI 执行完成')
 if(isImg){
  setStage(j,3,'保存首帧',92,98,0,'保存首帧')
  const dir=base+'/output/frames/'
  const file=fs.readdirSync(dir).find(x=>x.startsWith('space_'+j.id)&&x.endsWith('.png'))
  if(!file)throw Error('未找到生成的 PNG，请检查 '+dir)
  fs.copyFileSync(dir+file,out+'.png')
  j.result=j.id+'.png';log(j,'info','首帧已保存 data/'+j.result);return
 }
 setStage(j,3,'编码 MP4',88,97,0,'编码 MP4')
 const dir=base+'/output/video/',src=fs.readdirSync(dir).find(x=>x.startsWith('space_'+j.id)&&x.endsWith('.webm'))
 if(!src)throw Error('请检查 ComfyUI 输出目录 '+dir)
 log(j,'step','ffmpeg 转码 WebM → MP4 · H.264 CRF 18')
 await run('ffmpeg',['-v','error','-i',dir+src,'-map_metadata','-1','-c:v','libx264','-pix_fmt','yuv420p','-crf','18','-movflags','+faststart',out+'.mp4'],pipeLogger(j,'[ffmpeg] '))
 j.result=j.id+'.mp4'
 log(j,'info','视频已保存 data/'+j.result)
}
let tail=Promise.resolve()
async function submit(d){
 const {kind,prompt,w,h,frames,seed}=d
 if(!['image','video'].includes(kind)||typeof prompt!=='string'||!prompt.trim()||prompt.length>4000||!['640x384','384x640','512x288','288x512','512x512','768x512','512x768'].includes(w+'x'+h)||![25,49,97].includes(frames)||!Number.isSafeInteger(seed)||seed<0)throw Error('请检查描述、尺寸与种子')
 const j={id:randomUUID(),engine:kind==='image'?(d.engine==='zimage'?'zimage':'mflux'):d.engine==='wan'?'wan':'ltx',kind,prompt,w,h,frames,seed,createdAt:Date.now(),startedAt:null,finishedAt:null,progress:0,progressBase:0,progressMax:4,progressAt:Date.now(),progressRate:0,stageIndex:0,stage:'排队',logs:[]}
 const dl=downloads()
 if(dl&&['mflux','wan'].includes(j.engine)&&!dl[j.engine].verified)throw Error(dl.stale?'下载已暂停，请运行 bin/download-models.sh 续传':'模型下载和校验完成后即可生成')
 if(j.engine==='mflux'&&!hasMflux())throw Error('MFLUX 命令不可用，请运行 bin/install-mflux.sh 或选择 ComfyUI 本地首帧。')
 if(j.engine!=='mflux'){
 if(j.engine==='wan'&&(!wanState().module||!wanState().weights))throw Error('请先运行 准备Wan.command')
 const info=j.engine==='wan'?null:await comfy('/object_info').catch(()=>{throw Error('ComfyUI 尚未就绪，请稍后重试或检查 comfy.log')})
 if(kind==='video'&&d.frame){
 if(!/^data:image\/png;base64,/.test(d.frame))throw Error('图片格式错误')
 j.frame=j.id+'-input.png'
 }
 if(info)for(const {class_type} of Object.values(graph(j)))if(!info[class_type])throw Error('缺失节点 '+class_type)
 if(j.frame)fs.writeFileSync('data/'+j.frame,Buffer.from(d.frame.split(',')[1],'base64'))
 }
 log(j,'info','已提交任务 · '+(ENGINE_LABEL[j.engine]||j.engine)+' · '+j.w+'×'+j.h+(kind==='video'?' · '+j.frames+' 帧':'')+' · seed '+j.seed)
 log(j,'step','加入串行队列，等待执行')
 jobs.unshift(j);j.status='排队中';save()
 tail=tail.then(async()=>{
  j.startedAt=Date.now();j.finishedAt=null;j.progressAt=j.startedAt
  log(j,'step','开始执行 · '+(ENGINE_LABEL[j.engine]||j.engine))
  try{
   await render(j)
   setStage(j,planOf(j).length-1,'已完成',100,100,0,'已完成')
   j.finishedAt=Date.now()
   log(j,'success','任务完成 · 耗时 '+Math.max(0,Math.round((j.finishedAt-j.startedAt)/1000))+' 秒')
  }catch(e){
   j.error=e.message;j.status='失败 · '+e.message;j.stage='失败';j.stageIndex=Math.max(1,j.stageIndex||0)
   j.progress=typeof j.progress==='number'?j.progress:0;j.progressBase=j.progress;j.progressMax=j.progress;j.progressRate=0;j.progressAt=Date.now()
   j.finishedAt=Date.now()
   log(j,'error','任务失败：'+e.message)
  }finally{j.done=true;save()}
 })
 return pub(j,null)
}
http.createServer(async(req,res)=>{
 const send=x=>{res.setHeader('Content-Type','application/json');res.end(JSON.stringify(x))}
 try{
 if(req.headers.host!=='127.0.0.1:'+port||req.headers.origin&&req.headers.origin!=='http://'+req.headers.host)throw Error('仅限本地访问')
 const url=req.url
 if(url==='/state'){
  const now=Date.now()
  const queued=jobs.filter(j=>!j.done&&j.startedAt==null).sort((a,b)=>(a.createdAt||0)-(b.createdAt||0))
  const qpos=new Map(queued.map((j,i)=>[j.id,i+1]))
  return send({jobs:jobs.map(j=>pub(j,qpos.get(j.id)??null,now)),api,downloads:downloads(),wan:wanState(),mflux:hasMflux(),models:files.filter(x=>fs.existsSync(base+'/models/'+x)).length,online:await comfy('/system_stats').then(()=>true,()=>false),serverTime:now})
 }
 if(url==='/submit'&&req.method==='POST'&&req.headers['content-type']==='application/json'){
 let b='';req.setEncoding('utf8');for await(const chunk of req){b+=chunk;if(b.length>12000000)throw Error('首帧过大')}
 return send(await submit(JSON.parse(b)))
 }
 const path=url==='/'?'index.html':url.slice(1)
 if(!['index.html','scene.svg'].includes(path)&&!/^data\/[a-f0-9-]+(input)?\.(mp4|png|json)$/.test(path))throw Error('无此资源')
 const size=fs.statSync(path).size,range=req.headers.range?.match(/^bytes=(\d+)-(\d*)$/)
 const start=Number(range?.[1]||0),end=Math.min(Number(range?.[2]||size-1),size-1)
 if(start>end){res.writeHead(416);return res.end()}
 res.writeHead(range?206:200,{'Content-Type':{mp4:'video/mp4',png:'image/png',html:'text/html; charset=utf-8',svg:'image/svg+xml',json:'application/json'}[path.split('.').pop()],'Accept-Ranges':'bytes','Content-Length':end-start+1,...(range?{'Content-Range':'bytes '+start+'-'+end+'/'+size}:{})})
 fs.createReadStream(path,{start,end}).pipe(res)
 }catch(e){res.statusCode=400;send({error:e.message})}
}).listen(port,'127.0.0.1',()=>console.log('http://127.0.0.1:'+port))
