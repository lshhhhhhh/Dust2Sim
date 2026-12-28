"""Build the CS2Sim referee as CPython extension modules with a C++17 backend."""
import json
import os
from pathlib import Path

from Cython.Build import cythonize
import pybind11
from setuptools import Extension, setup
from setuptools.command.build_ext import build_ext


class BuildEngine(build_ext):
    def finalize_options(self):
        super().finalize_options()
        if self.parallel is None:
            self.parallel = min(4, os.cpu_count() or 1)


version = json.loads(Path("release.json").read_bytes())["version"]
flags = (["/std:c++17", "/fp:strict", "/bigobj", "/utf-8", "/GL-"] if os.name == "nt"
         else ["-std=c++17", "-fno-fast-math", "-ffp-contract=off", "-g0"])

rules = [
    Extension(path.stem, [path.as_posix()], language="c++", extra_compile_args=flags,
              include_dirs=["cpp"], depends=["cpp/mechanics.hpp"] + (["cpp/aim_fit.pxi"] if path.stem == "aim_ray" else []) + (["cpp/smoke_volume.hpp"] if path.stem == "cover" else []))
    for path in sorted(Path("cpp/rules").glob("*.pyx"))
]
kernels = Extension(
    "_dust2sim_physics", ["cpp/physics.cpp"], language="c++",
    include_dirs=[pybind11.get_include()], extra_compile_args=flags,
    define_macros=[("DUST2SIM_VERSION", f'"{version}"')],
    depends=["release.json", *[p.as_posix() for p in Path("cpp").glob("*.hpp")]],
)
setup(
    name="dust2sim-engine", version=version,
    packages=[], py_modules=[], python_requires=">=3.12",
    install_requires=Path("requirements.txt").read_text(encoding="utf8").splitlines(),
    ext_modules=[kernels, *cythonize(
        rules, build_dir="build/cython", include_path=["cpp"], compiler_directives={
            "language_level": 3, "annotation_typing": False, "infer_types": False,
            "binding": True, "embedsignature": True,
        },
    )],
    cmdclass={"build_ext": BuildEngine},
)
