# AdrenoMetal

Metal frontend through `UniXNU/metal2vulkan` and Turnip.

## Translator and runtime

This repository targets the `UniXNU/metal2vulkan` fork (`development` branch, pinned in `UniXNU/scripts/data/gpu-metal-vulkan-inputs.json` at `87a869f7fc4b73265d4812c40d8cccb6a83c7b17`, based on upstream `steelbrain/metal2vulkan` `0c9db4976504d3eba5898506098e7ec00b7418dc`).

The five UniXNU runtime and translator changes are maintained directly in `UniXNU/metal2vulkan` rather than as carried files under `bridge/patches/`:

- Nonpresenting Vulkan instance creation without surface or swapchain requirements for native scanout.
- Deferred native display scheduling after the final driver submission so display fence capture includes the current frame.
- Read-only host-memory buffer imports.
- Zero-copy in-place linear textures (with `VK_EXT_attachment_feedback_loop_layout`) over imported host memory.
- Entry-return floor tail guard across translator shader stages.

## Bridge architecture

The Uke consumer patches accept metallib containers whose metadata begins
directly after the function table, without an extended-header tag list. Section
offsets bound an existing extended header, while metadata and bitcode hash
validation remain in place. The parser regression covers both metadata size
conventions, a missing header, a truncated header and corrupted bitcode.

Both buffer/texture blit selectors with `options:MTLBlitOptionNone` enter the
same validated copy path as their no-options forms. Unity uses the options
selector for dynamic glyph atlas uploads. Unsupported aspect/layout options
refuse the affected command instead of returning through a void no-op.

Indirect buffer and texture declarations, heap declarations, encoder barriers, concurrent compute and queue enqueueing use the runtime public APIs. Commands retain both Objective-C resource owners and consumer placement leases until real GPU completion. Native IOSurface writes are marked across render attachments, resolves, blits and shader-write bindings; ordinary commands keep upstream scheduling behavior.

AdrenoMetal owns descriptor-index grants, heap and buffer placement leases, bounded completion waits, pooled private storage for memoryless descriptors, and compute-based two-plane YCbCr IOSurface conversion with seed-tracked refresh. Commands retain consumer ownership tokens through GPU retirement. Texture views retain backing leases separately from descriptor indices.

On iPadOS, NV12/P010 video imports use a weak mapping cache in both clients and the render server. A cached mapping retains its IOSurface without marking it in use. Compositing commands and asynchronous YCbCr conversions hold separate use counts until GPU completion; conversion failure paths balance their counts before releasing the source mapping. This lets a frame pool recycle completed surfaces while Core Animation retains cached textures.

`python3 tools/test-video-surface-cache.py` executes the actual import and cache-hit code on Linux and rejects the previous client strong-cache and render-server use-count behavior. `rustc --edition 2024 --test bridge/NativeMetalSurfaceUse.rs` tests conversion ownership across completion, early failure, rejected callbacks and concurrent retirements.

Binary archives and the read-only system cache populate the runtime cache directory, isolated by runtime build identity. Imports preserve the generation lock, byte accounting and version record. A system-cache writer publishes readable files; ordinary applications create no publication worker. Pipeline creation and cache decoding remain runtime operations.

## Uncommitted command buffers

The bridge removes a runtime queue reservation when the frontend releases an
enqueued command buffer without committing it. Otherwise the FIFO's reference
keeps that command and its bounded queue slot alive, blocking later submissions.
Committed buffers keep their ordering and callbacks. Runtime patch 0090 tests
128 reservation/release cycles and a committed follower behind a discarded head.
The Uke Genshin fix candidate is awaiting hardware qualification.

## Separate depth and stencil attachments

The bridge maps separate 32-bit depth and 8-bit stencil attachments to a shared
D32S8 scratch image per queue. GPU buffer/plane copies load the source planes and
store the rounded render area back to the original textures. Pipeline formats
and sampled attachment aliases use the packed image. Scratch ownership lasts
through completion, and a two-entry cache bounds idle allocations.
A depth/stencil attachment sampled during its pass uses a GPU shadow of the
latest rendered contents. Shadow copies split depth and stencil aspects into
separate Vulkan regions and refresh after a barrier. Single-sample, non-layered
passes without resolves are supported. Other shapes
return an explicit error. The ignored Vulkan test in `NativeMetalDepthStencil.rs`
checks plane values, Load/Clear/Store, untouched pixels outside the render band,
actual drawing and a stencil aspect view; run it with a CPU ICD or GPU.

Runtime patch 0091 restricts unknown usage on block-compressed textures to
sampling and format views. Unity also explicitly requests ShaderRead | RenderTarget
for ordinary ASTC assets; the bridge preserves that Metal metadata and allocates
the compressed sampling image without an unusable attachment flag. Actual render
attachment use remains refused. GPU tests cover block-byte round trips and refusal
of real attachment use.

## Validation

Command-buffer callback state uses a private mutex. Consumers can hold the
command buffer's Objective-C monitor while waiting for scheduling or completion;
callbacks run outside the private mutex. The scheduling flag is atomic because
status queries read it concurrently with callback delivery.

`python3 tools/test-command-buffer-monitor.py` executes the actual `didSchedule`
method on Linux with libobjc and small array/dispatch peers. It covers a caller-held
monitor with and without a scheduled handler, and callback reentry into the
private mutex. `--source FILE` runs the same reproducer against an older frontend.
The Metal host suite's `scheduled_host.mm` also covers caller-held monitors for
successful and refused command buffers with and without scheduled handlers.

Host regression tests cover descriptor-index exhaustion and retirement, completion timeouts, concurrent cache imports, cache ownership checks, heap placement, indirect declarations, texture views and heap retention behind an unsignaled event.

`python3 tools/test-blit-options.py` executes the actual options methods with
Linux/libobjc recording peers, checking both directions, all copy-layout fields
and unsupported-option refusal. The Metal interface suite tests an offset,
row-padded A8 subregion round trip and untouched bytes outside it.

End-to-end macOS 27.3 (`26C5035r`) rendering, live window dragging, zero-copy host-import linear textures and fault-free SMMU/GPU execution have been validated on `sheng` (Adreno 740).
