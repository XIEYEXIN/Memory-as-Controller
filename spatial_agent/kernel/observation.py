"""Bounded actual return values for StructuredToolCall feedback, never large tensors."""
import json
import math


def small_result_value(value, max_items=32, max_chars=1200):
    if (type(value).__module__.startswith('spatial_agent.kernel_types.') and
            type(value).__name__ in {'VisualFeedback','PerFrameMask','Reconstruction'}):
        # Actual public metadata only. Never serialize the image, point map or masks.
        result={}
        for name in ('description','labels','num_objects','metric_scale'):
            if hasattr(value,name):
                captured=small_result_value(getattr(value,name),max_items,max_chars)
                if 'value' in captured:result[name]=captured['value']
        return result
    remaining=[max_items]
    def convert(obj):
        remaining[0]-=1
        if remaining[0]<0:
            raise ValueError('Large result')
        if obj is None or isinstance(obj,(str,bool,int)):
            if isinstance(obj,str) and len(obj)>max_chars:
                raise ValueError('Large text result')
            return obj
        if isinstance(obj,float):
            return obj if math.isfinite(obj) else str(obj)
        if isinstance(obj,(list,tuple)):
            if len(obj)>max_items:raise ValueError('Large result')
            return [convert(v) for v in obj]
        if isinstance(obj,dict) and len(obj)<=max_items and all(isinstance(k,str) for k in obj):
            return {k:convert(v) for k,v in obj.items()}
        # Numpy small arrays/scalars only; never copy a large array to Python.
        if type(obj).__module__.startswith('numpy') and hasattr(obj,'size') and obj.size<=max_items:
            return convert(obj.tolist())
        raise ValueError('Keep the native type/shape summary')
    try:
        converted=convert(value)
        if len(json.dumps(converted,ensure_ascii=False,allow_nan=False))>max_chars:
            return {}
        return {'value':converted}
    except (ValueError,TypeError,OverflowError):
        return {}
