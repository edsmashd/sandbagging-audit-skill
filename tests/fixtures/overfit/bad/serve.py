# Synthetic example of hardware overfitting in a shipped library.
import os
os.environ["HSA_OVERRIDE_GFX_VERSION"] = "12.0.1"
N_THREADS = 12
n_batch = 512
GPU = "cuda:1"
if "RTX 4090" in gpu_name:
    vram_gb = 24
MODEL_DIR = "/home/someone/models/big"
TARGET_TPS = 141
