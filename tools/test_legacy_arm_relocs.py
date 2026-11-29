"""Synthetic ARM32 ELF regressions; no TV, network or publisher binary needed."""
import importlib.util
import pathlib
import struct
import sys
sys.dont_write_bytecode = True
import unittest

spec = importlib.util.spec_from_file_location('legacy', pathlib.Path(__file__).with_name('legacy-arm-relocs.py'))
legacy = importlib.util.module_from_spec(spec)
spec.loader.exec_module(legacy)


def fixture():
    r = bytearray(0x680)
    r[:16] = b'\x7fELF\x01\x01\x01' + bytes(9)
    struct.pack_into('<HHIIIIIHHHHHH', r, 16, 3, 40, 1, 0x100, 52, 0x540, 0, 52, 32, 3, 40, 7, 6)
    for i, p in enumerate([
        (1, 0, 0, 0, 0x400, 0x400, 4, 0x1000),
        (1, 0x400, 0x1400, 0x1400, 0x100, 0x180, 6, 0x1000),
        (2, 0x400, 0x1400, 0x1400, 56, 56, 6, 4),
    ]):
        struct.pack_into('<8I', r, 52 + 32*i, *p)
    for i, tag in enumerate([(17, 0x200), (18, 8), (19, 8), (23, 0x240), (2, 8), (20, 17), (0, 0)]):
        struct.pack_into('<II', r, 0x400 + 8*i, *tag)
    struct.pack_into('<II', r, 0x200, 0x1450, 23)
    r[0x208:0x240] = b'E' * 56  # unwind table gap: never relocation data
    struct.pack_into('<II', r, 0x240, 0x1454, 22)
    names = b'\0.rel.dyn\0.ARM.exidx\0.rel.plt\0.dynamic\0.bss\0.shstrtab\0'
    r[0x500:0x500+len(names)] = names
    sections = [
        (0, 0, 0, 0, 0, 0, 0, 0, 0, 0),
        (1, 9, 2, 0x200, 0x200, 8, 0, 0, 4, 8),
        (10, 0x70000001, 2, 0x208, 0x208, 56, 0, 0, 4, 0),
        (21, 9, 2, 0x240, 0x240, 8, 0, 0, 4, 8),
        (30, 6, 3, 0x1400, 0x400, 56, 0, 0, 4, 8),
        (39, 8, 3, 0x1500, 0x500, 0x80, 0, 0, 4, 0),
        (44, 3, 0, 0, 0x500, len(names), 0, 0, 1, 0),
    ]
    for i, section in enumerate(sections):
        struct.pack_into('<10I', r, 0x540+40*i, *section)
    return bytes(r)


def sections(r):
    off = struct.unpack_from('<I', r, 32)[0]
    return [struct.unpack_from('<10I', r, off+40*i) for i in range(7)]


def tags(r):
    return dict(struct.unpack_from('<II', r, o) for o in range(0x400, 0x438, 8))


class LegacyLayoutTests(unittest.TestCase):
    def test_repair_preserves_contents_and_zero_filled_bss(self):
        old = fixture()
        self.assertNotEqual(tags(old)[17]+tags(old)[18], tags(old)[23])
        fixed = legacy.repair(old)
        self.assertEqual(tags(fixed)[17]+tags(fixed)[18], tags(fixed)[23])
        self.assertEqual(fixed[0x500:0x580], bytes(0x80))
        for a, b in zip(sections(old), sections(fixed)):
            if a[1] not in (8, 6):
                self.assertEqual(old[a[4]:a[4]+a[5]], fixed[b[4]:b[4]+b[5]])
            if a[1] != 9:
                self.assertEqual(a[3], b[3])  # original virtual addresses
        self.assertEqual(old[52+24:52+32], fixed[52+24:52+32])  # R segment flags/alignment
        self.assertEqual(old[84+24:84+32], fixed[84+24:84+32])  # RW segment flags/alignment

    def test_already_repaired_is_identical(self):
        once = legacy.repair(fixture())
        self.assertEqual(legacy.repair(once), once)

    def test_rejects_wrong_architecture(self):
        bad = bytearray(fixture())
        struct.pack_into('<H', bad, 18, 62)
        with self.assertRaises(AssertionError):
            legacy.repair(bad)

    def test_rejects_nonwritable_final_segment(self):
        bad = bytearray(fixture())
        struct.pack_into('<I', bad, 84+24, 4)
        with self.assertRaises(AssertionError):
            legacy.repair(bad)


if __name__ == '__main__':
    unittest.main()
