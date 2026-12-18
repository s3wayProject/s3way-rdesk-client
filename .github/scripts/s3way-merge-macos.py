"""Create and validate a Universal 2 bundle from matching single-arch builds."""

import filecmp
import os
from pathlib import Path
import plistlib
import shutil
import subprocess
import sys
import tempfile


ARCHS = ("arm64", "x86_64")
SIGNATURE_NAMES = {"_CodeSignature", "CodeResources"}
MACHO_MAGICS = {
    bytes.fromhex(value)
    for value in (
        "feedface", "cefaedfe", "feedfacf", "cffaedfe",
        "cafebabe", "bebafeca", "cafebabf", "bfbafeca",
    )
}
BUILD_METADATA = {
    "BuildMachineOSBuild", "DTPlatformBuild", "DTSDKBuild", "DTXcodeBuild",
}


def bundle_entries(root):
    entries = {}
    for directory, subdirs, files in os.walk(root, followlinks=False):
        base = Path(directory)
        subdirs[:] = [name for name in subdirs if name not in SIGNATURE_NAMES]
        for name in subdirs + files:
            if name not in SIGNATURE_NAMES:
                path = base / name
                entries[path.relative_to(root)] = path
    return entries


def is_macho(path):
    with path.open("rb") as stream:
        return stream.read(4) in MACHO_MAGICS


def lipo_archs(path):
    return subprocess.check_output(
        ["lipo", "-archs", str(path)], text=True
    ).strip().split()


def merge_binary(arm, intel, output, scratch):
    slices = []
    for arch, binary in zip(ARCHS, (arm, intel)):
        archs = lipo_archs(binary)
        if arch not in archs:
            raise ValueError(f"{binary} has no {arch} slice: {archs}")
        if archs == [arch]:
            slices.append(binary)
        else:
            thin = scratch / arch
            subprocess.run(
                ["lipo", str(binary), "-thin", arch, "-output", str(thin)],
                check=True,
            )
            slices.append(thin)

    merged = scratch / "merged"
    subprocess.run(
        ["lipo", "-create", *map(str, slices), "-output", str(merged)],
        check=True,
    )
    if set(lipo_archs(merged)) != set(ARCHS):
        raise ValueError(f"Invalid Universal 2 binary: {output}")
    shutil.copymode(arm, merged)
    os.replace(merged, output)


def same_plist(left, right):
    try:
        with left.open("rb") as stream:
            first = plistlib.load(stream)
        with right.open("rb") as stream:
            second = plistlib.load(stream)
    except (ValueError, plistlib.InvalidFileException):
        return False
    if isinstance(first, dict) and isinstance(second, dict):
        first = {key: value for key, value in first.items() if key not in BUILD_METADATA}
        second = {key: value for key, value in second.items() if key not in BUILD_METADATA}
    return first == second


def arch_swift_module(relative, arch):
    return (
        any(part.endswith(".swiftmodule") for part in relative.parts[:-1])
        and relative.name.startswith(arch + "-")
    )


def merge_bundles(arm, intel, output):
    left = bundle_entries(arm)
    right = bundle_entries(intel)
    if not left or not right:
        raise ValueError("Both application bundles must exist and be non-empty")

    for relative in sorted(left.keys() - right.keys()):
        if not arch_swift_module(relative, "arm64") or not left[relative].is_file():
            raise ValueError(f"Missing from Intel bundle: {relative}")
    for relative in sorted(right.keys() - left.keys()):
        if not arch_swift_module(relative, "x86_64") or not right[relative].is_file():
            raise ValueError(f"Missing from arm64 bundle: {relative}")

    shutil.copytree(
        arm, output, symlinks=True,
        ignore=lambda _directory, names: SIGNATURE_NAMES.intersection(names),
    )
    for relative in sorted(right.keys() - left.keys()):
        target = output / relative
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(right[relative], target)

    binaries = 0
    for relative in sorted(left.keys() & right.keys()):
        first, second = left[relative], right[relative]
        target = output / relative
        if first.is_symlink() or second.is_symlink():
            if not (
                first.is_symlink()
                and second.is_symlink()
                and os.readlink(first) == os.readlink(second)
            ):
                raise ValueError(f"Different symlinks: {relative}")
            continue
        if first.is_dir() and second.is_dir():
            continue
        if not first.is_file() or not second.is_file():
            raise ValueError(f"Different entry types: {relative}")
        arm_macho, intel_macho = is_macho(first), is_macho(second)
        if arm_macho != intel_macho:
            raise ValueError(f"Different Mach-O file types: {relative}")
        if arm_macho:
            with tempfile.TemporaryDirectory(dir=output.parent) as directory:
                merge_binary(first, second, target, Path(directory))
            binaries += 1
        elif not filecmp.cmp(first, second, shallow=False):
            if relative.suffix != ".plist" or not same_plist(first, second):
                raise ValueError(f"Different non-Mach-O resource: {relative}")

    executable = output / "Contents/MacOS/RustDesk"
    if not binaries or set(lipo_archs(executable)) != set(ARCHS):
        raise ValueError("The application executable is not Universal 2")
    print(f"Verified {binaries} Universal 2 Mach-O files in {output}")


if __name__ == "__main__":
    if len(sys.argv) != 4:
        raise SystemExit("Usage: s3way-merge-macos.py ARM_APP INTEL_APP OUTPUT_APP")
    merge_bundles(*(Path(argument) for argument in sys.argv[1:]))
