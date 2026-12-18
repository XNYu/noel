"""One bind-space finishing pass for the existing Refined skin and edge groom."""
import numpy as np

from RefinedGroom import VELVET
from RefinedShape import BODY, bell, rings_for
from SkinAudit import coords, read
from SkinGeometry import TURN, face_space, smooth, unit


def _mix(a, b, weight):
    return a + weight[:, None] * (b - a)


def _fields(body, bones, p, old):
    mesh = body.data
    tag = read(mesh.attributes["region"].data, "value", 1).ravel()
    x, y, z = p.T
    u, v, h = face_space(p)
    core = tag < 2
    sleeve = (tag == 2) | (tag == 3)
    # The doubled-back forearms lie directly under the jaw in Basis. Follow
    # their loop parameter instead of projecting the bib onto the wrists.
    k = np.zeros(len(p))
    k[sleeve] = 40
    rings = rings_for(body)
    for ids in rings.values():
        k[ids] = np.arange(len(ids))[:, None] + 1
    upper = sleeve * smooth(12, 3, k)
    neck = core * smooth(.58, .29, x) * smooth(1.33, 1.10, z)
    front = smooth(-.13, -.40, v)
    side = 1 - front * smooth(.54, .31, abs(u))
    wave = np.sin(p @ [19., 8., -24.]) * np.cos(p @ [7., -15., 20.])

    # A single scalloped milk line, not two fills separated by Head/Chest.
    # Rise into the throat, then narrow into a point between the forelegs.
    line = .654 + .106*bell(x, -.375, .32) - .16*smooth(-.34, .17, x)
    line += .069*bell(y, 0, .24) - .061*smooth(.28, .56, abs(y)) + .014*wave
    milk = smooth(line+.116, line-.086, z)
    cream = np.array([1., .797, .508])
    ginger = np.array([1., .388, .075])
    ruff = ginger + milk[:, None]*(cream-ginger)
    # Fade the backs of the forehead markings before they reach the nape.
    color = _mix(old, ginger, (tag == 1)*smooth(.32, .52, v)*smooth(-.66, -.43, x))
    border = .709 + .14*smooth(-.69, -.415, x)
    collar = side * smooth(.20, -.19, x) * smooth(border, border-.096, z)
    bib = 1-.87*smooth(-.37,-.072,x)*smooth(.186,.458,abs(y))
    color = _mix(color, ruff, bib*collar*(core + sleeve*smooth(8, 0, k)))
    # Apricot guard hairs below the first stripe; let its tapered end
    # follow the bend at the shoulder rather than stop at an arm seam.
    outside = smooth(.24, .51, abs(y))
    shoulder = neck*smooth(-.36, -.10, x)*smooth(.82, .63, z) + upper
    arc = -.073 - .04*np.sin(6*y) + .15*smooth(.775, .412, z)
    hook = bell(x, arc+.009*wave, .068) * outside * smooth(.32, .73, z)
    cuff = .41*(1-outside)**2 + .065*bell(x, -.122, .16)
    color = _mix(color, cream, shoulder*cuff)
    color = _mix(color, np.array([.52, .132, .029]), .54*shoulder*hook)

    # Work on the finished muzzle's material coordinates, not the active
    # animation frame. Keep the ink, leather and whiskers themselves intact.
    planes = mesh.shape_keys.key_blocks["Kitten | facial planes"]
    fu, fv, fh = face_space(read(planes.data, "co", 3, np.float32))
    a = abs(fu)
    mask = (tag == 1)*smooth(-.23, -.435, fv)
    lid = .012 + .043*np.sin(np.pi*np.clip((a-.132)/.258, 0, 1)) + .014*(a-.132)/.258
    warmth = mask * bell(a, .261, .146) * bell(fh, lid-.027, .042)
    color = _mix(color, np.array([.86, .257, .132]), .23*warmth)
    for cx, cz in ((.123, -.155), (.185, -.135), (.170, -.193)):
        dot = mask * bell(a, cx, .015) * bell(fh, cz, .015)
        color = _mix(color, np.array([.395, .129, .044]), .50*dot)

    # Comb the already short, pink-facing pinna roots into pale wisps.
    center = .436 + .133*(h-.215)/.51
    ear = (tag == 1)*smooth(.36, .42, h)*smooth(.62, .48, h)
    ear *= smooth(.012, -.042, v)*smooth(.154, .067, abs(abs(u)-center))
    color = _mix(color, cream, ear*(.15+.10*np.cos(103*u+8*h)))

    # Carry an outward fan under each eye round the jaw, then sweep it
    # back through the neck. Reduce lateral push behind the widest cheek:
    # projecting an outward vector there would turn it back toward the nose.
    lateral = np.array([np.sin(TURN), -np.cos(TURN), 0.])
    back = np.array([np.cos(TURN), np.sin(TURN), 0.])
    fan = np.tanh(9*u)[:, None]*lateral + .49*back
    fan[:, 2] = -.29 - .31*smooth(.016, -.227, h)
    guide = np.column_stack((1+.09*wave, .20*y, -.37-.48*smooth(-.71, -.15, x)))
    guide = _mix(guide, fan, smooth(.036, -.365, v))
    # Follow the real blade axis to the socket, then curve toward the
    # elbow and into the same longitudinal tracks as the lower forearm.
    for side_name, ids in rings.items():
        blade = bones["Scapula"+side_name]
        arm = bones["UpperArm"+side_name]
        sign = np.sign(blade.tail_local.y)
        socket = np.array(blade.tail_local)
        rail = np.array(blade.tail_local - blade.head_local)
        down = np.array(arm.tail_local - arm.head_local)
        turn = smooth(socket[2]+.26, socket[2]-.12, z)
        ridge = socket[0] + (z-socket[2])*((1-turn)*rail[0]/rail[2] + turn*down[0]/down[2])
        blade_weight = bell(x, ridge, .346)*smooth(.08, .42, sign*y)*smooth(1.38, 1.08, z)
        path = (1-turn[:, None])*unit(rail) + turn[:, None]*unit(down)
        guide = _mix(guide, path, blade_weight)
        guide[ids] = unit(np.gradient(p[ids], axis=0))
    tufts = (.048*wave - 2*(u-np.sign(u)*center))[:, None]*lateral
    tufts[:, 2] = 1.
    guide = _mix(guide, tufts, ear)
    # Diffuse only over connected edges, including the original arm rims.
    edges = read(mesh.edges, "vertices", 2)
    i, j = np.vstack((edges, edges[:, ::-1])).T
    degree = np.bincount(i)
    for _ in range(4):
        mean = np.column_stack([np.bincount(i, c)/degree for c in guide[j].T])
        guide = .43*guide + .57*mean
        fade = np.maximum(upper, neck*smooth(-.49, -.245, x)*smooth(.82, .59, z))
        dye = np.column_stack([np.bincount(i, c)/degree for c in color[j].T])
        color = _mix(color, dye, .68*fade)
    strength = neck*np.maximum(smooth(.356, .093, h), smooth(.06, .39, v))
    strength *= 1 - front*smooth(.425, .245, abs(u))*smooth(-.235, -.053, h)
    return color, unit(guide), np.maximum(strength+upper, ear)


def _shade(mesh):
    # Keep both existing emission graphs and their shared pelt-light model.
    # The skin alone has contact AO; a shorter, lighter wash shows through
    # the pile without drawing a dark outline round the base of every tuft.
    for node in mesh.materials[0].node_tree.nodes:
        if node.type == "VALTORGB":
            node.color_ramp.elements[0].color = (.476, .351, .287, 1.)
        elif node.type == "AMBIENT_OCCLUSION":
            node.inputs["Distance"].default_value = .125
        elif node.type == "MIX_RGB" and node.blend_type == "MULTIPLY":
            node.inputs[0].default_value = .21
        elif node.type == "VECT_MATH" and node.operation == "SCALE":
            node.inputs[0].default_value = (.566, .359, .159)


def finish(scene):
    """Apply once to a fresh Refined scene, after sculpting, before saving."""
    body = scene.objects[BODY]
    mesh = body.data
    coat = scene.objects[VELVET].data
    p = coords(mesh)
    paint = mesh.color_attributes["Marmalade"].data
    hair = coat.color_attributes["Pigment"].data
    rgba = read(paint, "color", 4, np.float32)
    old = rgba[:, :3].astype(float)
    color, guide, weight = _fields(body, scene.objects["Feline"].data.bones, p, old)

    def field(name, dtype=np.float32):
        return read(coat.attributes[name].data, "value", 1, dtype).reshape(-1, 4)

    a, b, c = (field(name, np.int32)[:, 0] for name in ("Anchor", "Edge", "Wing"))
    f = field("Along")[:, 0].astype(float)

    def root(data):
        return _mix(data[a], data[b], f)

    # Reconstruct the hand-scattered brush in its original edge chart.
    # Project back into that same chart so the live GN transport still
    # follows every corrective and pose. Never alter sweep, width or loft.
    e, g = p[b]-p[a], p[c]-p[a]
    cross = np.cross(e, g)
    area = np.linalg.norm(cross, axis=1)
    normal = cross/area[:, None]
    target = root(guide)
    target -= normal * (normal*target).sum(axis=1, keepdims=True)
    w = root(weight[:, None]).ravel()
    pull = .81*w*smooth(.04, .38, np.linalg.norm(target, axis=1))
    target = unit(target)
    for name, proj in (("Comb U", np.cross(target, g)), ("Comb V", np.cross(e, target))):
        coeff = (proj*normal).sum(axis=1)/area
        values = field(name)
        values += pull[:, None]*(coeff[:, None]-values)
        coat.attributes[name].data.foreach_set("value", values.ravel())

    # Transfer the exact edge dye, retaining the original per-lock value
    # variation and light tips. Ease the dark root into the new undercoat.
    pigment = read(hair, "color", 4, np.float32).reshape(-1, 4, 4)
    base = root(color)
    pigment[:, :, :3] *= (base/root(old))[:, None, :]
    pigment[:, 0, :3] = _mix(pigment[:, 0, :3], base, .86*w)
    rgba[:, :3] = color
    paint.foreach_set("color", rgba.ravel())
    hair.foreach_set("color", pigment.ravel())
    for data in (mesh, coat):
        _shade(data)
        data.update()
