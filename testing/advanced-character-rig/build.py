from build_logic import RigRelease

from sedrix import Project, Version
from sedrix.plugins import blender, forgejo, github

project = Project(__file__)
project.apply(blender.Toolchain, RigRelease, forgejo.Forgejo, github.GitHub)

with project.configure(blender.Extension) as ext:
    ext.id = "Sakura_Rig_GUI_Dev"
    ext.version = Version("4.0.0-beta.2")
    ext.name = "Sakura Character Rig Interface"
    ext.tagline = "Controls and skin tools for SACR R7.5.0 and newer"
    ext.maintainer = "Sakura Sedaia"
    ext.type = blender.ExtensionType.ADD_ON
    ext.website = "https://www.sedaia-designs.org/products/assets/sakura-character-rig"
    ext.tags = ["Rigging", "User Interface"]
    ext.blender_version_min = "5.2.0"
    ext.license = ["SPDX:GPL-3.0-or-later"]
    ext.permissions.network = "Download Minecraft skin data when Online Access is enabled"
    ext.permissions.files = "Store downloaded Minecraft player skin data in extension storage"
    # ext.permissions.clipboard = "Copy and paste bone transforms"

    # Blender builds the package from src/ (`blender --command extension build
    # --source-dir src`), so these patterns are relative to src/. Repository files
    # such as tests, docs, CI, and tooling live outside src/ and are never packaged.
    ext.source_dir = "src"
    ext.build.paths_exclude_pattern = [
        "__pycache__/",  # Python Compiler Cache Files
        ".DS_Store",  # macOS Directory Metadata
        "*.blend[0-9]*",  # Blender backup files, such as lib/SACR.B7.5.0.blend1
        "/*.zip",  # Previously packaged extension archives
    ]

# Blender release that builds the package. It must satisfy blender_version_min
# (and blender_version_max, if set).
with project.configure(blender.Toolchain) as toolchain:
    toolchain.blender = "5.2.2"

# The self-hosted runner's GITHUB_SERVER_URL is the internal http://forgejo:3000,
# and Sedrix only sends the token over https, so publish through the public URL.
with project.configure(forgejo.Forgejo) as forge:
    forge.server_url = "https://git.sedaia-designs.org"

# The rig and the extension keep separate version numbers but ship in one release.
# The rig version names the release (tag r<rig version>). The release is a
# pre-release when either version has a pre-release part. `blend` is attached to
# the release next to the packaged extension; its path is relative to the repository root.
with project.configure(RigRelease) as rig:
    rig.version = Version("7.5.0-rc.5")
    rig.blend = "src/lib/SACR.B7.5.0.blend"
