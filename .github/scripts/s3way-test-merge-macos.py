import importlib.util
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch


spec = importlib.util.spec_from_file_location(
    "merge_macos", Path(__file__).with_name("s3way-merge-macos.py")
)
merge_macos = importlib.util.module_from_spec(spec)
spec.loader.exec_module(merge_macos)


class UniversalBundleTests(unittest.TestCase):
    def bundles(self, root):
        arm, intel = root / "arm", root / "intel"
        for bundle in (arm, intel):
            (bundle / "Contents/MacOS").mkdir(parents=True)
            (bundle / "Contents/MacOS/RustDesk").write_bytes(b"\xcf\xfa\xed\xfe")
            (bundle / "Contents/resource").write_bytes(b"same")
            (bundle / "Contents/_CodeSignature").mkdir()
        return arm, intel

    def test_merges_matching_bundles_and_excludes_old_signatures(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            arm, intel = self.bundles(root)
            output = root / "universal"
            with (
                patch.object(merge_macos, "merge_binary") as merge,
                patch.object(merge_macos, "lipo_archs", return_value=list(merge_macos.ARCHS)),
            ):
                merge_macos.merge_bundles(arm, intel, output)
            self.assertEqual(merge.call_count, 1)
            self.assertEqual((output / "Contents/resource").read_bytes(), b"same")
            self.assertFalse((output / "Contents/_CodeSignature").exists())

    def test_rejects_different_resources(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            arm, intel = self.bundles(root)
            (intel / "Contents/resource").write_bytes(b"different")
            with (
                patch.object(merge_macos, "merge_binary"),
                self.assertRaisesRegex(ValueError, "Different non-Mach-O resource"),
            ):
                merge_macos.merge_bundles(arm, intel, root / "universal")


if __name__ == "__main__":
    unittest.main()
