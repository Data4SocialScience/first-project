"""Remote-GPU inference protocol and client (brief §5.3)."""

from vp.remote_gpu.protocol import (
    RemoteGPUClient,
    RemoteGPUJobResponse,
    RemoteGPUJobSpec,
    RemoteGPUStatusResponse,
)

__all__ = [
    "RemoteGPUClient",
    "RemoteGPUJobResponse",
    "RemoteGPUJobSpec",
    "RemoteGPUStatusResponse",
]
