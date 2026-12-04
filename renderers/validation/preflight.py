from diagram_quality import validate_diagram
"""Static preflight for schema-validated production v2.0."""
import math
import re
from arabic_quality import analyze_arabic_narration
from visual_quality import analyze_visual_coverage
ALLOWED_COLORS = {
    "white", "blue", "green",
    "orange", "yellow", "red"
}

def validate_number(value, name):

    if type(value) not in (int, float):
        raise ValueError(f"{name} must be numeric")

    if abs(value) > 1_000_000_000:
        raise ValueError(f"{name} exceeds numeric limits")

    if not math.isfinite(value):
        raise ValueError(f"{name} must be finite")

    return value

def validate_text(value, name, max_length=100):

    if not isinstance(value, str):
        raise ValueError(f"{name} must be text")

    if len(value) > max_length:
        raise ValueError(f"{name} is too long")

def validate_color(value, name):

    if not isinstance(value, str):
        raise ValueError(f"Invalid {name}")

    if value not in ALLOWED_COLORS:
        raise ValueError(f"Invalid {name}")

def validate_range(value, name):

    if not isinstance(value, list) or len(value) != 3:
        raise ValueError(
            f"{name} must contain minimum, maximum and step"
        )

    minimum, maximum, step = [
        validate_number(v, name)
        for v in value
    ]

    if maximum <= minimum:
        raise ValueError(f"Invalid {name} bounds")

    if step <= 0:
        raise ValueError(f"{name} step must be positive")

    span = maximum - minimum

    if step < span / 40:
        raise ValueError(f"{name} has too many intervals")

    if step > span:
        raise ValueError(f"{name} step is too large")

    return minimum, maximum

def validate_graph(data):

    graph = data.get("graph")

    if not isinstance(graph, dict):
        raise ValueError("Invalid graph object")

    x_min, x_max = validate_range(
        graph.get("xRange"),
        "xRange"
    )

    y_min, y_max = validate_range(
        graph.get("yRange"),
        "yRange"
    )

    validate_text(
        graph.get("xLabel", "X"),
        "xLabel"
    )

    validate_text(
        graph.get("yLabel", "Y"),
        "yLabel"
    )

    if type(graph.get("showGrid", True)) is not bool:
        raise ValueError("showGrid must be boolean")

    curves = graph.get("curves")

    if (
        not isinstance(curves, list)
        or not 1 <= len(curves) <= 6
    ):
        raise ValueError("Provide 1 to 6 curves")

    total_points = 0

    for index, curve in enumerate(curves):

        if not isinstance(curve, dict):
            raise ValueError("Invalid curve object")

        validate_text(
            curve.get("label", ""),
            f"Curve {index} label"
        )

        validate_color(
            curve.get("color", "blue"),
            f"Curve {index} color"
        )

        stroke_width = validate_number(
            curve.get("strokeWidth", 4),
            "strokeWidth"
        )

        if not 1 <= stroke_width <= 12:
            raise ValueError("Invalid stroke width")

        points = curve.get("points")

        if (
            not isinstance(points, list)
            or not 2 <= len(points) <= 2000
        ):
            raise ValueError(
                "Each curve requires 2 to 2000 points"
            )

        total_points += len(points)

        if total_points > 6000:
            raise ValueError("Too many graph points")

        for point in points:

            if (
                not isinstance(point, list)
                or len(point) != 2
            ):
                raise ValueError("Invalid coordinate pair")

            x = validate_number(point[0], "Point X")
            y = validate_number(point[1], "Point Y")

            if not x_min <= x <= x_max:
                raise ValueError("Point outside X range")

            if not y_min <= y <= y_max:
                raise ValueError("Point outside Y range")

    markers = graph.get("markers", [])

    if (
        not isinstance(markers, list)
        or len(markers) > 12
    ):
        raise ValueError("Maximum 12 markers")

    for marker in markers:

        if not isinstance(marker, dict):
            raise ValueError("Invalid marker object")

        x = validate_number(
            marker.get("x"),
            "Marker X"
        )

        y = validate_number(
            marker.get("y"),
            "Marker Y"
        )

        if not x_min <= x <= x_max:
            raise ValueError("Marker outside X range")

        if not y_min <= y <= y_max:
            raise ValueError("Marker outside Y range")

        validate_text(
            marker.get("label", ""),
            "Marker label"
        )

        validate_color(
            marker.get("color", "red"),
            "Marker color"
        )

        if type(
            marker.get("showVerticalLine", False)
        ) is not bool:
            raise ValueError(
                "showVerticalLine must be boolean"
            )

    return {
        "curveCount": len(curves),
        "pointCount": total_points,
        "markerCount": len(markers),
        "valid": True
    }

SUPPORTED_RESOLUTIONS = {
    (1280, 720),
    (1920, 1080),
    (720, 1280),
    (1080, 1920)
}

SUPPORTED_FPS = {24, 25, 30, 60}

def validate_asset(data, validate_latex):

    if not isinstance(data, dict):
        raise ValueError("Invalid asset request")

    identifiers = {
        "productionId": r"video-[0-9]{1,20}",
        "sceneId": r"S[0-9]{3,12}",
        "assetId": r"[A-Za-z0-9_-]{1,64}"
    }

    for field, pattern in identifiers.items():

        value = data.get(field)

        if (
            not isinstance(value, str)
            or not re.fullmatch(pattern, value)
        ):
            raise ValueError(f"Invalid {field}")

    if (
        not isinstance(data.get("template"), str)
        or data["template"] not in ASSET_TEMPLATES
    ):
        raise ValueError("Unsupported asset template")

    if data.get("language") not in ("ar", "en"):
        raise ValueError("Unsupported language")

    if data.get("transparent") is not True:
        raise ValueError("Transparency must be enabled")

    resolution = data.get("resolution")
    animation = data.get("animation")

    if not isinstance(resolution, dict):
        raise ValueError("Invalid resolution")

    if not isinstance(animation, dict):
        raise ValueError("Invalid animation")

    width = resolution.get("width")
    height = resolution.get("height")
    fps = resolution.get("fps")

    if any(
        type(v) is not int
        for v in (width, height, fps)
    ):
        raise ValueError("Invalid resolution values")

    if (width, height) not in SUPPORTED_RESOLUTIONS:
        raise ValueError("Unsupported resolution")

    if fps not in SUPPORTED_FPS:
        raise ValueError("Unsupported FPS")

    duration = animation.get("durationSeconds")

    if (
        type(duration) not in (int, float)
        or not 1 <= duration <= 60
        or not math.isfinite(duration)
    ):
        raise ValueError("Duration must be 1 to 60 seconds")

    frames = math.ceil(duration * fps)
    if data["template"] == "graph":

        validate_graph(data)

        return width, height, fps, frames
    equations = data.get("equations")

    if (
        not isinstance(equations, list)
        or not 1 <= len(equations) <= 10
    ):
        raise ValueError("Provide 1 to 10 equations")

    if frames // len(equations) < 4:
        raise ValueError("Insufficient animation frames")

    for equation in equations:

        if not isinstance(equation, dict):
            raise ValueError("Invalid equation object")

        validate_latex(equation.get("latex"))

        if equation.get("color", "white") not in ALLOWED_COLORS:
            raise ValueError("Invalid equation color")

        font_size = equation.get("fontSize", 90)

        if (
            type(font_size) is not int
            or not 20 <= font_size <= 160
        ):
            raise ValueError("Invalid font size")

        if equation.get("transition", "transform") not in (
            "write", "transform", "fade"
        ):
            raise ValueError("Invalid transition")

        explanation = equation.get("explanation", "")

        if (
            not isinstance(explanation, str)
            or len(explanation) > 300
        ):
            raise ValueError("Invalid explanation")

        highlights = equation.get("highlights", [])

        if (
            not isinstance(highlights, list)
            or len(highlights) > 10
        ):
            raise ValueError("Invalid highlights")

        for highlight in highlights:

            if not isinstance(highlight, dict):
                raise ValueError("Invalid highlight")

            tex = highlight.get("tex")

            if (
                not isinstance(tex, str)
                or not tex.strip()
                or len(tex) > 100
                or tex not in equation["latex"]
            ):
                raise ValueError("Invalid highlight text")

            if highlight.get("color") not in ALLOWED_COLORS:
                raise ValueError("Invalid highlight color")

    return width, height, fps, frames

ALLOWED_LATEX_COMMANDS = {
    "frac", "dfrac", "tfrac",
    "sqrt", "rho", "alpha", "beta",
    "gamma", "delta", "theta", "lambda",
    "mu", "sigma", "omega", "phi",
    "psi", "pi", "epsilon", "eta",
    "Delta", "Sigma", "Omega", "Gamma",
    "sum", "int", "infty", "partial",
    "cdot", "times", "div", "pm",
    "leq", "geq", "neq", "approx",
    "propto", "rightarrow", "Rightarrow",
    "leftarrow", "leftrightarrow",
    "left", "right", "sin", "cos",
    "tan", "log", "ln", "exp",
    "lim", "min", "max", "text",
    "mathrm", "mathbf", "mathit",
    "vec", "hat", "bar", "dot",
    "ddot", "overline", "underbrace",
    "nabla", "tau", "zeta", "xi",
    "kappa", "chi", "nu", "varepsilon",
    "varphi", "circ", "quad", "qquad"
}


def validate_latex(latex):

    if not isinstance(latex, str):
        raise ValueError("LaTeX must be a string")

    if not latex.strip() or len(latex) > 1000:
        raise ValueError("Invalid LaTeX length")

    if not re.fullmatch(
        r"[A-Za-z0-9\\{}\[\]_^+\-*/=().,<>| !:]+",
        latex
    ):
        raise ValueError(
            "Unsupported characters in LaTeX"
        )

    commands = re.findall(
        r"\\([A-Za-z]+)",
        latex
    )

    for command in commands:
        if command not in ALLOWED_LATEX_COMMANDS:
            raise ValueError(
                f"Unsupported LaTeX command: {command}"
            )

    if re.search(
        r"\\(?![A-Za-z ])",
        latex
    ):
        raise ValueError(
            "Unsupported LaTeX escape sequence"
        )

    depth = 0

    for character in latex:
        if character == "{":
            depth += 1
        elif character == "}":
            depth -= 1

        if depth < 0 or depth > 20:
            raise ValueError("Invalid LaTeX braces")

    if depth != 0:
        raise ValueError("Unbalanced LaTeX braces")



ASSET_TEMPLATES = {"equation": None, "graph": None}

PROFILES = {
    'blender': {'draft':30,'standard':30,'professional':30,'premium':60},
    'manim': {'draft':24,'standard':30,'professional':30,'premium':60},
}

def run_preflight(production):
    """Call only after strict parsing and successful schema validation."""
    errors = []
    warnings = []
    def check(ok, path, message):
        if not ok:
            errors.append({'path':path,'message':message})
    def unique(items, key, path):
        seen = set()
        for i, item in enumerate(items):
            value = item[key]
            check(value not in seen, f'{path}[{i}].{key}', 'Duplicate identifier')
            seen.add(value)
        return seen
    sources = unique(production['sources'],'id','$.sources')
    unique(production['scenes'],'sceneId','$.scenes')
    width = production['resolution']['width']
    height = production['resolution']['height']
    fps = production['resolution']['fps']
    check((width,height) in {(1280,720),(1920,1080)}, '$.resolution','Current compositor supports landscape only')
    quality = production['quality']

 
    for i, scene in enumerate(production['scenes']):
        p = f'$.scenes[{i}]'

        # Arabic narration quality gate
        if production['language'] == 'ar':

            narration_quality = analyze_arabic_narration(
                scene['narration']
            )

            for message in narration_quality['errors']:
                check(
                    False,
                    p + '.narration',
                    message
                )

            for message in narration_quality['warnings']:
                warnings.append({
                    'path': p + '.narration',
                    'message': message
                })

        # Visual coverage quality gate
        if quality in ('professional', 'premium'):

            visual_quality = analyze_visual_coverage(scene)

            for message in visual_quality['errors']:
                check(
                    False,
                    p + '.layers',
                    message
                )

            for message in visual_quality['warnings']:
                warnings.append({
                    'path': p + '.layers',
                    'message': message
                })


        check(bool(re.fullmatch(r'S[0-9]{3,12}',scene['sceneId'])),p+'.sceneId','Invalid renderer scene identifier')
        for ref in scene['sourceIds']:
            check(ref in sources,p+'.sourceIds',f'Unknown source: {ref}')
        unique(scene['assets'],'assetId',p+'.assets')
        unique(scene['layers'],'id',p+'.layers')
        assets = {a['assetId']:a for a in scene['assets']}
        for j,a in enumerate(scene['assets']):
            ap = f'{p}.assets[{j}]'
            afps = PROFILES[a['engine']][quality]
            aw,ah = (1280,720) if quality in ('draft','standard') else (1920,1080)
            if a['engine']=='manim':
                request = dict(a,productionId='video-1',sceneId=scene['sceneId'],language=production['language'],resolution={'width':aw,'height':ah,'fps':afps})
                try:
                    validate_asset(request,validate_latex)
                except ValueError as exc:
                    check(False,ap,str(exc))
            elif a['engine']=='blender':
                g=a['geometry']
                if a['template']=='universal':
                    unique(g['objects'],'id',ap+'.geometry.objects')
                    for part in g['objects']:
                        if part['type']=='mesh':
                            check(all(i<len(part['vertices']) for face in part['faces'] for i in face),ap,'Mesh face index out of bounds')
                        if part['type']=='tube':
                            check(part['innerRadius']<=part['radius']*.999,ap,'Invalid tube radius')
                for key,lo,hi in [('span',.2,20),('rootChord',.05,5),('tipChord',.03,5),('sweepDegrees',-45,60),('dihedralDegrees',-30,30),('twistDegrees',-20,20)]:
                    if key in g:
                        check(lo<=g[key]<=hi,ap+'.geometry.'+key,'Outside wing template limits')
                if 'ribCount' in g:
                    check(type(g['ribCount']) is int and 3<=g['ribCount']<=41,ap+'.geometry.ribCount','Invalid rib count')
        for j,l in enumerate(scene['layers']):
            lp=f'{p}.layers[{j}]'
            check(l['startRatio']<l['endRatio'],lp,'Layer start must precede end')
            if l['type'] in ('asset','text'):
                check(0<=l['x']<width and l['x']+l['width']<=width,lp,'Layer exceeds horizontal canvas bounds')
                check(0<=l['y']<height,lp,'Layer origin outside vertical canvas bounds')
            if l['type']=='asset':
                check(l['y']+l['height']<=height,lp,'Asset exceeds vertical canvas bounds')
                a=assets.get(l['assetId'])
                check(a is not None,lp+'.assetId','Unknown asset reference')
                mode=l.get('playbackMode')
                offset=l.get('sourceStartFrame',0)
                if mode in ('hold','loop','stretch'):
                    check(offset==0,lp,'Advanced playback requires zero source offset')
                if mode in ('hold','loop'):
                    check(l.get('playbackRate',1)==1,lp,'Hold and loop require playback rate 1')
                if a is not None:
                    afps=PROFILES[a['engine']][quality]
                    seconds=math.ceil(a['animation']['durationSeconds']*afps)/afps
                    check(offset/fps<seconds,lp,'Source offset exceeds planned asset duration')
            if l['type']=='diagram':
                result = validate_diagram(l, width, height)
                for error in result['errors']:
                    check(False, lp + error['path'], error['message'])
                for warning in result['warnings']:
                    warnings.append({'path': lp + warning['path'], 'message': warning['message']})
            if l['type']=='arrow':
                check(all(0<=l[k]<=limit for k,limit in [('x1',width),('x2',width),('y1',height),('y2',height)]),lp,'Arrow outside canvas')
                check((l['x1'],l['y1'])!=(l['x2'],l['y2']),lp,'Zero-length arrow')
    return {'success':not errors,'preflightStatus':'PASSED' if not errors else 'FAILED','totalErrors':len(errors),'errors':errors[:100],'warnings':warnings,'readyForWorkflowValidation':not errors,'readyForRendering':False,'requiresPostTTSValidation':True}
