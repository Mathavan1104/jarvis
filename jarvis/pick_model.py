"""Detects your GPU's VRAM and picks the biggest brain that runs well on it.
Writes the choice to model_override.txt (which config.py reads at startup).
Delete model_override.txt any time to force the default from config.py."""

import subprocess
import sys
from pathlib import Path


def vram_mb() -> int:
    try:
        out = subprocess.check_output(
            ["nvidia-smi", "--query-gpu=memory.total",
             "--format=csv,noheader,nounits"],
            stderr=subprocess.DEVNULL, text=True, timeout=10)
        return max(int(x.strip()) for x in out.strip().splitlines() if x.strip())
    except Exception:
        return 0


v = vram_mb()
if v >= 15000:
    m = "gpt-oss:20b"        # 21B MoE, needs ~16 GB to sit fully on GPU
elif v >= 10000:
    m = "qwen2.5:14b"
elif v >= 5500:
    m = "qwen2.5:7b"
else:
    m = "llama3.2:3b"        # small/no NVIDIA GPU detected

Path(__file__).parent.joinpath("model_override.txt").write_text(m, encoding="utf-8")
gpu = f"{v} MB VRAM detected" if v else "no NVIDIA GPU detected"
print(f"[gpu] {gpu} -> brain model: {m}", file=sys.stderr)
print(m)
