"""VisualJev answer-SFT LoRA, official option-token readout on a bounded original thumbnail."""
import argparse
import base64
import hashlib
import json
from io import BytesIO
from pathlib import Path
from threading import Lock

import torch
import uvicorn
from fastapi import FastAPI, HTTPException
from peft import PeftModel
from PIL import Image
from vdm.models.vdm_model import VDM

ADAPTER_HASH='4584eae896796372a0ff657d47de02b19ceea8962f6b58609ed570bc8ac8cd37'

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--base',required=True)
    parser.add_argument('--adapter',type=Path,required=True)
    parser.add_argument('--port',type=int,required=True)
    args=parser.parse_args()
    with (args.adapter/'adapter_model.safetensors').open('rb') as f:
        digest=hashlib.file_digest(f,'sha256').hexdigest()
    if digest!=ADAPTER_HASH:raise ValueError('Unexpected VisualJev adapter weights')
    model=VDM(args.base,device='cuda',dtype=torch.bfloat16,with_heads=False)
    model.backbone=PeftModel.from_pretrained(model.backbone,str(args.adapter),local_files_only=True).eval()
    app=FastAPI()
    lock=Lock()

    @app.post('/predict')
    def predict(request:dict):
        if set(request)!={'image_png','state','rubric','options'}:raise HTTPException(422,'Unexpected scorer fields')
        opts=request['options']
        if not isinstance(opts,list) or len(opts)!=3 or not all(isinstance(o,str) and o for o in opts):
            raise HTTPException(422,'Expected three explicit score descriptions')
        if len(request['image_png'])>2000000:raise HTTPException(422,'Thumbnail exceeds request limit')
        try:
            with Image.open(BytesIO(base64.b64decode(request['image_png'],validate=True))) as im:
                if im.format!='PNG' or im.width*im.height>200704:raise ValueError('Invalid thumbnail')
                pixels=im.convert('RGB')
            context=json.dumps(request['state'],ensure_ascii=False).replace('<',r'\u003c')
            questions=[dict(qtype='choice',instruction=request['rubric'],candidates=opts)]
            with lock,torch.inference_mode():
                group=model.prepare_group(pixels,questions,shared_context=context)
                out=model.run_independent(group)
                probs=out['lm_option_logits'][0,:3].float().softmax(-1).tolist()
            return dict(adapter_sha256=digest,input_mode='original_thumbnail',answer_index=probs.index(max(probs)),probabilities=probs)
        except (ValueError,KeyError,TypeError) as exc:raise HTTPException(422,str(exc)) from exc
    uvicorn.run(app,host='127.0.0.1',port=args.port)

if __name__=='__main__':main()
