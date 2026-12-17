"""Project-specific build logic for Advanced-Character-Rig, read by `build.py`.

This package lives at the repository root, outside `src/`, so it is never packaged.
"""

from build_logic.rig_release import RigRelease

__all__ = ["RigRelease"]
