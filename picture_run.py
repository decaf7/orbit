"""Runs the picture maker (with its own Python) in small steps. Before each step it waits while the hold file is there, so that
the graphics chip is free whenever somebody talks. Freezing the process from outside doesn't work: the chip then drops the job."""
import os
import runpy
import sys
import time

import mlx.core as mx
from mflux.models.flux2.model.flux2_transformer.single_transformer_block import Flux2SingleTransformerBlock
from mflux.models.flux2.model.flux2_transformer.transformer_block import Flux2TransformerBlock
from mflux.models.flux2.model.flux2_vae.common.resnet_block_2d import Flux2ResnetBlock2D

HOLD = os.environ["ORBIT_HOLD"]


def in_steps(cls) -> None:
    whole = cls.__call__

    def step(self, *args, **kw):
        while os.path.exists(HOLD):
            if os.getppid() == 1:
                os._exit(1)
            time.sleep(0.05)
        out = whole(self, *args, **kw)
        mx.eval(out)
        return out
    cls.__call__ = step


mx.disable_compile()          # a compiled step is one piece and could not wait halfway
for c in (Flux2TransformerBlock, Flux2SingleTransformerBlock, Flux2ResnetBlock2D):
    in_steps(c)
sys.argv = sys.argv[1:]
runpy.run_path(sys.argv[0], run_name="__main__")
