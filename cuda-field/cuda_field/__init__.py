"""cuda_field — CUDA surface re-expressed over the field layer.

CUDA is closed source: this is an API-surface rebuild from NVIDIA's
public documentation only (saved in ../cuda-docs/), riding the wave-1
HIP conversion's dispositions (HIP mirrors CUDA's surface; see
reports/stacks/teardown-map-cuda.md). Nothing proprietary was seen.

Implemented: the runtime surface under CUDA's names (cudaMalloc =
land, cudaFree = registry removal record, cudaMemcpy with all
direction kinds collapsed, the declared constitution for device
enumeration, streams/events as ordering records, cudaLaunchKernel as
address dispatch of a registered Python kernel), the driver-API names
that map to the same dispositions (cuInit, cuCtxCreate record,
cuLaunchKernel), and a representative cuBLAS subset riding
openblas_field. cuDNN and NCCL are omitted by name — see the README.
"""
from .runtime import (
    CudaEvent,
    CudaStream,
    cuCtxCreate,
    cuCtxSynchronize,
    cuDeviceGet,
    cuDeviceGetCount,
    cuInit,
    cuLaunchKernel,
    cudaDeviceGetAttribute,
    cudaDeviceSynchronize,
    cudaEventCreate,
    cudaEventElapsedTime,
    cudaEventRecord,
    cudaEventSynchronize,
    cudaFree,
    cudaGetDevice,
    cudaGetDeviceCount,
    cudaGetDeviceProperties,
    cudaHostAlloc,
    cudaLaunchKernel,
    cudaLaunchKernelEx,
    cudaMalloc,
    cudaMallocHost,
    cudaMallocManaged,
    cudaMemAdvise,
    cudaMemPrefetchAsync,
    cudaMemcpy,
    cudaMemcpyAsync,
    cudaMemcpyDeviceToDevice,
    cudaMemcpyDeviceToHost,
    cudaMemcpyDefault,
    cudaMemcpyFromSymbol,
    cudaMemcpyHostToDevice,
    cudaMemcpyHostToHost,
    cudaMemcpyPeer,
    cudaMemcpyToSymbol,
    cudaMemset,
    cudaSetDevice,
    cudaStreamCreate,
    cudaStreamSynchronize,
    cudaSuccess,
    dispatch_unit,
    register_kernel,
)
from .cublas import (
    CUBLAS_STATUS_SUCCESS,
    CUDA_R_32F,
    CUDA_R_64F,
    CublasHandle,
    cublasAxpy,
    cublasCreate,
    cublasDaxpy,
    cublasDestroy,
    cublasDdot,
    cublasDgemm,
    cublasDgemv,
    cublasDscal,
    cublasGemmEx,
    cublasGetStream,
    cublasSetStream,
)
from . import field_layer

__all__ = [n for n in dir() if n.startswith(("cuda", "cu", "cublas", "Cuda", "Cublas", "CUDA", "CUBLAS"))
           or n in ("register_kernel", "dispatch_unit", "field_layer")]
