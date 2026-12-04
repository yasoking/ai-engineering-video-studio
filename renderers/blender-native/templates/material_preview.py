import bpy
import sys
from pathlib import Path
root = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(root / 'materials'))
sys.path.insert(0, str(root / 'utils'))
from advanced_materials import PRESETS, assign_advanced_material
from lighting import setup_studio
from camera import create_camera
from render import configure_render, render_preview, save_project
bpy.ops.object.select_all(action='SELECT')
bpy.ops.object.delete(use_global=False)
configure_render('professional', total_frames=1, samples=32)
for i, name in enumerate(PRESETS):
    x, y = (i % 3 - 1) * 1.5, (0.5 - i // 3) * 1.5
    bpy.ops.mesh.primitive_uv_sphere_add(segments=64, ring_count=32, radius=0.53, location=(x,y,0))
    obj = bpy.context.object
    obj.name = name
    assign_advanced_material(obj, name)
    for p in obj.data.polygons:
        p.use_smooth = True
    bpy.ops.object.text_add(location=(x,y-0.70,0))
    text = bpy.context.object
    text.data.body = name.replace('_',' ').title()
    text.data.align_x = 'CENTER'
    text.data.size = 0.12
    mat = bpy.data.materials.get('PreviewLabel')
    if mat is None:
        mat = bpy.data.materials.new('PreviewLabel'); mat.use_nodes = True
        shader = mat.node_tree.nodes.get('Principled BSDF')
        shader.inputs['Base Color'].default_value = (0.8,0.8,0.8,1)
        shader.inputs['Emission Color'].default_value = (0.8,0.8,0.8,1)
        shader.inputs['Emission Strength'].default_value = 0.7
    text.data.materials.append(mat)
setup_studio('engineering_dark', scale=1.5)
create_camera(position=(0,0,8),target=(0,0,0),ortho_scale=5.8)
# Avoid the singular up direction for a top-down camera.
bpy.context.scene.camera.rotation_euler = (0,0,0)
scene = bpy.context.scene
scene.world.node_tree.nodes.get('Background').inputs['Color'].default_value = (0.008,0.012,0.022,1)
out = Path(__file__).resolve().parents[3].parent / Path(__file__).resolve().parents[3].name / 'output' / 'material-benchmark'
print('MATERIAL_PREVIEW:', render_preview(out / 'advanced_materials.png'))
print('PROJECT:', save_project(out / 'advanced_materials.blend'))


