"""RPG Forge — hybrid TRELLIS.2 decoders (BUILD 99 part 2, 2026-11-23). A ComfyUI custom node file of the forge's own.

William, 2026-11-22: "We should organize everything that fails on gpu only into a cpu/gpu hybrid thread." The step that
ran out of memory was VaeDecodeShapeTrellis at 1024 (a long, finely leaved thing: 11.27 GiB held, 3.91 GiB more asked on
a 16 GiB card). These two nodes do exactly what ComfyUI's own decoders do — they call them — with two differences:

  1. Before decoding, every other model is put away and the card's cache emptied, so the decoder has the card to itself.
  2. If it still runs out of memory, the decode runs again on the processor, in system memory, with a float32 copy of the
     decoder (the sparse convolutions in comfy/ldm/trellis2 are plain torch, so they run on the processor). Slow, at full
     resolution, never made smaller.

`offload`: gpu_then_cpu (default) · gpu (step 1 only) · cpu (step 2 only).

Loaded when ComfyUI starts. Nothing else of ComfyUI is changed; if this file fails to load, ComfyUI says so in its console
and carries on without it (the forge then keeps hybrid things waiting and says why). MIT, like the forge.
"""
from __future__ import annotations

import copy
import logging
import threading
import types

log = logging.getLogger("forge_hybrid_decode")
OFFLOAD = ["gpu_then_cpu", "gpu", "cpu"]
_LOCK = threading.Lock()


def _is_oom(e: BaseException) -> bool:
    import torch
    oom = getattr(torch, "OutOfMemoryError", None)
    if oom is not None and isinstance(e, oom):
        return True
    t = str(e).lower()
    return "out of memory" in t or "would exceed allowed memory" in t or "cublas_status_alloc_failed" in t


class _CpuDevices:
    """comfy.model_management as the decoder sees it during a processor decode: every device is the processor."""

    def __init__(self, real, cpu):
        self._real, self._cpu = real, cpu

    def get_torch_device(self):
        return self._cpu

    def intermediate_device(self):
        return self._cpu

    def __getattr__(self, name):
        return getattr(self._real, name)


class _VaeOnCpu:
    """What the decoder needs of a VAE, with the model a float32 copy on the processor."""

    def __init__(self, vae, cpu):
        import torch
        self.first_stage_model = copy.deepcopy(vae.first_stage_model).to(cpu, torch.float32).eval()
        self.vae_dtype = torch.float32
        self._vae = vae

    def prepare_decode(self, *a, **k):
        return None

    def __getattr__(self, name):
        return getattr(self._vae, name)


def _free_card():
    import comfy.model_management as mm
    try:
        mm.unload_all_models()
    except Exception as e:  # noqa: BLE001
        log.warning("forge hybrid decode: could not put the models away (%s)", e)
    try:
        mm.soft_empty_cache()
    except Exception:  # noqa: BLE001
        pass


def run_hybrid(decode, vae, offload: str = "gpu_then_cpu", module=None):
    """`decode(vae)` runs ComfyUI's own decoder. Returns what it returns."""
    import torch
    import comfy.model_management as mm
    if module is None:
        from comfy_extras import nodes_trellis2 as module
    offload = offload if offload in OFFLOAD else "gpu_then_cpu"
    if offload in ("gpu_then_cpu", "gpu"):
        _free_card()
        try:
            out = decode(vae)
            log.info("forge hybrid decode: decoded on the card, with the card to itself")
            return out
        except Exception as e:  # noqa: BLE001
            if offload == "gpu" or not _is_oom(e):
                raise
            log.warning("forge hybrid decode: out of memory on the card even alone (%s) — decoding on the processor, in "
                        "system memory (slow, full resolution)", str(e).splitlines()[0][:200])
            _free_card()
    cpu = torch.device("cpu")
    with _LOCK:
        proxy = _VaeOnCpu(vae, cpu)
        real_comfy = module.comfy
        module.comfy = types.SimpleNamespace(**{k: getattr(real_comfy, k) for k in ("utils", "latent_formats")
                                                if hasattr(real_comfy, k)}, model_management=_CpuDevices(mm, cpu))
        try:
            with torch.inference_mode():
                out = decode(proxy)
        finally:
            module.comfy = real_comfy
            del proxy
    log.info("forge hybrid decode: decoded on the processor")
    return out


def _nodes():
    from comfy_api.latest import IO
    from comfy_extras import nodes_trellis2 as t2

    def schema_from(base, node_id, name):
        s = base.define_schema()
        s.node_id = node_id
        s.display_name = name
        s.inputs = list(s.inputs) + [IO.Combo.Input("offload", options=OFFLOAD, default="gpu_then_cpu", optional=True)]
        return s

    class VaeDecodeShapeTrellisHybrid(t2.VaeDecodeShapeTrellis):
        @classmethod
        def define_schema(cls):
            return schema_from(t2.VaeDecodeShapeTrellis, "VaeDecodeShapeTrellisHybrid",
                               "Trellis2 VAE Decode Shape (forge hybrid: card alone, then processor)")

        @classmethod
        def execute(cls, samples, vae, offload="gpu_then_cpu"):
            return run_hybrid(lambda v: t2.VaeDecodeShapeTrellis.execute(samples, v), vae, offload, t2)

    class VaeDecodeTextureTrellisHybrid(t2.VaeDecodeTextureTrellis):
        @classmethod
        def define_schema(cls):
            return schema_from(t2.VaeDecodeTextureTrellis, "VaeDecodeTextureTrellisHybrid",
                               "Trellis2 VAE Decode Texture (forge hybrid: card alone, then processor)")

        @classmethod
        def execute(cls, samples, vae, shape_subdivides, offload="gpu_then_cpu"):
            return run_hybrid(lambda v: t2.VaeDecodeTextureTrellis.execute(samples, v, shape_subdivides), vae, offload, t2)

    return [VaeDecodeShapeTrellisHybrid, VaeDecodeTextureTrellisHybrid]


async def comfy_entrypoint():
    from comfy_api.latest import ComfyExtension

    class ForgeHybridDecode(ComfyExtension):
        async def get_node_list(self):
            return _nodes()

    return ForgeHybridDecode()
