# AdrenoMetal

Metal frontend through `UniXNU/metal2vulkan` and Turnip, forked from [UniXNU/AdrenoMetal](https://github.com/UniXNU/AdrenoMetal) with Xiaomi Pad 7 (`uke`, Adreno 732 / iPadOS 27) additions.

## Translator and runtime

This repository targets the `UniXNU/metal2vulkan` fork (`development` branch, pinned in `UniXNU/scripts/data/gpu-metal-vulkan-inputs.json`).

The five UniXNU runtime and translator changes are maintained directly in `UniXNU/metal2vulkan`:

- Nonpresenting Vulkan instance creation without surface or swapchain requirements for native scanout.
- Deferred native display scheduling after the final driver submission so display fence capture includes the current frame.
- Read-only host-memory buffer imports.
- Zero-copy in-place linear textures (with `VK_EXT_attachment_feedback_loop_layout`) over imported host memory.
- Entry-return floor tail guard across translator shader stages.

## Bridge architecture

Indirect buffer and texture declarations, heap declarations, encoder barriers, concurrent compute and queue enqueueing use the runtime public APIs. Commands retain both Objective-C resource owners and consumer placement leases until real GPU completion. Native IOSurface writes are marked across render attachments, resolves, blits and shader-write bindings; ordinary commands keep upstream scheduling behavior.

AdrenoMetal owns descriptor-index grants, heap and buffer placement leases, bounded completion waits, pooled private storage for memoryless descriptors, and compute-based two-plane YCbCr IOSurface conversion with seed-tracked refresh. Commands retain consumer ownership tokens through GPU retirement. Texture views retain backing leases separately from descriptor indices.

Binary archives and the read-only system cache populate the runtime cache directory, isolated by runtime build identity. Imports preserve the generation lock, byte accounting and version record. A system-cache writer publishes readable files; ordinary applications create no publication worker. Pipeline creation and cache decoding remain runtime operations.

## Uke (iPadOS 27 / Adreno 732) extensions

- **Compositor worker scheduling**: The render server propagates user-interactive QoS and CoreAnimation's adopted Mach scheduling policy to its runtime workers (`nmb_device_open_with_worker_start`), keeping submission, completion and pool retirement in the compositor's scheduling class.
- **Video surface ownership**: NV12/P010 video imports use a weak mapping cache on iPadOS; compositing and asynchronous YCbCr conversions hold independent surface use counts until GPU completion so frame pools recycle cleanly.
- **Uncommitted command buffers**: Releasing an enqueued command buffer without committing drops its runtime queue reservation instead of stalling subsequent submissions.
- **Separate depth and stencil attachments**: Maps distinct 32-bit depth and 8-bit stencil attachments through a shared D32S8 scratch image with per-aspect Load/Store pruning, intra-CB pass continuation, and optional native attachment feedback (`m2v-ds-feedback=1` / `NATIVE_METAL_DS_FEEDBACK=1`).
- **Compressed textures & metallib compatibility**: Restricts unknown or `RenderTarget`-tagged usage on block-compressed (ASTC) textures to sampling/views, handles `options:MTLBlitOptionNone` buffer/texture copies, and accepts metallib containers without an extended-header tag list.

## Validation

Host regression tests cover descriptor-index exhaustion and retirement, completion timeouts, concurrent cache imports, cache ownership checks, heap placement, indirect declarations, texture views, heap retention behind an unsignaled event, worker scheduling policy inheritance (`bridge/render_worker_scheduling_host.cpp`), video surface cache ownership (`tools/test-video-surface-cache.py`, `bridge/NativeMetalSurfaceUse.rs`), and separate depth/stencil paths (`NativeMetalDepthStencil.rs`, `test-adreno-depth-stencil-compare.py`).

End-to-end rendering has been validated on `sheng` (Adreno 740, macOS) and `uke` (Adreno 732, iPadOS 27).
