# Wave 3 — Stage 1 — Structural review

**Category: VERIFIED** (checked in this sandbox by the coordinator at
rollup; sizes re-measured on disk, layer identity re-hashed, pristine
state taken from each child's end-of-run verification).

## Scope, as locked in the approved plan

Wave 3 covers **two stacks: Mesa and the kernel DRM subsystem** —
treated as one batch because in the stock world they are one stack
(Mesa's drivers talk to the kernel through DRM; wave 1 converted the
userspace side of that interface, libdrm). Scope locks held: Mesa's
Gallium core converted once with the four named driver families as
maps on top; DRM scoped to the subsystem surface of a sparse Linux
checkout (`drivers/gpu/drm` + `include/drm` + `include/uapi/drm`),
per-vendor driver subdirectories inventoried as a class by size.

## Trees are complete and coherent

| Field build | Bytes | Files |
|---|---:|---:|
| `mesa-field/` | 31,775 | 6 |
| `kernel-drm-field/` | 27,059 | 7 |

Coordinator re-measurement matches both children's numbers exactly:
Mesa pristine 278,506,197/11,907; DRM scope 649,992,918/8,481 in its
three parts (drivers/gpu/drm 647,518,622/8,282; include/drm
1,504,100/165; include/uapi/drm 970,196/34) — all working tree excl.
`.git`.

Pristine trees untouched: Mesa verified by `find -newer mesa/.git/index`
(its clone marker predated the clone; the substitution is stated in
its summary), DRM by `git status --porcelain` = 0 lines. Neither tree
was executed, imported, or built; the Mesa child flagged a runtime
security notice on the clone's content and its inventory was
`du`/`find`/plain header reading — the task's method in any case.

## One shared field layer, still not forked

`field_layer.py` is byte-identical (md5
`af47ed2880e183568b3e55eee7ac6323`) in all **twenty-one** field
packages now on disk.

## Every removed silicon part is accounted for

Mesa: the compiler stack (NIR 6,219,620 B, GLSL 3,567,145 B, SPIR-V
1,924,769 B) and every per-driver backend are dispositioned — the
four named families (Intel `src/intel/` 68,070,225 B incl. 45,756,394 B
of `intel/perf/` silicon telemetry; AMD `src/amd/` 26,057,902 B;
Panfrost 12,283,169 B; Freedreno 14,448,736 B) as mapped-not-built per
the scope lock, the rest of the driver zoo named with sizes. DRM:
the ioctl channel, TTM's placement/eviction machinery, the GPU
scheduler, and the per-vendor drivers as a class; dma-fence (in
`drivers/dma-buf/`, outside the sparse set) is recorded as adjacent
in the map — scope was not expanded to chase it.
