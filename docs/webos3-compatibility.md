# Legacy ARM loader compatibility and webOS 3.7 report

## Observed device result

An LG HU80KS-NA projector, firmware 03.00.11, reporting platform **webOS 3.7.0**
(m16p / M16P_DVB / BOARD_DV_1ST), failed to start the published v0.2.77 package.
After the packaging-only layout repair below, it starts through LG's normal
application launcher. The owner confirmed video playback with picture and sound.

This establishes one working webOS 3.7 configuration, not support for webOS 3.0
or the entire 3.x family. Resolution, HDR, seeking, playback speed, casting,
account features and long-term stability were not systematically tested.
The device has no `com.webos.service.voiceconductor`; voice search is unverified.
The runtime log confirms graphics/text initialization, system-service access,
ACB initialization and a playing video plane. No firmware, system loader or
system certificate store was modified; installation used Developer Mode.

## Why import checks missed the crash

The stock main binary resolves its strong imports against both the 3.4.0 and
3.9.2 firmware inventories. The projector's actual loader also resolves its
linked libraries. But it crashes during relocation, before `main`, so the app's
own crash tracer cannot capture the failure.

LLDB/gdbserver stopped in the loader on a write to `load_base + 0x2b3628`.
That value is exactly the first word of `.ARM.exidx` in the published binary:

```
DT_REL = 0x37b0; DT_RELSZ = 202536; end = 0x34ed8
.ARM.exidx = 0x34ed8 .. 0x47438
DT_JMPREL = 0x47438
first .ARM.exidx pair = 0x002b3628, 0x00000001
```

The old loader processes the gap as more relocations and attempts an ARM PC24
write to a read-only address. The tables' symbols being available cannot detect
this layout incompatibility. Upstream glibc discusses the same LLD ARM exception
table placement in its [disjoint relocation-table fix](https://sourceware.org/pipermail/libc-alpha/2021-November/132541.html).

## Packaging repair

`tools/legacy-arm-relocs.py INPUT OUTPUT` normalizes the **shipped** ARM32 PIE after
stripping, before the existing dependency/package checks. An already-adjacent
layout is left byte-for-byte unchanged. A gap is repaired by copying REL and
JMPREL into adjacent space after the final writable LOAD's zero-filled BSS and
updating their pointers and section offsets. Nonallocated file-tail metadata is
moved beyond the extended segment so it cannot initialize BSS with metadata.

Code, data, symbol and relocation-table contents, existing symbol addresses,
RELRO and stack flags are preserved. The unstripped debug file keeps its original
layout, but its symbol addresses remain applicable. On the tested release the
repaired main binary passes the 3.4.0 import inventory check; the installed binary
matches the locally validated repair. A linker-layout fix would be another way
to avoid the gap; this change is a guarded packaging compatibility step.

## Verification

- `python -m unittest discover -s tools -p test_legacy_arm_relocs.py`: synthetic
  regressions cover adjacency, exact section-content preservation, zero BSS,
  virtual addresses/flags, idempotency and invalid input rejection.
- Real v0.2.77 artifact: adjacency check fails before repair, passes afterward;
  all file-backed section contents except the deliberately updated dynamic
  metadata are byte-identical.
- A repaired copy of the published v0.2.77 package was installed and device-tested.
  This was **not** a new full source cross-build. The new xtask wiring and release
  workflow still need their normal Windows/CI cross-build before release.

Source or package updates should retain this step or an equivalent link-time
layout fix; installing an unmodified affected package restores the startup crash.
