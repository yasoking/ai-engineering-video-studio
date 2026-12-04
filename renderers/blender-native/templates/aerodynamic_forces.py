import bpy, sys, math
from pathlib import Path
from mathutils import Vector
ROOT=Path(__file__).resolve().parents[1]
sys.path[:0]=[str(ROOT/'utils'),str(ROOT/'materials')]
from advanced_materials import create_all_advanced_materials
from background import setup_background
from scientific import create_force_arrow, animate_arrow_growth, animate_arrow_visibility
from effects import setup_glow
bpy.ops.object.select_all(action='SELECT'); bpy.ops.object.delete(use_global=False)
s=bpy.context.scene
s.render.engine='BLENDER_EEVEE_NEXT'; s.eevee.taa_render_samples=32
s.render.resolution_x=1920; s.render.resolution_y=1080; s.render.resolution_percentage=100
s.render.fps=24; s.frame_start=1; s.frame_end=144
s.world=bpy.data.worlds.new('ForceStudio'); s.world.use_nodes=True
s.world.node_tree.nodes.get('Background').inputs[0].default_value=(.18,.22,.28,1)
s.world.node_tree.nodes.get('Background').inputs[1].default_value=.35
# Chord along +X, span along Y, lift along +Z. Flow along +X.
u=[]; l=[]
for i in range(101):
 x=(1-math.cos(math.pi*i/100))/2; m=.02; p=.4
 yc=m/p**2*(2*p*x-x*x) if x<p else m/(1-p)**2*(1-2*p+2*p*x-x*x)
 dy=2*m/p**2*(p-x) if x<p else 2*m/(1-p)**2*(p-x)
 t=.6*(.2969*math.sqrt(x)-.126*x-.3516*x*x+.2843*x**3-.1036*x**4)
 a=math.atan(dy); u.append((x-t*math.sin(a),yc+t*math.cos(a))); l.append((x+t*math.sin(a),yc-t*math.cos(a)))
profile=u+l[-2:0:-1]; n=len(profile)
verts=[((x-.5)*2,y,z*2) for y in [-.18,.18] for x,z in profile]
faces=[tuple(range(n)),tuple(reversed(range(n,2*n)))]+[(i,i+n,(i+1)%n+n,(i+1)%n) for i in range(n)]
mesh=bpy.data.meshes.new('NACA2412'); mesh.from_pydata(verts,[],faces); mesh.update()
wing=bpy.data.objects.new('Airfoil',mesh); s.collection.objects.link(wing)
bpy.context.view_layer.objects.active=wing; wing.select_set(True)
bpy.ops.object.mode_set(mode='EDIT'); bpy.ops.mesh.select_all(action='SELECT'); bpy.ops.mesh.normals_make_consistent(inside=False); bpy.ops.object.mode_set(mode='OBJECT')
mat=create_all_advanced_materials()['anodized_blue']; wing.data.materials.append(mat)
for node in mat.node_tree.nodes:
 if node.type=='BUMP': node.inputs['Strength'].default_value*=.2
 if node.type=='BSDF_PRINCIPLED': node.inputs['Metallic'].default_value=.55
for poly in mesh.polygons: poly.use_smooth=len(poly.vertices)==4
# Camera faces X-Z plane, with a slight view of the extrusion.
bpy.ops.object.camera_add(location=(.0,-7,1.05)); cam=bpy.context.object
cam.rotation_euler=(Vector((0,0,.25))-cam.location).to_track_quat('-Z','Y').to_euler(); cam.data.type='ORTHO'; cam.data.ortho_scale=4.3; s.camera=cam
setup_background('cinematic_dark')
def light(name,pos,power,size,color):
 data=bpy.data.lights.new(name,'AREA'); data.energy=power; data.shape='DISK'; data.size=size; data.color=color
 obj=bpy.data.objects.new(name,data); s.collection.objects.link(obj); obj.location=pos; obj.rotation_euler=(-obj.location).to_track_quat('-Z','Y').to_euler()
light('Key',(-2,-3,4),650,4,(.8,.9,1)); light('Fill',(2,-4,0),400,3,(1,.95,.85)); light('Rim',(0,2,3),500,2,(.5,.75,1))
# Vectors placed on a foreground diagram plane for readability.
for name,direction,length,kind,start,end in [('Lift',(0,0,1),.95,'lift',25,48),('Drag',(1,0,0),.75,'drag',65,88)]:
 a=create_force_arrow(name,origin=(-.5,-.25,.05),direction=direction,length=length,radius=.018,force_type=kind,strength=3)
 animate_arrow_growth(a,start,end); animate_arrow_visibility(a,False,1); animate_arrow_visibility(a,True,start)
setup_glow(threshold=1.2,strength=.35,size=.25)
# Camera-space labels are fixed to the screen; no external fonts needed.
def label(name,body,x,y,size,color,start=1):
 curve=bpy.data.curves.new(name,'FONT'); curve.body=body; curve.size=size; curve.align_x='CENTER'
 obj=bpy.data.objects.new(name,curve); s.collection.objects.link(obj); obj.parent=cam; obj.location=(x,y,-2)
 material=bpy.data.materials.new(name); material.use_nodes=True; nodes=material.node_tree.nodes; nodes.clear(); e=nodes.new('ShaderNodeEmission'); e.inputs['Color'].default_value=(*color,1); o=nodes.new('ShaderNodeOutputMaterial'); material.node_tree.links.new(e.outputs[0],o.inputs['Surface']); curve.materials.append(material)
 if start>1:
  obj.hide_render=True; obj.keyframe_insert(data_path='hide_render',frame=1); obj.hide_render=False; obj.keyframe_insert(data_path='hide_render',frame=start)
label('Title','AERODYNAMIC FORCES',0,1.0,.12,(.8,.9,1))
label('LiftLabel','LIFT',-.25,.66,.11,(0,.65,1),48)
label('DragLabel','DRAG',.55,-.05,.11,(1,.65,.01),88)
label('Caption','Relative airflow: left to right',0,-.82,.085,(.65,.75,.85))
label('Note','SCHEMATIC - NOT TO SCALE',0,-1.02,.055,(.45,.55,.65))
out=Path(__file__).resolve().parents[3].parent/Path(__file__).resolve().parents[3].name/'output'/'scientific-benchmark'; out.mkdir(parents=True,exist_ok=True)
s.frame_set(110); s.render.image_settings.file_format='PNG'; s.render.image_settings.color_mode='RGB'; s.render.filepath=str(out/'aerodynamic_forces.png')
bpy.ops.wm.save_as_mainfile(filepath=str(out/'aerodynamic_forces.blend')); bpy.ops.render.render(write_still=True)
print('SCIENTIFIC_PREVIEW_OK:',(out/'aerodynamic_forces.png').is_file())


