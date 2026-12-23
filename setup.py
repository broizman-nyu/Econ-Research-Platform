"""Include the offline research resources in wheels built from source or sdist."""
from pathlib import Path
from shutil import copyfile

from setuptools import setup
from setuptools.command.build_py import build_py


class ResearchBuild(build_py):
    def run(self):
        super().run()
        destination = Path(self.build_lib) / "econ_research" / "resources"
        for pattern in ("apps/local/*.js", "apps/local/*.html", "apps/local/*.css",
                        "metadata/*.json", "data/samples/*.json"):
            for source in Path(".").glob(pattern):
                target = destination / source
                target.parent.mkdir(parents=True, exist_ok=True)
                copyfile(source, target)


setup(cmdclass={"build_py": ResearchBuild})
