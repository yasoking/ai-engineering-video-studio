import bpy, sys, math, json
from pathlib import Path
from mathutils import Vector
ROOT=Path(__file__).resolve().parents[1]
sys.path[:0]=[str(ROOT/'utils'),str(ROOT/'materials')]
from materials import assign_material
from lighting import setup_studio
from camera import create_camera, animate_orbit
from geometry import naca4_profile, create_mesh, create_box, add_bevel
from animation import animate_explode, animate_translation
from render import configure_render, render_preview, render_sequence, save_project

OUT=Path(__file__).resolve().parents[3].parent/Path(__file__).resolve().parents[3].name/'output'/'professional-benchmark'
OUT.mkdir(parents=True,exist_ok=True)
SPAN=2.; ROOT_CHORD=.4; TIP_CHORD=.25; SAMPLES=80
upper,lower=naca4_profile('2412',SAMPLES)

def transform(x,z,y):
    f=abs(y)/(SPAN/2); c=ROOT_CHORD+(TIP_CHORD-ROOT_CHORD)*f
    a=math.radians(-2*f); x=x*c-.25*c; z=z*c
    return (x*math.cos(a)+z*math.sin(a)+.25*c+abs(y)*math.tan(math.radians(10)),y,-x*math.sin(a)+z*math.cos(a)+abs(y)*math.tan(math.radians(5)))

def skin(name,profile,reverse=False):
    ys=[-1+i/20 for i in range(41)]; n=len(profile)
    verts=[transform(x,z,y) for y in ys for x,z in profile]
    faces=[]
    for i in range(len(ys)-1):
        for j in range(n-1):
            a=i*n+j; face=(a,a+n,a+n+1,a+1)
            faces.append(face[::-1] if reverse else face)
    o=create_mesh(name,verts,faces)
    mod=o.modifiers.new('Skin thickness','SOLIDIFY'); mod.thickness=.0015; mod.offset=-1
    for p in o.data.polygons:p.use_smooth=True
    assign_material(o,'anodized_blue'); return o

def rib(y,i):
    # Closed airfoil perimeter, extruded into a thin plate.
    profile=upper+lower[-2:0:-1]; n=len(profile)
    verts=[transform(x,z,y+d) for d in (-.0015,.0015) for x,z in profile]
    # Use constant section at y, including at the tips.
    verts=[(transform(x,z,y)[0],y+d,transform(x,z,y)[2]) for d in (-.0015,.0015) for x,z in profile]
    faces=[tuple(range(n)),tuple(reversed(range(n,2*n)))]+[(j,j+n,(j+1)%n+n,(j+1)%n) for j in range(n)]
    o=create_mesh(f'Rib_{i:02}',verts,faces)
    # Recalculate normals before boolean operations.
    import bmesh
    bm=bmesh.new(); bm.from_mesh(o.data); bmesh.ops.recalc_face_normals(bm,faces=list(bm.faces)); bm.to_mesh(o.data); bm.free()
    for x,z,r in [(.40,.018,.023),(.65,.015,.014)]:
        pos=transform(x,z,y); c=ROOT_CHORD+(TIP_CHORD-ROOT_CHORD)*abs(y)
        bpy.ops.mesh.primitive_cylinder_add(vertices=48,radius=r*c,depth=.025,location=pos,rotation=(math.pi/2,0,0))
        cutter=bpy.context.object
        mod=o.modifiers.new('Lightening hole','BOOLEAN'); mod.operation='DIFFERENCE'; mod.solver='EXACT'; mod.object=cutter
        bpy.context.view_layer.objects.active=o; bpy.ops.object.modifier_apply(modifier=mod.name)
        bpy.data.objects.remove(cutter,do_unlink=True)
    assign_material(o,'aluminum'); add_bevel(o,.00035,2); return o

def spar(name,x,z,height,width):
    ys=[-1,0,1]; verts=[]
    for y in ys:
        for dx,dz in [(-width/2,-height/2),(width/2,-height/2),(width/2,height/2),(-width/2,height/2)]:
            verts.append(transform(x+dx,z+dz,y))
    faces=[(3,2,1,0),(8,9,10,11)]
    for i in range(2):
        for j in range(4):faces.append((4*i+j,4*i+(j+1)%4,4*(i+1)+(j+1)%4,4*(i+1)+j))
    o=create_mesh(name,verts,faces)
    import bmesh
    bm=bmesh.new(); bm.from_mesh(o.data); bmesh.ops.recalc_face_normals(bm,faces=list(bm.faces)); bm.to_mesh(o.data); bm.free()
    assign_material(o,'gold_alloy'); add_bevel(o,.0005,2); return o

bpy.ops.object.select_all(action='SELECT'); bpy.ops.object.delete(use_global=False)
configure_render('standard',transparent=False,total_frames=144)
# Upper surface normal points upward; lower surface downward.
u=skin('Upper_skin',upper,True); l=skin('Lower_skin',lower,False)
for i in range(11):rib(-.98+i*.196,i)
spar('Main_spar',.28,.015,.065,.035); spar('Rear_spar',.72,.012,.035,.025)
floor=create_box('Studio_floor',(200,200,.02),(0,0,-.52)); assign_material(floor,'studio_floor')
setup_studio('engineering_dark',target=(.25,0,0),scale=.7,intensity=1.0)
camera=create_camera(target=(.25,0,0),ortho_scale=2.65)
animate_orbit(camera,target=(.25,0,0),radius=3.5,elevation=28,start_angle=-38,end_angle=-12,start_frame=1,end_frame=144)
for o,offset in [(u,(0,0,.30)),(l,(0,0,-.25))]:
    original=animate_explode(o,offset,25,60)
    exploded=Vector(original)+Vector(offset)
    animate_translation(o,exploded,exploded,60,108)
    animate_translation(o,exploded,original,108,144)
scene = bpy.context.scene

# Improved preview quality
scene.eevee.taa_render_samples = 32

# Darker studio background
floor_mat = floor.active_material
floor_bsdf = floor_mat.node_tree.nodes.get("Principled BSDF")
floor_bsdf.inputs["Base Color"].default_value = (
    0.003, 0.006, 0.012, 1.0
)
floor_bsdf.inputs["Roughness"].default_value = 1.0

# Improve internal rib visibility
for obj in scene.objects:
    if obj.name.startswith("Rib_"):
        mat = obj.active_material
        bsdf = mat.node_tree.nodes.get("Principled BSDF")
        bsdf.inputs["Base Color"].default_value = (
            0.65, 0.70, 0.76, 1.0
        )
        bsdf.inputs["Metallic"].default_value = 0.65
        bsdf.inputs["Roughness"].default_value = 0.38

# Improve blue skin finish
skin_mat = u.active_material
skin_bsdf = skin_mat.node_tree.nodes.get("Principled BSDF")
skin_bsdf.inputs["Metallic"].default_value = 0.70
skin_bsdf.inputs["Roughness"].default_value = 0.36

# Reduce excessive overhead illumination
bpy.data.objects["Studio_Top"].data.energy *= 0.65

# Additional frontal lighting for internal components
from lighting import create_area_light

create_area_light(
    name="Studio_Internal_Fill",
    position=(2.5, -1.5, 1.2),
    power=180,
    color=(0.90, 0.95, 1.0),
    size=2.5,
    target=(0.25, 0, 0),
)

scene.frame_set(80)

save_project(OUT/'wing_professional.blend')
print('PREVIEW_RESULT:',json.dumps(render_preview(OUT/'wing_professional.png',80)),flush=True)
if '--animate' in sys.argv:
    print('ANIMATION_RESULT:',json.dumps(render_sequence(OUT/'frames')),flush=True)


