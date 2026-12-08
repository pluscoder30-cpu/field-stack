"""HIP runtime surface, re-expressed over the shared field layer.

One holographic address space. No host/device split, so every memcpy
kind collapses to resolve/land; no device selection, so device calls
return the declared constitution; no per-arch binaries, so a kernel is
a registered Python callable dispatched by address.
Allocations keep a stable logical pointer (the first field address);
writes land a new payload and the hip registry (persisted beside the
field registry) records which landing currently backs the pointer.
"""
from __future__ import annotations
import json, os, struct
from .field_layer import default_space, FIELD_GPU_UNITS, FIELD_CORE_UNITS, FIELD_AUX_UNITS, FIELD_UNITS_TOTAL

# memcpy kinds — all collapse (one space, no direction)
hipMemcpyHostToHost=0; hipMemcpyHostToDevice=1; hipMemcpyDeviceToHost=2; hipMemcpyDeviceToDevice=3; hipMemcpyDefault=4
HIP_SUCCESS=0

def _store_dir(): return default_space().store_dir
def _reg_path(): return os.path.join(_store_dir(), "hip_registry.json")
def _load():
    p=_reg_path()
    if os.path.exists(p):
        with open(p) as fh: return json.load(fh)
    return {"allocs":{}, "freed":[], "streams":{}, "events":{}, "seq":0, "current_device":0}
def _save(r):
    p=_reg_path(); tmp=p+".tmp"
    with open(tmp,"w") as fh: json.dump(r,fh)
    os.replace(tmp,p)
def _alloc(r, ptr):
    if ptr in r["freed"] or ptr not in r["allocs"]: raise ValueError(f"hip pointer {ptr} is freed or unknown")
    return r["allocs"][ptr]

def _encode(values, dtype):
    if dtype=="float64": return struct.pack(f"<{len(values)}d", *[float(v) for v in values])
    if dtype=="int64": return struct.pack(f"<{len(values)}q", *[int(v) for v in values])
    raise ValueError(dtype)
def _decode(data, dtype, count):
    if dtype=="float64": return list(struct.unpack(f"<{count}d", data[:8*count]))
    if dtype=="int64": return list(struct.unpack(f"<{count}q", data[:8*count]))
    return data

# --- allocation: hipMalloc = land -------------------------------------------
def hipMalloc(size, dtype="bytes", count=None):
    """Land a payload; return its field address as the device pointer."""
    if isinstance(size,(bytes,bytearray)):
        payload=bytes(size); size=len(payload)
    else:
        payload=b"\x00"*int(size)
    if dtype in ("float64","int64") and count is None: count=int(size)//8
    ptr=default_space().land("hipMalloc", payload)
    r=_load(); r["allocs"][ptr]={"current":ptr,"size":int(size),"dtype":dtype,"count":count}; _save(r)
    return ptr
def hipMallocManaged(size, dtype="bytes", count=None): return hipMalloc(size,dtype,count)  # no managed promotion: same space
def hipMallocHost(size, dtype="bytes", count=None): return hipMalloc(size,dtype,count)      # no host tier: same space
hipMallocPitch=hipMalloc; hipMallocArray=hipMalloc
def hipFree(ptr):
    """Registry removal record: pointer is marked freed and no longer resolves through this surface."""
    r=_load(); _alloc(r,ptr); r["freed"].append(ptr); del r["allocs"][ptr]; _save(r); return HIP_SUCCESS
hipFreeHost=hipFree; hipFreeArray=hipFree

# --- transfer: hipMemcpy = resolve / land ------------------------------------
def hipMemcpy(dst, src, count=None, kind=None):
    """All kinds collapse. dst=ptr,src=bytes/list -> land (write, returns ptr).
    dst=None,src=ptr -> resolve (read, returns bytes or decoded list).
    dst=ptr,src=ptr -> device-to-device = resolve src, land into dst."""
    space=default_space(); r=_load()
    if dst is None:  # to host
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
    new=space.land("hipMemcpy", data); a["current"]=new; a["size"]=len(data); _save(r); return dst
hipMemcpyAsync=lambda dst,src,count=None,kind=None,stream=None: _stream_op(stream,"hipMemcpy",hipMemcpy(dst,src,count,kind))
hipMemcpyDtoH=lambda dst,src,count=None: hipMemcpy(None,src,count)
hipMemcpyHtoD=lambda dst,src,count=None: hipMemcpy(dst,src,count)
def hipMemset(ptr, value, count=None):
    r=_load(); a=_alloc(r,ptr); n=count if count is not None else a["size"]
    new=default_space().land("hipMemset", bytes([int(value)&0xFF])*n); a["current"]=new; a["size"]=n; _save(r); return ptr
hipMemsetAsync=hipMemset

# --- device: declared constitution, never probed ------------------------------
def hipGetDeviceCount(): return FIELD_UNITS_TOTAL
hipDeviceCount=hipGetDeviceCount
def hipGetDeviceProperties(device=0):
    if not 0 <= int(device) < FIELD_UNITS_TOTAL: raise ValueError("unit out of constitution range")
    u=int(device); kind="field_gpu" if u<FIELD_GPU_UNITS else "field_core" if u<FIELD_GPU_UNITS+FIELD_CORE_UNITS else "field_aux"
    return {"unit":u,"kind":kind,"field_gpu_units":FIELD_GPU_UNITS,"field_core_units":FIELD_CORE_UNITS,"field_aux_units":FIELD_AUX_UNITS,"of_total":FIELD_UNITS_TOTAL,"name":f"field unit {u} ({kind})","gcnArchName":None,"multiProcessorCount":FIELD_UNITS_TOTAL}
hipDeviceGetProperties=hipGetDeviceProperties
def hipSetDevice(device=0):
    if not 0 <= int(device) < FIELD_UNITS_TOTAL: raise ValueError("unit out of constitution range")
    r=_load(); r["current_device"]=int(device); _save(r); return HIP_SUCCESS
def hipGetDevice():
    return _load().get("current_device",0)
def hipDeviceSynchronize(): return HIP_SUCCESS

# --- streams / events: ordering records over landings -------------------------
class HipStream:
    def __init__(self): self.id=None; self.records=[]
    def __repr__(self): return f"HipStream({self.id})"
def hipStreamCreate():
    r=_load(); r["seq"]+=1; sid=f"stream-{r['seq']}"; r["streams"][sid]=[]; _save(r)
    s=HipStream(); s.id=sid; return s
def _stream_op(stream, op, result):
    if stream is not None:
        r=_load(); rec={"seq":len(r["streams"].get(stream.id,[]))+1,"op":op,"stream":stream.id}
        r["streams"].setdefault(stream.id,[]).append(rec); _save(r); stream.records.append(rec)
    return result
def hipStreamSynchronize(stream):
    r=_load(); return list(r["streams"].get(stream.id,[])) if stream else []
class HipEvent:
    def __init__(self): self.id=None; self.stream=None; self.seq=None
def hipEventCreate():
    r=_load(); r["seq"]+=1; e=HipEvent(); e.id=f"event-{r['seq']}"; return e
def hipEventRecord(event, stream=None):
    recs=hipStreamSynchronize(stream) if stream else []
    event.stream=stream.id if stream else None; event.seq=len(recs); return HIP_SUCCESS
def hipEventSynchronize(event): return HIP_SUCCESS
def hipEventElapsedTime(event_start, event_end): return float((event_end.seq or 0)-(event_start.seq or 0))

# --- kernel launch: dispatch by address ---------------------------------------
_KERNELS={}
def register_kernel(name, fn): _KERNELS[name]=fn; return fn
def hipLaunchKernel(kernel, grid=None, block=None, stream=None, args=()):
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
    # write back mutated numeric lists
    r=_load()
    for (ptr,a), val in zip(metas, decoded):
        if isinstance(val,list):
            data=_encode(val,a["dtype"] if a["dtype"] in ("float64","int64") else "float64")
            a2=_alloc(r,ptr); a2["current"]=space.land("hipLaunchKernel:writeback",data); a2["dtype"]=a["dtype"]
    _save(r)
    out=None
    if isinstance(result,(list,tuple)):
        dtype="float64" if any(isinstance(v,float) for v in result) else "int64"
        out=hipMalloc(_encode(list(result),dtype),dtype=dtype,count=len(result))
    elif isinstance(result,(bytes,bytearray)):
        out=hipMalloc(bytes(result))
    _stream_op(stream,"hipLaunchKernel",out)
    return {"result":out,"dispatch":units,"grid":grid,"block":block}
hipLaunchKernelEx=hipLaunchKernel; hipModuleLaunchKernel=hipLaunchKernel
def dispatch_unit(ptr):
    r=_load(); a=_alloc(r,ptr); return default_space().dispatch_unit(a["current"])
