"""Compile selected Kasa modules to native extensions in an isolated build tree.

This is distribution hardening, not encryption or a guarantee against reverse
engineering. Keep the public source and license unchanged. The Windows build
must test the resulting modules and frozen executable before publishing.
"""
from __future__ import annotations

import importlib.machinery
from pathlib import Path
import shutil
import subprocess
import sys

MODULES = (
    "kasa_sr.speech.assistant_commands",
    "kasa_sr.speech.assistant_actions",
    "kasa_sr.speech.text_cleanup",
    "kasa_sr.speech.ghana_lexicon",
    "kasa_sr.core.math_speech",
    "kasa_sr.core.update_signature",
)
ROOT = Path(__file__).resolve().parents[1]


def stage_release(source: Path, destination: Path) -> None:
    """Copy sources; never alter the working tree or embed build sources in the installer."""
    if destination.exists():
        shutil.rmtree(destination)
    shutil.copytree(source, destination, ignore=shutil.ignore_patterns("__pycache__", "*.pyc"))


def module_path(stage: Path, name: str) -> Path:
    return stage.joinpath(*name.split(".")).with_suffix(".py")


def has_native_module(stage: Path, name: str) -> bool:
    path = module_path(stage, name)
    return any(path.with_name(path.stem + suffix).is_file()
               for suffix in importlib.machinery.EXTENSION_SUFFIXES)


def protect() -> None:
    from Cython.Build import cythonize
    from Cython.Compiler import Options
    from setuptools import Distribution, Extension

    build = ROOT / "build" / "protected"
    stage = ROOT / "build" / "protected-src"
    stage_release(ROOT / "src", stage)
    Options.docstrings = False
    extensions = [Extension(name, [str(module_path(stage, name))]) for name in MODULES]
    modules = cythonize(extensions, build_dir=str(build / "cython"), annotate=False,
                        compiler_directives={"language_level": 3, "annotation_typing": False,
                                             "binding": True, "embedsignature": False})
    dist = Distribution({"name": "kasa-release-protection", "ext_modules": modules})
    cmd = dist.get_command_obj("build_ext")
    cmd.build_lib = str(stage)
    cmd.build_temp = str(build / "objects")
    cmd.ensure_finalized()
    cmd.run()
    for name in MODULES:
        if not has_native_module(stage, name):
            raise RuntimeError("Protected native module missing: " + name)
        module_path(stage, name).unlink()
    # Verify from the stage, not from the original source.
    probe = (
        "import importlib, importlib.machinery, sys; "
        "mods = [importlib.import_module(n) for n in sys.argv[1:]]; "
        "assert all(isinstance(m.__loader__, importlib.machinery.ExtensionFileLoader) for m in mods)"
    )
    subprocess.run([sys.executable, "-I", "-c",
                    "import sys; sys.path.insert(0, sys.argv.pop(1)); " + probe,
                    str(stage), *MODULES], check=True)
    print("Native distribution modules verified.")


if __name__ == "__main__":
    protect()
