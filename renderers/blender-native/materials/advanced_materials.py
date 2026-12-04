import bpy

PRESETS = {
    'brushed_aluminum': ((0.48, 0.53, 0.59), 1.0, 0.30, 'brushed'),
    'machined_steel': ((0.22, 0.25, 0.29), 1.0, 0.28, 'brushed'),
    'anodized_blue': ((0.025, 0.12, 0.30), 0.85, 0.32, 'brushed'),
    'carbon_fiber': ((0.025, 0.029, 0.035), 0.15, 0.32, 'weave'),
    'brass_alloy': ((0.60, 0.35, 0.09), 1.0, 0.30, 'brushed'),
    'engineering_polymer': ((0.045, 0.052, 0.065), 0.0, 0.48, 'grain'),
}

def get_advanced_material(name):
    if name not in PRESETS:
        raise ValueError(f'Unknown advanced material: {name}')
    key = 'Advanced_' + name
    existing = bpy.data.materials.get(key)
    if existing is not None:
        return existing
    color, metallic, roughness, style = PRESETS[name]
    mat = bpy.data.materials.new(key)
    mat.use_nodes = True
    mat.diffuse_color = (*color, 1)
    nodes, links = mat.node_tree.nodes, mat.node_tree.links
    bsdf = nodes.get('Principled BSDF')
    bsdf.location = (620, 80)
    nodes.get('Material Output').location = (940, 80)
    bsdf.inputs['Metallic'].default_value = metallic
    tex = nodes.new('ShaderNodeTexCoord'); tex.location = (-1000, 100)
    mapping = nodes.new('ShaderNodeVectorMath'); mapping.operation = 'MULTIPLY'; mapping.location = (-780, 100)
    mapping.inputs[1].default_value = (5, 180, 180) if style == 'brushed' else (65, 65, 65)
    links.new(tex.outputs['Object'], mapping.inputs[0])
    noise = nodes.new('ShaderNodeTexNoise'); noise.location = (-550, 100)
    noise.inputs['Scale'].default_value = 1 if style == 'brushed' else 2
    noise.inputs['Detail'].default_value = 2
    links.new(mapping.outputs['Vector'], noise.inputs['Vector'])
    signal = noise.outputs['Fac']
    if style == 'weave':
        checker = nodes.new('ShaderNodeTexChecker'); checker.location = (-550, -230)
        checker.inputs['Scale'].default_value = 1
        links.new(mapping.outputs['Vector'], checker.inputs['Vector'])
        mix = nodes.new('ShaderNodeMath'); mix.operation = 'MULTIPLY_ADD'; mix.location = (-300, -160)
        links.new(checker.outputs['Fac'], mix.inputs[0]); mix.inputs[1].default_value = 0.65
        grain = nodes.new('ShaderNodeMath'); grain.operation = 'MULTIPLY'; grain.inputs[1].default_value = 0.35
        grain.location = (-550, -470); links.new(signal, grain.inputs[0]); links.new(grain.outputs[0], mix.inputs[2])
        signal = mix.outputs[0]
    ramp = nodes.new('ShaderNodeValToRGB'); ramp.location = (-40, 230)
    ramp.color_ramp.elements[0].color = (*(v * 0.72 for v in color), 1)
    ramp.color_ramp.elements[1].color = (*(min(1, v * 1.18) for v in color), 1)
    links.new(signal, ramp.inputs['Fac']); links.new(ramp.outputs['Color'], bsdf.inputs['Base Color'])
    remap = nodes.new('ShaderNodeMapRange'); remap.location = (-40, -30)
    remap.inputs['To Min'].default_value = max(0.05, roughness - 0.09)
    remap.inputs['To Max'].default_value = min(1, roughness + 0.12)
    links.new(signal, remap.inputs['Value']); links.new(remap.outputs['Result'], bsdf.inputs['Roughness'])
    bump = nodes.new('ShaderNodeBump'); bump.location = (330, -220)
    bump.inputs['Strength'].default_value = 0.15 if style == 'brushed' else 0.22
    bump.inputs['Distance'].default_value = 0.00015 if style == 'brushed' else 0.00025
    links.new(signal, bump.inputs['Height']); links.new(bump.outputs['Normal'], bsdf.inputs['Normal'])
    return mat

def assign_advanced_material(obj, name):
    if not hasattr(obj.data, 'materials'):
        raise TypeError('Object does not support materials')
    mat = get_advanced_material(name)
    obj.data.materials.clear()
    obj.data.materials.append(mat)
    return mat

def create_all_advanced_materials():
    return {name: get_advanced_material(name) for name in PRESETS}
