"""Single-device, sequential MuSE tool inference, local user only, no media logging."""
import os, socketserver, json, sys, hashlib, time, threading
from pathlib import Path
import torch
from tool import TOOL_REGISTRY
from datetime import datetime
base=Path(__file__).resolve().parent
endpoint=base/'models.sock'
allowed=tuple(Path(r).resolve(strict=True) for r in os.environ['MUSE_ALLOWED_ROOTS'].split(os.pathsep) if r)
if not allowed:
    raise ValueError('Specify dataset and scratch roots')
names=('ocr','estimate_region_depth','get_image2images_similarity','get_image2texts_similarity','get_text2images_similarity')
digest=hashlib.sha256(Path(__file__).read_bytes()).hexdigest()
os.umask(0o077)
def note(*args):print(datetime.now().isoformat(timespec='seconds'),*args,flush=True)
gpu=os.environ['CUDA_VISIBLE_DEVICES']
assert torch.cuda.is_available() and torch.cuda.device_count()==1
torch.cuda.set_per_process_memory_fraction(.30,0)
tools={}
for k in names:
    obj=TOOL_REGISTRY[k]()
    obj.ensure_loaded('cuda:0')
    assert next(obj.model.parameters()).device.type=='cuda'
    if k=='ocr':obj.model.generation_config.use_cache=True
    tools[k]=obj
    note('loaded',k,obj.device,round(torch.cuda.memory_allocated()/2**20),'MiB')
def check(p):
    if not isinstance(p,str):return
    if '/' not in p and not Path(p).exists():return
    a=Path(p).resolve()
    if not any(a.is_relative_to(r) for r in allowed):raise ValueError('Image path outside tool workspace')
def infer(req):
    name=req['name']
    if name=='health':
        return dict(sha256=digest,device='cuda:'+gpu,names=names,ocr_cache=tools['ocr'].model.generation_config.use_cache,pid=os.getpid())
    obj=tools[name]
    args=obj.parse_params(req['args'])
    if 'image' in args:check(args['image'])
    for k in ('images','other_images'):
        if isinstance(args.get(k),list):
            for p in args[k]:check(p)
    start=time.monotonic()
    note('start',name,req['id'])
    result=obj.call(args)
    torch.cuda.synchronize()
    if result.get('error'):
        # Keep failures distinct from empty detections. Do not forward a traceback.
        result = {'error': str(result['error']).split('Traceback (most recent call last)')[0].strip()[:500]}
    note('finish',name,req['id'],round(time.monotonic()-start,3),'sec',round(torch.cuda.max_memory_allocated()/2**20),'MiB peak','error' if 'error' in result else 'ok')
    return result
def deadline():
    note('timeout, restarting GPU worker')
    os._exit(75)
class Handler(socketserver.StreamRequestHandler):
    def handle(self):
        self.request.settimeout(10)
        timer=threading.Timer(150,deadline)
        timer.daemon=True
        timer.start()
        try:
            req=json.loads(self.rfile.readline(1024*1024))
            answer={'result':infer(req),'sha256':digest}
        except Exception as e:
            note('RPC failed',type(e).__name__,str(e)[:90])
            if isinstance(e, torch.cuda.OutOfMemoryError) or 'cuda out of memory' in str(e).lower():
                answer={'result':{'error':'CUDA out of memory during tool execution'},'sha256':digest}
            else:
                answer={'fault':type(e).__name__,'sha256':digest}
        finally:timer.cancel()
        self.wfile.write((json.dumps(answer)+'\n').encode())
class Server(socketserver.UnixStreamServer):
    request_queue_size=32
endpoint.unlink(missing_ok=True)
with Server(str(endpoint),Handler) as srv:
    note('ready',digest,torch.cuda.get_device_name())
    srv.timeout=15
    while not (base/'finished').exists():srv.handle_request()
endpoint.unlink(missing_ok=True)
