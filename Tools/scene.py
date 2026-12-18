"""Run with Blender 5.3 in background mode. Units in the design are pixels."""

from pathlib import Path

import bpy
import numpy as np


ROOT = Path(__file__).resolve().parents[1]
WIDTH, HEIGHT = 682, 1024
MASK = "Pigment coverage"


def painted_material():
    paint = bpy.data.images.load(str(ROOT / "build/paint.png"))
    paint.alpha_mode = "CHANNEL_PACKED"
    paint.pack()
    material = bpy.data.materials.new("Gouache | painted light")
    tree = material.node_tree
    tree.nodes.clear()
    uv = tree.nodes.new("ShaderNodeTexImage")
    uv.image = paint
    uv.interpolation = "Closest"
    uv.location = (-450, 0)
    colour = tree.nodes.new("ShaderNodeEmission")
    colour.location = (-80, 0)
    surface = tree.nodes.new("ShaderNodeOutputMaterial")
    surface.location = (150, 0)
    tree.links.new(uv.outputs["Color"], colour.inputs["Color"])
    tree.links.new(colour.outputs[0], surface.inputs["Surface"])
    aov = tree.nodes.new("ShaderNodeOutputAOV")
    aov.aov_name = MASK
    aov.location = (-80, -200)
    tree.links.new(uv.outputs["Alpha"], aov.inputs["Value"])
    return material


def compositor(scene):
    # Pass the painted coverage separately. This keeps fine ink edges and
    # translucent washes noise-free even at one Cycles sample per texel.
    coverage = bpy.context.view_layer.aovs.add()
    coverage.name, coverage.type = MASK, "VALUE"
    tree = bpy.data.node_groups.new("Ink and shadow", "CompositorNodeTree")
    scene.compositor_effects.new("Silhouette").node_group = tree
    tree.interface.new_socket(name="Image", in_out="OUTPUT", socket_type="NodeSocketColor")
    render = tree.nodes.new("CompositorNodeRLayers")
    render.location = (-320, 0)
    matte = tree.nodes.new("CompositorNodeSetAlpha")
    output = tree.nodes.new("NodeGroupOutput")
    output.location = (260, 0)
    tree.links.new(render.outputs["Image"], matte.inputs["Image"])
    tree.links.new(render.outputs[MASK], matte.inputs["Alpha"])
    tree.links.new(matte.outputs[0], output.inputs["Image"])


def make_mesh(name, cells, depth, paint):
    # Each quad spans two source pixels. Vertices within a part are shared;
    # orthographic UVs stay registered regardless of the sculpted Z profile.
    y, x = np.nonzero(cells)
    stride = WIDTH // 2 + 1
    corners = (y * stride + x)[:, None] + [0, stride, stride + 1, 1]
    indices, faces = np.unique(corners.flatten(), return_inverse=True)
    v, u = np.divmod(indices, stride)
    u, v = u * 2, v * 2
    # At a silhouette, average only cells belonging to this piece. Sampling
    # the adjoining layer would pull rim vertices back into the tree.
    z = np.bincount(faces, np.repeat(depth[cells], 4)) / np.bincount(faces)
    vertices = np.column_stack((u - WIDTH / 2, HEIGHT / 2 - v, z)) / 100
    pivot = vertices.mean(axis=0)
    mesh = bpy.data.meshes.new(name)
    mesh.from_pydata((vertices - pivot).tolist(), [], faces.reshape(-1, 4).tolist())
    uv = np.column_stack((u / WIDTH, 1 - v / HEIGHT))
    mesh.uv_layers.new(name="Front").uv.foreach_set("vector", uv[faces].astype("f").ravel())
    mesh.materials.append(paint)
    mesh.update()
    obj = bpy.data.objects.new(name, mesh)
    obj.location = pivot
    return obj


def build_relief(scene):
    paint = painted_material()
    parts = np.load(ROOT / "build/relief.npz")
    owners, depth = parts["ids"], parts["depth"]
    grid = (HEIGHT // 2, 2, WIDTH // 2, 2)
    tiles = owners.reshape(grid).max(axis=(1, 3))
    visible = owners.reshape(grid) == tiles[:, None, :, None]
    depth = np.where(visible, depth.reshape(grid), 0).max(axis=(1, 3))
    groups = {}
    for index, name in enumerate(parts["names"].tolist()[1:], 1):
        group = name.split(" | ")[0]
        if group not in groups:
            groups[group] = bpy.data.collections.new(group)
            scene.collection.children.link(groups[group])
        groups[group].objects.link(make_mesh(name, tiles == index, depth, paint))


def configure(scene):
    camera = bpy.data.cameras.new("Front elevation")
    camera.type, camera.ortho_scale = "ORTHO", HEIGHT / 100
    scene.camera = bpy.data.objects.new("Portrait", camera)
    scene.collection.objects.link(scene.camera)
    scene.camera.location = (0, 0, 14)
    render = scene.render
    render.engine = "CYCLES"
    render.resolution_x, render.resolution_y = WIDTH, HEIGHT
    render.resolution_percentage = 100
    render.film_transparent = True
    render.image_settings.file_format = "PNG"
    render.image_settings.color_mode = "RGBA"
    render.dither_intensity = 0
    scene.view_settings.view_transform = "Standard"
    scene.cycles.samples = 1
    scene.cycles.use_denoising = False
    scene.cycles.pixel_filter_type = "BOX"
    render.filepath = "//Tree.png"
    for screen in bpy.data.screens:
        for area in screen.areas:
            if area.type == "VIEW_3D":
                space = area.spaces.active
                space.region_3d.view_perspective = "CAMERA"
                space.overlay.show_overlays = False
                space.shading.light = "FLAT"
                space.shading.color_type = "TEXTURE"


if __name__ == "__main__":
    bpy.ops.wm.read_factory_settings(use_empty=True)
    bpy.context.preferences.filepaths.save_version = 0
    scene = bpy.context.scene
    configure(scene)
    compositor(scene)
    build_relief(scene)
    bpy.ops.wm.save_as_mainfile(filepath=str(ROOT / "Art/Xmas.blend"), compress=True)
    bpy.ops.render.render(write_still=True)
