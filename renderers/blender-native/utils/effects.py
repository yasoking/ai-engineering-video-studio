
import bpy


def setup_glow(
    threshold=1.2,
    strength=0.35,
    size=0.25,
):
    scene = bpy.context.scene
    scene.use_nodes = True

    tree = scene.node_tree
    nodes = tree.nodes
    links = tree.links

    nodes.clear()

    render = nodes.new(
        "CompositorNodeRLayers"
    )
    render.location = (-300, 0)

    glare = nodes.new(
        "CompositorNodeGlare"
    )

    glare.name = "ScientificGlow"
    glare.label = "Scientific Glow"
    glare.glare_type = "FOG_GLOW"
    glare.quality = "HIGH"
    glare.location = (0, 0)

    settings = {
        "Threshold": threshold,
        "Strength": strength,
        "Size": size,
    }

    for name, value in settings.items():
        socket = glare.inputs.get(name)

        if socket is None:
            raise RuntimeError(
                f"Missing glare input: {name}"
            )

        socket.default_value = value

    output = nodes.new(
        "CompositorNodeComposite"
    )
    output.location = (300, 0)

    links.new(
        render.outputs["Image"],
        glare.inputs["Image"],
    )

    links.new(
        glare.outputs["Image"],
        output.inputs["Image"],
    )

    return glare
