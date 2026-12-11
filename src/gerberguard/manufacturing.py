"""Parse a JLCEDA Pro manufacturing ZIP into ordered, millimeter geometry."""

from collections import Counter
from math import cos, isfinite, sin
from pathlib import Path, PurePosixPath
import re
from struct import error as StructError
import warnings
from zipfile import BadZipFile, ZipFile, ZipInfo

from gerbonara import ExcellonFile, GerberFile
from gerbonara import graphic_primitives as gp
from gerbonara.apertures import ApertureMacroInstance
from gerbonara.apertures import CircleAperture, ExcellonTool, ObroundAperture, RectangleAperture
from gerbonara.graphic_objects import Arc, Flash, Line, Region
from gerbonara.utils import MM, arc_bounds


class ManufacturingError(ValueError):
    """The input package cannot be represented faithfully."""


LAYER_EXTENSIONS = {".gtl": "top_copper", ".gbl": "bottom_copper", ".gko": "board_outline"}
DRILL_TYPE = re.compile(r"^\s*;TYPE\s*=\s*(.+?)\s*$", re.IGNORECASE | re.MULTILINE)
GERBER_COMMAND = re.compile(r"\s*(G0?4[^*]*\*|%[^%]*%|[^%*]+\*)")


def mm_value(value: float) -> float:
    if not isfinite(value):
        raise ManufacturingError("non-finite geometry value")
    return round(value, 9) or 0.0


def point(coords) -> tuple[float, float]:
    x, y = coords
    return mm_value(x), mm_value(y)


def positive(value: float) -> float:
    dimension = mm_value(value)
    if dimension <= 0:
        raise ManufacturingError("non-positive aperture or drill dimension")
    return dimension


def package_members(archive: ZipFile) -> tuple[dict[str, ZipInfo], list[ZipInfo]]:
    layers = {}
    drills = []
    names = set()
    for member in archive.infolist():
        if member.is_dir():
            continue
        suffix = PurePosixPath(member.filename).suffix.lower()
        inner = re.fullmatch(r"\.g([1-9][0-9]*)", suffix)
        if not inner and suffix not in LAYER_EXTENSIONS and suffix != ".drl":
            if "innerlayer" in PurePosixPath(member.filename).stem.lower():
                raise ManufacturingError(f"unrecognized inner layer: {member.filename}")
            continue
        if member.filename.casefold() in names:
            raise ManufacturingError(f"duplicate archive member: {member.filename}")
        names.add(member.filename.casefold())
        if suffix == ".drl":
            drills.append(member)
        else:
            role = f"inner_{inner[1]}" if inner else LAYER_EXTENSIONS[suffix]
            if role in layers:
                raise ManufacturingError(f"multiple files match {role}: {member.filename}")
            layers[role] = member

    missing = LAYER_EXTENSIONS.values() - layers.keys()
    if missing or not drills:
        roles = sorted(missing | ({"drill"} if not drills else set()))
        raise ManufacturingError(f"missing required layers: {', '.join(roles)}")
    return layers, sorted(drills, key=lambda member: member.filename.casefold())


def parse_file(parser, text: str, filename: str, **options):
    try:
        with warnings.catch_warnings(record=True) as messages:
            warnings.simplefilter("always")
            parsed = parser.from_string(text, filename=filename, **options)
    except (ValueError, SyntaxError, IndexError, KeyError, AttributeError, ArithmeticError) as error:
        raise ManufacturingError(f"{filename}: {error}") from error

    notes = []
    for message in messages:
        warning_text = str(message.message)
        # JLCEDA places its valid absolute-mode switch after the Excellon header.
        if parser is ExcellonFile and warning_text.endswith(
            '"G90": G90 header statement found after end of header'
        ):
            notes.append(warning_text)
        else:
            raise ManufacturingError(warning_text)
    return parsed, notes


def input_format(file) -> dict:
    settings = file.import_settings
    if settings.unit is None or settings.number_format is None:
        raise ManufacturingError("missing declared unit or coordinate format")
    if settings.notation != "absolute":
        raise ManufacturingError("incremental coordinates are outside the supported input profile")
    return {
        "unit": settings.unit.shorthand,
        "notation": settings.notation,
        "coordinate_digits": settings.number_format,
        "suppressed_zeros": settings.zeros,
    }


def aperture_shape(aperture) -> dict:
    def dimension(value):
        return positive(aperture.unit.convert_to(MM, value))

    if isinstance(aperture, CircleAperture):
        dimensions = {"shape": "circle", "diameter": dimension(aperture.diameter)}
        shortest_dimension = dimensions["diameter"]
    elif isinstance(aperture, (RectangleAperture, ObroundAperture)):
        dimensions = {
            "shape": "rectangle" if isinstance(aperture, RectangleAperture) else "obround",
            "width": dimension(aperture.w),
            "height": dimension(aperture.h),
        }
        shortest_dimension = min(dimensions["width"], dimensions["height"])
    else:
        raise ManufacturingError(f"unsupported aperture shape: {type(aperture).__name__}")
    if aperture.hole_dia:
        hole = dimension(aperture.hole_dia)
        if hole >= shortest_dimension:
            raise ManufacturingError("aperture hole is at least as large as the aperture")
        dimensions["hole_diameter"] = hole
    return dimensions


def segment(start, end, clockwise=None, center=None) -> dict:
    geometry = {"kind": "line", "start": point(start), "end": point(end)}
    if clockwise is not None:
        if point(center) == geometry["start"] or point(center) == geometry["end"]:
            raise ManufacturingError("arc center coincides with an endpoint")
        geometry.update(kind="arc", center=point(center), clockwise=clockwise)
    return geometry


def macro_objects(obj):
    """Expand additive flashes only. A subtractive primitive needs its own mask."""
    polarity = "dark" if obj.polarity_dark else "clear"
    primitives = list(obj.to_primitives(unit=MM))
    if not primitives or any(p.polarity_dark != obj.polarity_dark for p in primitives):
        raise ManufacturingError("empty or subtractive aperture macro")
    for p in primitives:
        if isinstance(p, gp.Circle):
            yield {"kind": "flash", "at": point((p.x, p.y)), "polarity": polarity,
                   "aperture": {"shape": "circle", "diameter": positive(2 * p.r)}}
            continue
        if isinstance(p, gp.Rectangle):
            w, h = positive(p.w) / 2, positive(p.h) / 2
            c, s = cos(p.rotation), sin(p.rotation)
            vertices = [(p.x + c*x - s*y, p.y + s*x + c*y)
                        for x, y in [(-w, -h), (w, -h), (w, h), (-w, h)]]
        elif isinstance(p, gp.ArcPoly) and not any(p.arc_centers):
            vertices = list(p.outline)
            if vertices and vertices[0] == vertices[-1]:
                vertices.pop()
        else:
            raise ManufacturingError("unsupported macro primitive")
        if len(vertices) < 3:
            raise ManufacturingError("degenerate macro outline")
        yield {"kind": "region", "polarity": polarity,
               "segments": [segment(a, b) for a, b in zip(vertices, vertices[1:] + vertices[:1])]}


def gerber_object(obj) -> dict:
    polarity = "dark" if obj.polarity_dark else "clear"
    if isinstance(obj, Region):
        if len(obj.outline) < 2 or obj.outline[0] != obj.outline[-1]:
            raise ManufacturingError("Gerber region contour is open or empty")
        def to_mm(coords):
            return tuple(obj.unit.convert_to(MM, coordinate) for coordinate in coords)

        segments = [
            segment(to_mm(start), to_mm(end), clockwise, to_mm(center) if clockwise is not None else None)
            for start, end, (clockwise, center) in obj.iter_segments()
        ]
        return {"kind": "region", "polarity": polarity, "segments": segments}
    if not isinstance(obj, (Flash, Line, Arc)):
        raise ManufacturingError(f"unsupported Gerber object: {type(obj).__name__}")
    obj = obj.converted(MM)
    aperture = aperture_shape(obj.aperture)
    if isinstance(obj, Flash):
        geometry = {"kind": "flash", "at": point((obj.x, obj.y))}
    else:
        if aperture["shape"] != "circle" or "hole_diameter" in aperture:
            raise ManufacturingError("strokes require a solid circular aperture")
        geometry = (
            segment(obj.p1, obj.p2, obj.clockwise, obj.center)
            if isinstance(obj, Arc) else segment(obj.p1, obj.p2)
        )
    return {**geometry, "polarity": polarity, "aperture": aperture}


def centerline_bounds(objects: list[dict]) -> tuple:
    bounds = []
    for obj in objects:
        start, end = obj["start"], obj["end"]
        if obj["kind"] == "arc":
            bounds.append(arc_bounds(*start, *end, *obj["center"], obj["clockwise"]))
        else:
            bounds.append((tuple(map(min, zip(start, end))), tuple(map(max, zip(start, end)))))
    low, high = zip(*bounds, strict=True)
    return point(map(min, zip(*low, strict=True))), point(map(max, zip(*high, strict=True)))


def check_gerber_structure(text: str, filename: str) -> None:
    # The underlying parser can discard an unfinished region or a trailing
    # fragment. Check command framing and region termination before parsing.
    offset = 0
    in_region = ended = False
    for match in GERBER_COMMAND.finditer(text):
        if text[offset:match.start()].strip():
            raise ManufacturingError(f"{filename}: malformed Gerber command framing")
        offset = match.end()
        command = match[1].strip()
        if command.startswith(("G04", "G4")):
            continue
        if ended:
            raise ManufacturingError(f"{filename}: geometry command after Gerber M02")
        if command in {"G36*", "G37*"}:
            entering = command == "G36*"
            if entering == in_region:
                raise ManufacturingError(f"{filename}: unmatched {command[:-1]} region statement")
            in_region = entering
        elif command == "M02*":
            ended = True
    if text[offset:].strip():
        raise ManufacturingError(f"{filename}: unterminated Gerber command")
    if in_region:
        raise ManufacturingError(f"{filename}: unfinished Gerber region")
    if not ended:
        raise ManufacturingError(f"{filename}: missing mandatory M02 end of file")


def parse_layer(archive: ZipFile, member: ZipInfo, role: str) -> dict:
    text = archive.read(member).decode("utf-8-sig")
    check_gerber_structure(text, member.filename)
    file, _ = parse_file(GerberFile, text, member.filename)
    try:
        if any(
            str(value).lower() == "negative"
            for key, values in file.file_attrs.items() if key.lstrip(".") == "FilePolarity"
            for value in values
        ):
            raise ManufacturingError("negative Gerber file polarity is outside the supported input profile")
        settings = input_format(file)
        objects = []
        for obj in file.objects:
            if isinstance(obj, Flash) and isinstance(obj.aperture, ApertureMacroInstance):
                objects.extend(macro_objects(obj))
            else:
                objects.append(gerber_object(obj))
        if not objects:
            raise ManufacturingError("Gerber layer contains no geometry")
        layer = {
            "source": member.filename,
            "format": settings,
            "bounds_mm": tuple(point(corner) for corner in file.bounding_box(unit=MM)),
            "counts": dict(sorted(Counter(obj["kind"] for obj in objects).items())),
            "objects": objects,
        }
        if role == "board_outline":
            if any(obj["kind"] not in {"line", "arc"} or obj["polarity"] != "dark" for obj in objects):
                raise ManufacturingError("board outline must contain dark segments and circular arcs")
            layer["centerline_bounds_mm"] = centerline_bounds(objects)
    except ManufacturingError as error:
        raise ManufacturingError(f"{member.filename}: {error}") from error
    return layer


def drill_context(name: str, text: str) -> tuple[bool | None, bool]:
    stem = PurePosixPath(name).stem.casefold()
    tokens = set(re.split(r"[^a-z0-9]+", stem))
    plated = True if "pth" in tokens else False if "npth" in tokens else None
    for marker in DRILL_TYPE.findall(text):
        declared = {"plated": True, "non_plated": False}.get(marker.casefold())
        if declared is None or (plated is not None and plated != declared):
            raise ManufacturingError(f"{name}: invalid or conflicting drill plating declaration")
        plated = declared
    is_via_file = "via" in tokens
    if is_via_file and plated is False:
        raise ManufacturingError(f"{name}: a via drill file is marked non-plated")
    return plated, is_via_file


def drill_object(obj) -> dict:
    obj = obj.converted(MM)
    if not isinstance(obj.aperture, ExcellonTool) or obj.aperture.plated is None:
        raise ManufacturingError("drill geometry has no explicit plating information")
    diameter = obj.aperture.unit.convert_to(MM, obj.aperture.diameter)
    geometry = {"diameter": positive(diameter), "plated": obj.aperture.plated}
    if isinstance(obj, Flash):
        return {**geometry, "kind": "hole", "at": point((obj.x, obj.y))}
    if isinstance(obj, Line):
        return {**geometry, "kind": "slot", "start": point(obj.p1), "end": point(obj.p2)}
    raise ManufacturingError(f"unsupported drill object: {type(obj).__name__}")


def drill_key(obj: dict) -> tuple:
    points = (obj["at"],) if obj["kind"] == "hole" else tuple(sorted((obj["start"], obj["end"])))
    return obj["kind"], obj["plated"], obj["diameter"], points


def parse_drills(archive: ZipFile, members: list[ZipInfo]) -> dict:
    files = []
    objects = {}
    for member in members:
        text = archive.read(member).decode("utf-8-sig")
        plated, via_file = drill_context(member.filename, text)
        file, notes = parse_file(ExcellonFile, text, member.filename, plated=plated)
        try:
            if not re.search(r"^\s*M30\s*(?:;[^\r\n]*)?$", text, re.MULTILINE):
                raise ManufacturingError("missing drill M30 end of program")
            settings = input_format(file)
            for index, obj in enumerate(file.objects, 1):
                feature = drill_object(obj)
                if plated is not None and feature["plated"] != plated:
                    raise ManufacturingError("drill tool plating conflicts with file declaration")
                item = objects.setdefault(drill_key(feature), {**feature, "via": False, "sources": []})
                item["via"] |= via_file and item["plated"] and item["kind"] == "hole"
                item["sources"].append({"file": member.filename, "record": index})
        except ManufacturingError as error:
            raise ManufacturingError(f"{member.filename}: {error}") from error
        files.append({
            "source": member.filename, "format": settings, "via_file": via_file,
            "records": len(file.objects), "notes": notes,
        })

    features = list(objects.values())
    count = Counter(
        ("plated_" if item["plated"] else "non_plated_") + item["kind"] + "s" for item in features
    )
    return {
        "files": files,
        "counts": dict(sorted(count.items())),
        "unique_features": len(features),
        "merged_records": sum(file["records"] for file in files) - len(features),
        "via_holes": sum(item["via"] for item in features),
        "objects": features,
    }


def parse_manufacturing(path: Path, *, through_stack=False) -> dict:
    try:
        with ZipFile(path) as archive:
            members, drills = package_members(archive)
            inner = [f"inner_{i+1}" for i in range(len(members) - len(LAYER_EXTENSIONS))]
            if inner:
                if not through_stack:
                    raise ManufacturingError("inner copper requires the benchmark command")
                if not set(inner) <= members.keys():
                    raise ManufacturingError("inner copper numbering must start at G1 without gaps")
                for drill in drills:
                    if not re.fullmatch(r"Drill_(?:N?PTH)_Through(?:_Via)?\.drl",
                                        PurePosixPath(drill.filename).name, re.I):
                        raise ManufacturingError("multilayer benchmark requires explicit Through drills")
            layers = {role: parse_layer(archive, members[role], role)
                      for role in (*LAYER_EXTENSIONS.values(), *inner)}
            return {
                "schema_version": 1,
                "source_archive": path.name,
                "unit": "mm",
                "axes": "manufacturing X right, Y up; original origin retained",
                "layers": layers,
                "drill": parse_drills(archive, drills),
            }
    except (OSError, BadZipFile, RuntimeError, UnicodeError, StructError) as error:
        raise ManufacturingError(f"{path}: {error}") from error
