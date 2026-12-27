"""Auto-imported by every Python process in the render workflows (PYTHONPATH).

PyTorch >= 2.16 removed the public torch.jit.script / trace / load / save /
freeze names; only the private torch.jit._script.* functions remain. The
Hugging Face Audio8 codec module (modeling_arktts_codec.py) decorates with
@torch.jit.script at import time and crashes on torch >= 2.16 with
"AttributeError: module 'torch.jit' has no attribute 'script'".

Restore the aliases when the public names are missing. The workflows also pin
torch<2.16 in scripts/install_audio8.py; this shim is the second line of
defense so a future unpinned upgrade cannot break the codec import again.
"""
try:
    import torch

    _jit = torch.jit
    _priv = getattr(_jit, "_script", None)
    if _priv is not None:
        for _name in ("script", "trace", "load", "save", "freeze"):
            if not hasattr(_jit, _name):
                _fn = getattr(_priv, _name, None)
                if _fn is not None:
                    setattr(_jit, _name, _fn)
except Exception:
    # A compat shim must never break interpreter startup.
    pass
