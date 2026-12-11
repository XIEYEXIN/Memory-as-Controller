"""A bounded original-image observation shared by the two image-aware S controls."""
import base64
from io import BytesIO
from math import sqrt
from PIL import Image, ImageOps

MAX_PIXELS = 200704
ADAPTER_SHA256 = '4584eae896796372a0ff657d47de02b19ceea8962f6b58609ed570bc8ac8cd37'

def original_thumbnail(path):
    with Image.open(path) as src:
        scale = min(1.0, sqrt(MAX_PIXELS / (src.width * src.height)))
        size = (max(1, int(src.width * scale)), max(1, int(src.height * scale)))
        # Resize before RGB conversion to avoid keeping a second full-resolution image.
        small = ImageOps.exif_transpose(src.resize(size, Image.Resampling.LANCZOS)).convert('RGB')
    with BytesIO() as out:
        small.save(out, format='PNG')
        return base64.b64encode(out.getvalue()).decode('ascii')

VISUAL_SCOPE = ('The evaluator sees the supplied thumbnail of the original image, the question, and recorded text. '
                'The planner may also see higher-resolution detail or returned pixels unavailable in this thumbnail. '
                'Use visible detail when it distinguishes the submitted option. An unresolved detail merits 0.')
