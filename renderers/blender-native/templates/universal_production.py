
import bpy, sys, math, json, re
from pathlib import Path
from mathutils import Vector
ROOT=Path(__file__).resolve().parents[1]
sys.path[:0]=[str(ROOT/'utils'),str(ROOT/'materials')]
from materials import assign_material
from lighting import setup_studio
from camera import create_camera, animate_orbit
from render import configure_render, render_sequence
from transparency import configure_transparency
job=json.loads(Path(sys.argv[sys.argv.index('--')+1]).read_text(encoding='utf-8-sig'))
def num(v,lo=-100,hi=100):
    if type(v) not in (int,float) or not math.isfinite(v) or not lo<=v<=hi: raise ValueError('Invalid numeric value')
    return v
def vec(v,n=3,lo=-100,hi=100):
    if not isinstance(v,list) or len(v)!=n: raise ValueError('Invalid vector')
    return [num(x,lo,hi) for x in v]
for k,p in [('productionId',r'video-[0-9]{1,20}'),('sceneId',r'S[0-9]{3,12}'),('assetId',r'[A-Za-z0-9_-]{1,64}')]:
    if not re.fullmatch(p,job[k]): raise ValueError(k)
if job['template']!='universal' or job['transparent'] is not True: raise ValueError('Invalid job')
a=job['animation']; r=job['resolution']; frames=math.ceil(num(a['durationSeconds'],1,60)*r['fps'])
parts=job['geometry']['objects']
if not isinstance(parts,list) or not 1<=len(parts)<=100: raise ValueError('Expected 1â€“100 objects')
bpy.ops.object.select_all(action='SELECT'); bpy.ops.object.delete(use_global=False)
settings=configure_render(job.get('quality','standard'),transparent=True,total_frames=frames,width=r['width'],height=r['height'],fps=r['fps'])
scene=bpy.context.scene
objects=[]; names=set(); total_vertices=0
for p in parts:
    name=p['id']; kind=p['type']; loc=vec(p.get('location',[0,0,0])); rot=vec(p.get('rotationDegrees',[0,0,0]),lo=-3600,hi=3600)
    if not re.fullmatch(r'[A-Za-z0-9_-]{1,64}',name) or name in names: raise ValueError('Invalid or duplicate object ID')
    names.add(name)
    # HYBRID_IMPORT_V1
    if kind=='model':
        from auto_models import resolve
        filename=resolve(p['file'],job)
        if not re.fullmatch(r'[A-Za-z0-9_-]{1,100}\.glb',filename): raise ValueError('Use a local GLB filename')
        library=(ROOT/'model-library').resolve()
        path=(library/filename).resolve()
        if path.parent!=library or not path.is_file() or path.stat().st_size>40*1024*1024: raise ValueError('Missing or oversized GLB')
        import struct
        with path.open('rb') as f:
            magic,version,length=struct.unpack('<4sII',f.read(12))
            size,tag=struct.unpack('<I4s',f.read(8))
            if magic!=b'glTF' or version!=2 or length!=path.stat().st_size or tag!=b'JSON' or size>4*1024*1024: raise ValueError('Invalid GLB')
            manifest=json.loads(f.read(size))
        if any('uri' in item for key in ('buffers','images') for item in manifest.get(key,[])): raise ValueError('External GLB resources forbidden')
        before=set(bpy.data.objects)
        bpy.ops.import_scene.gltf(filepath=str(path))
        imported=list(set(bpy.data.objects)-before)
        meshes=[x for x in imported if x.type=='MESH']
        if not meshes or len(meshes)>100 or sum(len(x.data.vertices) for x in meshes)>150000: raise ValueError('Imported model exceeds geometry budget')
        if any(x.animation_data or x.type not in ('MESH','EMPTY') for x in imported): raise ValueError('Only static mesh models supported')
        bpy.context.view_layer.update()
        for x in meshes:
            matrix=x.matrix_world.copy(); x.parent=None; x.matrix_world=matrix
        bpy.ops.object.select_all(action='DESELECT')
        for x in meshes: x.select_set(True)
        bpy.context.view_layer.objects.active=meshes[0]
        empties=[x for x in imported if x.type=='EMPTY']
        bpy.ops.object.join(); o=bpy.context.object
        bpy.ops.object.transform_apply(location=True,rotation=True,scale=True)
        for x in empties: bpy.data.objects.remove(x,do_unlink=True)
        bpy.ops.object.origin_set(type='ORIGIN_GEOMETRY',center='BOUNDS')
        target=num(p.get('size',1),.001,100)
        extent=max(o.dimensions)
        if extent<=0: raise ValueError('Empty model bounds')
        o.scale=[target/extent]*3
        bpy.ops.object.transform_apply(location=False,rotation=False,scale=True)
    elif kind=='box':
        bpy.ops.mesh.primitive_cube_add(size=1); o=bpy.context.object; o.dimensions=vec(p['dimensions'],lo=.001,hi=100); bpy.ops.object.transform_apply(location=False,rotation=False,scale=True)
    elif kind in ('cylinder','cone'):
        rad=num(p['radius'],.001,100); h=num(p['height'],.001,100)
        if kind=='cylinder': bpy.ops.mesh.primitive_cylinder_add(vertices=48,radius=rad,depth=h)
        else: bpy.ops.mesh.primitive_cone_add(vertices=48,radius1=rad,radius2=num(p.get('topRadius',0),0,100),depth=h)
        o=bpy.context.object
    elif kind=='sphere':
        bpy.ops.mesh.primitive_uv_sphere_add(segments=32,ring_count=16,radius=num(p['radius'],.001,100)); o=bpy.context.object
    elif kind in ('tube','mesh'):
        if kind=='tube':
            R=num(p['radius'],.001,100); q=num(p['innerRadius'],.0001,R*.999); h=num(p['height'],.001,100); n=48
            vs=[(rr*math.cos(2*math.pi*i/n),rr*math.sin(2*math.pi*i/n),z) for z,rr in [(-h/2,R),(h/2,R),(-h/2,q),(h/2,q)] for i in range(n)]
            fs=[]
            for i in range(n):
                j=(i+1)%n; fs.extend([(i,j,n+j,n+i),(2*n+j,2*n+i,3*n+i,3*n+j),(j,i,2*n+i,2*n+j),(n+i,n+j,3*n+j,3*n+i)])
        else:
            vs=[vec(v) for v in p['vertices']]; fs=p['faces']
            if not 3<=len(vs)<=10000 or not 1<=len(fs)<=20000 or any(not isinstance(f,list) or not 3<=len(f)<=64 or any(type(i) is not int or not 0<=i<len(vs) for i in f) for f in fs): raise ValueError('Invalid mesh')
        mesh=bpy.data.meshes.new(name); mesh.from_pydata(vs,[],fs); mesh.validate(); mesh.update(); o=bpy.data.objects.new(name,mesh); scene.collection.objects.link(o)
    else: raise ValueError('Unsupported geometry '+kind)
    total_vertices+=len(o.data.vertices)
    if total_vertices>150000: raise ValueError('Geometry budget exceeded')
    o.name=name; o.location=loc; o.rotation_euler=[math.radians(x) for x in rot]
    if kind!='model' or 'material' in p: assign_material(o,p.get('material','aluminum'))
    if kind in ('cylinder','cone','sphere','tube'):
        for poly in o.data.polygons: poly.use_smooth=(kind=='sphere' or len(poly.vertices)==4 and abs(poly.normal.z)<.9)
    bevel=num(p.get('bevel',.002 if kind=='box' else 0),0,1)
    if bevel:
        mod=o.modifiers.new('Soft edges','BEVEL'); mod.width=bevel; mod.segments=2
        o.modifiers.new('Weighted normals','WEIGHTED_NORMAL')
    objects.append((o,Vector(vec(p.get('explodeOffset',[0,0,0]))),vec(p.get('spinDegrees',[0,0,0]),lo=-3600,hi=3600)))
bpy.context.view_layer.update()
points=[o.matrix_world@Vector(v) for o,_,_ in objects for v in o.bound_box]
center=Vector([(min(v[i] for v in points)+max(v[i] for v in points))/2 for i in range(3)])
rad=max((o.location-center).length+max((o.matrix_world@Vector(v)-o.location).length for v in o.bound_box)+offset.length for o,offset,_ in objects)
rad=max(rad,.05)
for o,offset,spin in objects:
    original=o.location.copy(); rotation=o.rotation_euler.copy()
    keys={'exploded':[(1,0),(round(frames*.15),0),(round(frames*.45),1),(round(frames*.75),1),(frames,0)],'assembly':[(1,1),(frames,0)]}.get(a['type'],[(1,0),(frames,0)])
    for f,t in keys:
        o.location=original+offset*t; o.keyframe_insert(data_path='location',frame=max(1,f))
    if any(spin):
        o.rotation_euler=rotation; o.keyframe_insert(data_path='rotation_euler',frame=1); o.rotation_euler=[rotation[i]+math.radians(spin[i]) for i in range(3)]; o.keyframe_insert(data_path='rotation_euler',frame=frames)
        for fc in o.animation_data.action.fcurves:
            if fc.data_path=='rotation_euler':
                for key in fc.keyframe_points: key.interpolation='LINEAR'
setup_studio('engineering_dark',target=tuple(center),scale=rad,intensity=1.5)
configure_transparency(scene)
cam=create_camera(position=tuple(center+Vector((2,-3,2))*rad),target=tuple(center),ortho_scale=2*rad*1.12/min(1,r['width']/r['height']))
if a.get('cameraOrbit',a['type']=='orbit'): animate_orbit(cam,target=tuple(center),radius=rad*3.5,elevation=32,start_angle=-55,end_angle=-25,start_frame=1,end_frame=frames)
scene.frame_set(1)
out=ROOT.parents[1]/'output'/'native-assets'/job['productionId']/job['sceneId']/job['assetId']
out.mkdir(parents=True,exist_ok=False)
result=render_sequence(out/'frames'); result.update(productionId=job['productionId'],sceneId=job['sceneId'],assetId=job['assetId'],template='universal',quality=job.get('quality','standard'),width=r['width'],height=r['height'],transparent=True,outputDirectory=str(out))
(out/'result.json').write_text(json.dumps(result,indent=2),encoding='utf-8')

