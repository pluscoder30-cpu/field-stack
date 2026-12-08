"""CUDA runtime surface, re-expressed over the shared field layer.

Built FROM the wave-1 HIP conversion: HIP mirrors CUDA's surface, and
this module follows hip_field/runtime.py's dispositions row for row
(see reports/stacks/teardown-map-hip.md, surface-mapping table, and
reports/stacks/teardown-map-cuda.md). CUDA is closed source — nothing
here is ported from NVIDIA code, which was never seen; the surface is
rebuilt from NVIDIA's public documentation only (saved in cuda-docs/).

One holographic address space. No host/device split, so every
cudaMemcpyKind collapses to resolve/land; no device selection, so
device calls return the declared constitution; no per-SM code objects,
so a kernel is a registered Python callable dispatched by address.
Allocations keep a stable logical pointer (the first field address);
writes land a new payload and the cuda registry (persisted beside the
field registry) records which landing currently backs the pointer.
"""
from __future__ import annotations
import json, os, struct
from .field_layer import default_space, FIELD_GPU_UNITS, FIELD_CORE_UNITS, FIELD_AUX_UNITS, FIELD_UNITS_TOTAL

# memcpy kinds — all collapse (one space, no direction)
cudaMemcpyHostToHost=0; cudaMemcpyHostToDevice=1; cudaMemcpyDeviceToHost=2; cudaMemcpyDeviceToDevice=3; cudaMemcpyDefault=4
cudaSuccess=0

def _store_dir(): return default_space().store_dir
def _reg_path(): return os.path.join(_store_dir(), "cuda_registry.json")
def _load():
    p=_reg_path()
    if os.path.exists(p):
        with open(p) as fh: return json.load(fh)
    return {"allocs":{}, "freed":[], "streams":{}, "events":{}, "seq":0, "current_device":0, "symbols":{}}
def _save(r):
    p=_reg_path(); tmp=p+".tmp"
    with open(tmp,"w") as fh: json.dump(r,fh)
    os.replace(tmp,p)
def _alloc(r, ptr):
    if ptr in r["freed"] or ptr not in r["allocs"]: raise ValueError(f"cuda pointer {ptr} is freed or unknown")
    return r["allocs"][ptr]

def _encode(values, dtype):
    if dtype=="float64": return struct.pack(f"<{len(values)}d", *[float(v) for v in values])
    if dtype=="int64": return struct.pack(f"<{len(values)}q", *[int(v) for v in values])
    raise ValueError(dtype)
def _decode(data, dtype, count):
    if dtype=="float64": return list(struct.unpack(f"<{count}d", data[:8*count]))
    if dtype=="int64": return list(struct.unpack(f"<{count}q", data[:8*count]))
    return data

def read_alloc(ptr):
    """Decoded current values of an allocation (used by the cuBLAS surface)."""
    r=_load(); a=_alloc(r,ptr); data=default_space().resolve(a["current"])
    if a["dtype"] in ("float64","int64"): return a["dtype"], _decode(data, a["dtype"], a["count"])
    return a["dtype"], data
def write_alloc(ptr, values, dtype=None):
    """Land new values behind an existing pointer (write-back)."""
    r=_load(); a=_alloc(r,ptr)
    dt=dtype or a["dtype"]
    if dt not in ("float64","int64"): raise ValueError(f"numeric write-back needs float64/int64, got {dt}")
    a["current"]=default_space().land("cuda:writeback", _encode(list(values), dt)); a["dtype"]=dt; a["count"]=len(list(values)); a["size"]=8*len(list(values)); _save(r); return ptr

# --- allocation: cudaMalloc = land -------------------------------------------
def cudaMalloc(size, dtype="bytes", count=None):
    """Land a payload; return its field address as the device pointer."""
    if isinstance(size,(bytes,bytearray)):
        payload=bytes(size); size=len(payload)
    else:
        payload=b"\x00"*int(size)
    if dtype in ("float64","int64") and count is None: count=int(size)//8
    ptr=default_space().land("cudaMalloc", payload)
    r=_load(); r["allocs"][ptr]={"current":ptr,"size":int(size),"dtype":dtype,"count":count}; _save(r)
    return ptr
def cudaMallocManaged(size, dtype="bytes", count=None): return cudaMalloc(size,dtype,count)  # no managed migration/promotion: same space
def cudaMallocHost(size, dtype="bytes", count=None): return cudaMalloc(size,dtype,count)      # no host tier: same space
cudaMallocPitch=cudaMalloc; cudaMallocArray=cudaMalloc; cudaHostAlloc=cudaMallocHost
def cudaFree(ptr):
    """Registry removal record: pointer is marked freed and no longer resolves through this surface."""
    r=_load(); _alloc(r,ptr); r["freed"].append(ptr); del r["allocs"][ptr]; _save(r); return cudaSuccess
cudaFreeHost=cudaFree; cudaFreeArray=cudaFree

# --- transfer: cudaMemcpy = resolve / land ------------------------------------
def cudaMemcpy(dst, src, count=None, kind=None):
    """All kinds collapse. dst=ptr,src=bytes/list -> land (write, returns ptr).
    dst=None,src=ptr -> resolve (read, returns bytes or decoded list).
    dst=ptr,src=ptr -> device-to-device = resolve src, land into dst."""
    space=default_space(); r=_load()
    if dst is None:  # "to host" — resolve
        a=_alloc(r,src); data=space.resolve(a["current"])
        if a["dtype"] in ("float64","int64"): return _decode(data,a["dtype"],a["count"])
        return data[:count] if count is not None else data
    a=_alloc(r,dst)
    if isinstance(src,str): data=space.resolve(_alloc(r,src)["current"])
    elif isinstance(src,(list,tuple)):
        dtype="float64" if any(isinstance(v,float) for v in src) else "int64"
        data=_encode(src,dtype); a["dtype"]=dtype; a["count"]=len(src)
    else: data=bytes(src)
    if count is not None: data=data[:count]
    new=space.land("cudaMemcpy", data); a["current"]=new; a["size"]=len(data); _save(r); return dst
def cudaMemcpyAsync(dst, src, count=None, kind=None, stream=None):
    return _stream_op(stream,"cudaMemcpy",cudaMemcpy(dst,src,count,kind))
cudaMemcpyPeer=lambda dst,src,count=None: cudaMemcpy(dst,src,count)  # no peer devices: resolve + land
def cudaMemcpyToSymbol(symbol, src, count=None):
    """Land under a named landing (the field form of a device symbol)."""
    ptr=cudaMalloc(src if isinstance(src,(bytes,bytearray)) else count or 0)
    if isinstance(src,(list,tuple)): cudaMemcpy(ptr, src)
    elif isinstance(src,(bytes,bytearray)): pass  # already landed by cudaMalloc(bytes)
    r=_load(); r.setdefault("symbols",{})[str(symbol)]=ptr; _save(r); return ptr
def cudaMemcpyFromSymbol(symbol, count=None):
    r=_load(); ptr=r["symbols"][str(symbol)]; return cudaMemcpy(None, ptr, count=count)
def cudaMemset(ptr, value, count=None):
    r=_load(); a=_alloc(r,ptr); n=count if count is not None else a["size"]
    new=default_space().land("cudaMemset", bytes([int(value)&0xFF])*n); a["current"]=new; a["size"]=n; _save(r); return ptr
cudaMemsetAsync=cudaMemset
def cudaMemPrefetchAsync(ptr, count=None, device=0, stream=None): return cudaSuccess  # one space: nothing migrates
def cudaMemAdvise(ptr, count=None, advice=None, device=0): return cudaSuccess          # one space: no advice to give

# --- device: declared constitution, never probed ------------------------------
def cudaGetDeviceCount(): return FIELD_UNITS_TOTAL
def cudaGetDeviceProperties(device=0):
    if not 0 <= int(device) < FIELD_UNITS_TOTAL: raise ValueError("unit out of constitution range")
    u=int(device); kind="field_gpu" if u<FIELD_GPU_UNITS else "field_core" if u<FIELD_GPU_UNITS+FIELD_CORE_UNITS else "field_aux"
    return {"unit":u,"kind":kind,"field_gpu_units":FIELD_GPU_UNITS,"field_core_units":FIELD_CORE_UNITS,"field_aux_units":FIELD_AUX_UNITS,"of_total":FIELD_UNITS_TOTAL,"name":f"field unit {u} ({kind})","major":None,"minor":None,"computeCapability":None,"multiProcessorCount":FIELD_UNITS_TOTAL,"totalGlobalMem":None}
cudaDeviceProp=cudaGetDeviceProperties
def cudaSetDevice(device=0):
    if not 0 <= int(device) < FIELD_UNITS_TOTAL: raise ValueError("unit out of constitution range")
    r=_load(); r["current_device"]=int(device); _save(r); return cudaSuccess
def cudaGetDevice():
    return _load().get("current_device",0)
def cudaDeviceSynchronize(): return cudaSuccess
def cudaDeviceGetAttribute(attr, device=0):
    props=cudaGetDeviceProperties(device); return props.get(attr)

# --- driver-API names that map to the same dispositions -----------------------
def cuInit(flags=0): return cudaSuccess
def cuDeviceGetCount(): return FIELD_UNITS_TOTAL
def cuDeviceGet(device=0): return int(device)
def cuCtxCreate(device=0):
    """A context record, not a per-device process: records the current unit."""
    cudaSetDevice(device); return {"context_of_unit": int(device)}
def cuCtxSynchronize(): return cudaSuccess
def cuLaunchKernel(kernel, grid=None, block=None, stream=None, args=()):
    return cudaLaunchKernel(kernel, grid=grid, block=block, stream=stream, args=args)
# cuModuleLoad / cuModuleLoadFatBinary are omitted by name (per-SM code objects) — see README.

# --- streams / events: ordering records over landings -------------------------
class CudaStream:
    def __init__(self): self.id=None; self.records=[]
    def __repr__(self): return f"CudaStream({self.id})"
def cudaStreamCreate():
    r=_load(); r["seq"]+=1; sid=f"stream-{r['seq']}"; r["streams"][sid]=[]; _save(r)
    s=CudaStream(); s.id=sid; return s
def _stream_op(stream, op, result):
    if stream is not None:
        r=_load(); rec={"seq":len(r["streams"].get(stream.id,[]))+1,"op":op,"stream":stream.id}
        r["streams"].setdefault(stream.id,[]).append(rec); _save(r); stream.records.append(rec)
    return result
def cudaStreamSynchronize(stream):
    r=_load(); return list(r["streams"].get(stream.id,[])) if stream else []
class CudaEvent:
    def __init__(self): self.id=None; self.stream=None; self.seq=None
def cudaEventCreate():
    r=_load(); r["seq"]+=1; e=CudaEvent(); e.id=f"event-{r['seq']}"; return e
def cudaEventRecord(event, stream=None):
    recs=cudaStreamSynchronize(stream) if stream else []
    event.stream=stream.id if stream else None; event.seq=len(recs); return cudaSuccess
def cudaEventSynchronize(event): return cudaSuccess
def cudaEventElapsedTime(event_start, event_end): return float((event_end.seq or 0)-(event_start.seq or 0))

# --- kernel launch: dispatch by address ---------------------------------------
_KERNELS={}
def register_kernel(name, fn): _KERNELS[name]=fn; return fn
def cudaLaunchKernel(kernel, grid=None, block=None, stream=None, args=()):
    """Dispatch a registered Python kernel over resolved payloads by address.
    List-decoded args are passed as mutable lists; mutated lists are re-landed
    (write-back). A returned list/bytes is landed as a new allocation (returned)."""
    fn=_KERNELS[kernel] if isinstance(kernel,str) else kernel
    space=default_space(); r=_load()
    decoded=[]; metas=[]
    for ptr in args:
        a=_alloc(r,ptr); data=space.resolve(a["current"])
        if a["dtype"] in ("float64","int64"): val=_decode(data,a["dtype"],a["count"])
        else: val=data
        decoded.append(val); metas.append((ptr,a))
    units=[space.dispatch_unit(ptr) for ptr in args]
    result=fn(*decoded)
    r=_load()
    for (ptr,a), val in zip(metas, decoded):
        if isinstance(val,list):
            data=_encode(val,a["dtype"] if a["dtype"] in ("float64","int64") else "float64")
            a2=_alloc(r,ptr); a2["current"]=space.land("cudaLaunchKernel:writeback",data); a2["dtype"]=a["dtype"]
    _save(r)
    out=None
    if isinstance(result,(list,tuple)):
        dtype="float64" if any(isinstance(v,float) for v in result) else "int64"
        out=cudaMalloc(_encode(list(result),dtype),dtype=dtype,count=len(result))
    elif isinstance(result,(bytes,bytearray)):
        out=cudaMalloc(bytes(result))
    _stream_op(stream,"cudaLaunchKernel",out)
    return {"result":out,"dispatch":units,"grid":grid,"block":block}
cudaLaunchKernelEx=cudaLaunchKernel
def dispatch_unit(ptr):
    r=_load(); a=_alloc(r,ptr); return default_space().dispatch_unit(a["current"])
