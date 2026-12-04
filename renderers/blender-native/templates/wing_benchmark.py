import bpy, math, time, os
from pathlib import Path
from mathutils import Vector
out = Path(__file__).resolve().parents[3] / 'output' / 'native-benchmark'
out.mkdir(parents=True, exist_ok=True)
bpy.ops.wm.read_factory_settings(use_empty=True)
s = bpy.context.scene
s.render.engine = 'BLENDER_EEVEE_NEXT'
s.render.resolution_x = 1280
s.render.resolution_y = 720
s.render.resolution_percentage = 100
s.render.fps = 24
s.eevee.taa_render_samples = 16
s.eevee.use_raytracing = False
s.render.image_settings.file_format = 'PNG'
s.world = bpy.data.worlds.new('Studio')
s.world.use_nodes = True
s.world.node_tree.nodes.get('Background').inputs[0].default_value = (.12,.17,.25,1)
s.world.node_tree.nodes.get('Background').inputs[1].default_value = .35

def mat(name, color, metal, rough):
    m=bpy.data.materials.new(name); m.use_nodes=True
    p=m.node_tree.nodes.get('Principled BSDF'); p.inputs['Base Color'].default_value=(*color,1); p.inputs['Metallic'].default_value=metal; p.inputs['Roughness'].default_value=rough
    return m
skin=mat('Blue anodized aluminum',(.035,.22,.42),.65,.29)
rib=mat('Brushed aluminum',(.58,.65,.72),.72,.32)
spar=mat('Gold structural spars',(.65,.32,.07),.6,.3)
floor=mat('Studio floor',(.025,.045,.075),.05,.55)
# Full NACA 2412 profile, closed trailing edge; chord runs along X, span along Y.
def profile(y):
    c=.4-.15*abs(y); sweep=.1763*abs(y); z0=.0875*abs(y)
    pts=[]
    for sign,indices in [(1,range(41)),(-1,range(39,0,-1))]:
        for i in indices:
            x=(1-math.cos(math.pi*i/40))/2
            yc=.02/.4**2*(.8*x-x*x) if x<.4 else .02/.6**2*(.2+.8*x-x*x)
            slope=2*.02/.4**2*(.4-x) if x<.4 else 2*.02/.6**2*(.4-x)
            yt=.6*(.2969*math.sqrt(x)-.126*x-.3516*x*x+.2843*x**3-.1036*x**4)
            a=math.atan(slope)
            pts.append((sweep+c*(x-sign*yt*math.sin(a)),y,z0+c*(yc+sign*yt*math.cos(a))))
    return pts

def shell(name, ys, material, thickness, upper=False):
    rings=[profile(y) for y in ys]
    if upper: rings=[r[:41] for r in rings]
    n=len(rings[0]); verts=sum(rings,[]); faces=[]
    for j in range(len(ys)-1):
        for i in range(n-1 if upper else n):
            k=(i+1)%n; faces.append((j*n+i,j*n+k,(j+1)*n+k,(j+1)*n+i))
    if not upper: faces.extend([tuple(reversed(range(n))),tuple(range((len(ys)-1)*n,len(ys)*n))])
    mesh=bpy.data.meshes.new(name); mesh.from_pydata(verts,[],faces); mesh.update(); obj=bpy.data.objects.new(name,mesh); s.collection.objects.link(obj); obj.data.materials.append(material)
    if upper:
        mod=obj.modifiers.new('Skin thickness','SOLIDIFY'); mod.thickness=thickness
        for p in mesh.polygons:p.use_smooth=True
    return obj
cover=shell('Upper wing skin',[-1+i*.05 for i in range(41)],skin,.002,True)
for i in range(11):
    y=-.95+i*.19; shell(f'Rib {i+1:02}',[y-.003,y+.003],rib,0)

def beam(a,b,r,name):
    d=Vector(b)-Vector(a); bpy.ops.mesh.primitive_cylinder_add(vertices=24,radius=r,depth=d.length,location=(Vector(a)+Vector(b))/2); o=bpy.context.object; o.name=name; o.rotation_euler=d.to_track_quat('Z','Y').to_euler(); o.data.materials.append(spar)
    for p in o.data.polygons:p.use_smooth=True
for frac,r in [(.28,.012),(.62,.007)]:
    for sign in [-1,1]: beam((.4*frac,0,.012),(.1763+.25*frac,sign,.097),r,'Spar')
bpy.ops.mesh.primitive_plane_add(size=200,location=(0,0,-.22)); bpy.context.object.data.materials.append(floor)
def aim(o,target): o.rotation_euler=(Vector(target)-o.location).to_track_quat('-Z','Y').to_euler()
def light(name,loc,power,size,color):
    data=bpy.data.lights.new(name,'AREA'); data.energy=power; data.shape='DISK'; data.size=size; data.color=color; o=bpy.data.objects.new(name,data); s.collection.objects.link(o); o.location=loc; aim(o,(.2,0,.1))
light('Key',(-1,-2,3),350,2,(.8,.9,1)); light('Fill',(2,1,2),220,2,(1,.8,.6)); light('Rim',(-1,2,1.5),400,1.5,(.5,.75,1))
data=bpy.data.cameras.new('Camera'); cam=bpy.data.objects.new('Camera',data); s.collection.objects.link(cam); s.camera=cam; data.type='ORTHO'; data.ortho_scale=2.8
s.frame_start=1; s.frame_end=72
for f,z,loc in [(1,0,(2.8,-2.8,2.1)),(36,.32,(3,-2.2,2.3)),(72,.42,(3.2,-1.8,2.5))]:
    cover.location.z=z; cover.keyframe_insert(data_path='location',frame=f); cam.location=loc; aim(cam,(.2,0,.13)); cam.keyframe_insert(data_path='location',frame=f); cam.keyframe_insert(data_path='rotation_euler',frame=f)
s.frame_set(48)
bpy.ops.wm.save_as_mainfile(filepath=str(out/'wing_benchmark.blend'))
t=time.perf_counter(); s.render.filepath=str(out/'wing_preview.png'); bpy.ops.render.render(write_still=True); print('PREVIEW_SECONDS',round(time.perf_counter()-t,3),flush=True)
times=[]
for f in range(37,49):
    s.frame_set(f); t=time.perf_counter(); bpy.ops.render.render(); times.append(time.perf_counter()-t)
print('BENCHMARK_AVERAGE_SECONDS',round(sum(times)/len(times),3), 'MIN',round(min(times),3),'MAX',round(max(times),3),flush=True)




