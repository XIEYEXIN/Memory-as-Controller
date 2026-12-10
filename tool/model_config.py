"""Model path configurations for local model files.

This file should be customized for your local environment.
Set the paths to your downloaded model files below.
"""

import os

# ============================================================
# CLIP Model (for similarity tools)
# ============================================================
# Required by: get_image2texts_similarity, get_image2images_similarity, get_text2images_similarity
# Download from: https://huggingface.co/laion/CLIP-ViT-H-14-378-quickgelu
CLIP_VERSION = "ViT-H-14-378-quickgelu"
CLIP_PRETRAINED = os.environ.get("CLIP_PRETRAINED", "/path/to/your/clip/model.bin")  # Replace with your CLIP model path

# ============================================================
# Depth Estimation Model
# ============================================================
# Required by: estimate_region_depth
# Download from: https://huggingface.co/depth-anything/Depth-Anything-V2-Large-hf
DEPTH_ANYTHING_PATH = os.environ.get("DEPTH_ANYTHING_PATH", "depth-anything/Depth-Anything-V2-Large-hf")  # Replace with your model path or HF model ID

# ============================================================
# OCR Model (PaddleOCR-VL)
# ============================================================
# Required by: ocr
# Download from: https://huggingface.co/PaddlePaddle/PaddleOCR-VL-1.5
PADDLE_OCR_VL_MODEL_PATH = os.environ.get("PADDLE_OCR_VL_MODEL_PATH", "/path/to/your/paddleocr/model")  # Replace with your PaddleOCR-VL model path

# ============================================================
# SAM3 Model (for object localization)
# ============================================================
# Required by: localize_objects
# Download from: https://huggingface.co/facebook/sam3
SAM3_MODEL_PATH = os.environ.get("SAM3_MODEL_PATH", "/path/to/your/sam3/model")  # Replace with your SAM3 model path
