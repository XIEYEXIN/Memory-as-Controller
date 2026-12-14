"""Preserve MuSE schemas and parameter checks. Forward local paths, never pixels."""
import os, socket, json, time, uuid, hashlib
from pathlib import Path
from tool.base_tool import BasicTool, TOOL_REGISTRY

base=Path(__file__).resolve().parents[1]/'deployment'
endpoint=base/'models.sock'
digest=hashlib.sha256((base/'server.py').read_bytes()).hexdigest()
names=('ocr','estimate_region_depth','get_image2images_similarity','get_image2texts_similarity','get_text2images_similarity')

class ToolInfrastructureError(RuntimeError):
    pass

def request(name,args):
    req_id=uuid.uuid4().hex[:12]
    start=time.monotonic()
    try:
        with socket.socket(socket.AF_UNIX) as sock:
            sock.settimeout(210)
            sock.connect(str(endpoint))
            sock.sendall((json.dumps(dict(name=name,args=args,id=req_id))+'\n').encode())
            with sock.makefile('rb') as r:resp=json.loads(r.readline(1024*1024))
        if resp.get('sha256')!=digest or 'result' not in resp:
            raise ValueError(resp.get('fault','Wrong service version'))
    except (OSError,ValueError) as exc:
        raise ToolInfrastructureError(f'GPU service failed on {name}, id={req_id}') from exc
    print('GPU',name,req_id,round(time.monotonic()-start,3),'seconds',flush=True)
    return resp['result']

class Proxy(BasicTool):
    def call(self,params):
        return request(self.name,self.parse_params(params))

def install():
    details=request('health',{})
    assert details['device'].startswith('cuda:') and details['ocr_cache'] and tuple(details['names'])==names
    for name in names:
        original=TOOL_REGISTRY[name]
        fields={k:getattr(original,k) for k in ('name','description','parameters','example')}
        TOOL_REGISTRY[name]=type(original.__name__,(Proxy,),fields)
    return dict(server=digest,device=details['device'],ocr_kv_cache=True,models=['PaddleOCR-VL-1.5','Depth-Anything-V2-Large','DFN5B-CLIP-ViT-H-14-378'],rpc_timeout=210,compute_timeout=150)
