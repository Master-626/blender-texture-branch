"""Blender 4.5 add-on entry point. Install the released add-on ZIP from disk."""
bl_info = {
    "name": "Texture Branch",
    "author": "Texture Branch contributors",
    "version": (0, 1, 0),
    "blender": (4, 5, 0),
    "location": "3D Viewport > Sidebar > Texture Branch",
    "description": "Review texture candidates and write an isolated material branch to a new scene",
    "category": "Material",
    "license": "GPL-3.0-or-later",
}


def register():
    from . import panel
    panel.register()


def unregister():
    from . import panel
    panel.unregister()
