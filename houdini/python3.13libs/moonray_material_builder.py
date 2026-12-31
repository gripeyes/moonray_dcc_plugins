"""MoonRay Solaris material builder helpers."""

import hou
import voptoolutils


MOONRAY_TAB_MASK = (
    "moonray parameter constant rampparm collect null subnet "
    "subnetconnector suboutput subinput genericshader "
    # MaterialX texture nodes that MoonRay renders directly
    "mtlximage mtlxtiledimage mtlxhextiledimage mtlxhextilednormalmap "
    # Attributes on the geometry, such as the masks of MoonRay Weathering
    "mtlxgeompropvalue mtlxUsdPrimvarReader"
)


def _set_if_present(node, parms):
    existing = {parm.name() for parm in node.parms()}
    node.setParms({name: value for name, value in parms.items() if name in existing})


def setup_moonray_material_builder(subnet_node):
    """Configure a plain VOP subnet as a MoonRay-native material builder."""
    subnet_node.setShaderLanguageName("VEX")
    voptoolutils._addMtlSubnetParms(  # pylint: disable=protected-access
        subnet_node, MOONRAY_TAB_MASK, "moonray", "MoonRay Material Builder"
    )

    suboutput = subnet_node.node("suboutput1")
    if suboutput is None:
        suboutput = subnet_node.createNode("suboutput", "suboutput1")
    subinput = subnet_node.node("subinput1")
    if subinput is not None:
        subinput.setName("inputs", unique_name=True)

    surface = subnet_node.createNode("Vop::DW_MOONRAY::DwaBaseMaterial::1", "dwa_base")
    # The default space needs a rest position on the geometry and fails without one.
    # The default flakes are one metre wide, so start with 5 mm flakes instead.
    _set_if_present(surface, {
        "glitter_space": "object",
        "glitter_density": 200.0,
        "glitter_size_A": 0.005,
        "glitter_size_B": 0.005,
    })
    displacement = subnet_node.createNode(
        "Vop::DW_MOONRAY::NormalDisplacement::1", "normal_displacement"
    )
    _set_if_present(displacement, {"height": 0.0, "height_multiplier": 0.0})
    # Match Houdini 22's compact Karma Material Builder topology. Separate
    # subnetconnector outputs are also valid but do not change USD semantics.
    _set_if_present(
        suboutput,
        {"name1": "surface", "label1": "Surface", "name2": "displacement", "label2": "Displacement"},
    )
    suboutput.setInput(0, surface, 0)
    suboutput.setInput(1, displacement, 0)
    subnet_node.setMaterialFlag(True)
    subnet_node.layoutChildren()
    return subnet_node


def setup_moonray_volume_builder(subnet_node):
    """Configure a plain VOP subnet as a material with only a MoonRay volume."""
    subnet_node.setShaderLanguageName("VEX")
    voptoolutils._addMtlSubnetParms(  # pylint: disable=protected-access
        subnet_node, MOONRAY_TAB_MASK, "moonray", "MoonRay Material Builder"
    )
    suboutput = subnet_node.node("suboutput1") or subnet_node.createNode("suboutput", "suboutput1")
    volume = subnet_node.createNode("Vop::DW_MOONRAY::BaseVolume::1", "base_volume")
    _set_if_present(suboutput, {"name1": "volume", "label1": "Volume"})
    suboutput.setInput(0, volume, 0)
    subnet_node.setMaterialFlag(True)
    subnet_node.layoutChildren()
    return volume


def create_moonray_material_builder(kwargs, name="moonraymaterial"):
    """Create the artist-facing MoonRay Material Builder subnet."""
    destination = kwargs.get("node")
    if destination is not None and not hasattr(hou, "ui"):
        subnet_node = destination.createNode("subnet", name)
    else:
        subnet_node = voptoolutils.genericTool(kwargs, "subnet", name)
    return setup_moonray_material_builder(subnet_node)
