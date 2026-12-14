from build_logic import Greeting, SampleError

from sedaia_build import Option, Project, Version, lazy, resolve
from sedaia_build.plugins import blender

project = Project(__file__)
project.apply(blender.Extension, blender.Toolchain)

with project.configure(blender.Extension) as ext:
    ext.id = "sample_extension"
    ext.version = Version("1.2.3")
    ext.name = "Sample Extension"
    ext.tagline = "A tiny add-on used to test the build tool"
    ext.maintainer = "Example Maintainer"
    ext.blender_version_min = "4.2.0"
    ext.license = ["SPDX:GPL-3.0-or-later"]
    ext.copyright = ["2026 Example Maintainer"]
    ext.tags = ["Development", "User Interface"]
    ext.source_dir = "src"
    ext.permissions.files = "Read sample data from the extension folder"
    ext.build.paths_exclude_pattern = ["__pycache__/", ".DS_Store", "/*.zip"]

with project.configure(blender.Toolchain) as toolchain:
    toolchain.blender = "5.2.2"

with project.configure(Greeting) as greeting:
    greeting.name = lazy(lambda: "sample extension")


@project.task(description="Say hello", options=[Option("loud", "print in upper case")])
def hello() -> None:
    text = f"hello, {resolve(project.config(Greeting).name)}"
    print(text.upper() if project.option("loud") else text)


@project.task(depends_on=["hello"], description="Bundle the sample extension")
def bundle() -> None:
    print("built")


@project.task(description="Always fails")
def broken() -> None:
    raise SampleError("the sample task failed on purpose")


@project.task(name="no-description")
def undocumented() -> None:
    pass
