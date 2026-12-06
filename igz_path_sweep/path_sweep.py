# SPDX-License-Identifier: GPL-3.0-or-later
"""Path Sweep — tapered/constant pipe and duct sweep along joined path edges."""

from __future__ import annotations

import json
import math
import os
import traceback
from typing import Any, Dict, List, Optional, Sequence, Tuple

from PySide6.QtCore import QSettings
from PySide6.QtGui import QIcon, QPalette, QVector3D
from PySide6.QtWidgets import (
    QCheckBox,
    QDialog,
    QDialogButtonBox,
    QDoubleSpinBox,
    QFormLayout,
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMessageBox,
    QSpinBox,
    QVBoxLayout,
    QWidget,
)

try:
    from core.mesh import (
        EDGE_FLAG_DEFAULTS as _MESH_EDGE_FLAG_DEFAULTS,
        edge_flags as _mesh_edge_flags,
        stamp_edge_flags as _mesh_stamp_edge_flags,
    )
except Exception:  # pragma: no cover - fallback if run outside host
    _mesh_edge_flags = None
    _mesh_stamp_edge_flags = None
    _MESH_EDGE_FLAG_DEFAULTS = (False, None, None, False, None)

_HERE = os.path.dirname(os.path.abspath(__file__))
_ICONS_DIR = os.path.join(_HERE, "icons")
_I18N_DIR = os.path.join(_HERE, "i18n")

_SOURCE_LANG = "en"
_catalog: dict = {}
_catalog_cache: dict = {}
_active_lang: Optional[str] = None

_SETTINGS_PREFIX = "plugins/path_sweep/pipe_v2"
MAX_TRIANGLES = 1_000_000

Vec3 = Tuple[float, float, float]


# ---------------------------------------------------------------------------
# i18n & Icons
# ---------------------------------------------------------------------------

def _plugin_lang() -> str:
    try:
        from core.i18n import current_language
        return current_language() or _SOURCE_LANG
    except Exception:
        return _SOURCE_LANG


def _load_catalog(lang: str) -> dict:
    if lang in _catalog_cache:
        return _catalog_cache[lang]
    catalog: dict = {}
    try:
        path = os.path.join(_I18N_DIR, f"{lang}.json")
        with open(path, "r", encoding="utf-8") as handle:
            data = json.load(handle)
        catalog = {
            str(k): str(v)
            for k, v in data.items()
            if not str(k).startswith("_")
        }
    except Exception:
        catalog = {}
    _catalog_cache[lang] = catalog
    return catalog


def tr(text: str, **kwargs) -> str:
    global _catalog, _active_lang
    lang = _plugin_lang()
    if lang != _active_lang:
        _active_lang = lang
        _catalog = {} if lang == _SOURCE_LANG else _load_catalog(lang)
    out = _catalog.get(text)
    if out is None:
        try:
            from core.i18n import tr as app_tr
            out = app_tr(text)
        except Exception:
            out = text
    if kwargs:
        try:
            out = out.format(**kwargs)
        except (KeyError, IndexError, ValueError):
            out = text.format(**kwargs)
    return out


def load_icon(base_name: str, window) -> QIcon:
    if not base_name or not os.path.isdir(_ICONS_DIR):
        return QIcon()
    if base_name.endswith(".svg"):
        base_name = base_name[:-4]
    is_dark = True
    try:
        if window is not None:
            bg = window.palette().color(QPalette.Window)
            is_dark = bg.lightness() < 128
    except Exception:
        pass
    candidates = (
        [f"{base_name}_light.svg", f"{base_name}.svg"]
        if is_dark
        else [f"{base_name}.svg", f"{base_name}_light.svg"]
    )
    for name in candidates:
        path = os.path.join(_ICONS_DIR, name)
        if os.path.isfile(path):
            return QIcon(path)
    return QIcon()


# ---------------------------------------------------------------------------
# 3D Vector Math
# ---------------------------------------------------------------------------

def _v_add(a: Vec3, b: Vec3) -> Vec3:
    return (a[0] + b[0], a[1] + b[1], a[2] + b[2])


def _v_sub(a: Vec3, b: Vec3) -> Vec3:
    return (a[0] - b[0], a[1] - b[1], a[2] - b[2])


def _v_scale(a: Vec3, s: float) -> Vec3:
    return (a[0] * s, a[1] * s, a[2] * s)


def _v_dot(a: Vec3, b: Vec3) -> float:
    return a[0] * b[0] + a[1] * b[1] + a[2] * b[2]


def _v_cross(a: Vec3, b: Vec3) -> Vec3:
    return (
        a[1] * b[2] - a[2] * b[1],
        a[2] * b[0] - a[0] * b[2],
        a[0] * b[1] - a[1] * b[0],
    )


def _v_len(a: Vec3) -> float:
    return math.sqrt(a[0] * a[0] + a[1] * a[1] + a[2] * a[2])


def _v_norm(a: Vec3) -> Vec3:
    length = _v_len(a)
    if length < 1e-12:
        return (0.0, 0.0, 0.0)
    return (a[0] / length, a[1] / length, a[2] / length)


def _v_dist(a: Vec3, b: Vec3) -> float:
    return _v_len(_v_sub(a, b))


def _orthonormal_basis_from_normal(normal: Vec3) -> Tuple[Vec3, Vec3]:
    n = _v_norm(normal)
    if _v_len(n) < 1e-9:
        n = (0.0, 0.0, 1.0)
    ref = (1.0, 0.0, 0.0) if abs(n[0]) < 0.9 else (0.0, 1.0, 0.0)
    u = _v_norm(_v_cross(ref, n))
    v = _v_norm(_v_cross(n, u))
    return u, v


def _unit_polygon_directions(
    normal: Vec3,
    segments: int,
    cw: bool = False,
    angle_deg: float = 0.0,
) -> List[Vec3]:
    u, v = _orthonormal_basis_from_normal(normal)
    offset_rad = math.radians(float(angle_deg))
    dirs: List[Vec3] = []
    for i in range(segments):
        ang = ((2.0 * math.pi * i) / segments) + offset_rad
        if cw:
            ang = -ang
        d = _v_add(_v_scale(u, math.cos(ang)), _v_scale(v, math.sin(ang)))
        dirs.append(_v_norm(d))
    return dirs


def _rotate_vec_around_axis(v: Vec3, axis: Vec3, angle_rad: float) -> Vec3:
    k = _v_norm(axis)
    cos_a = math.cos(angle_rad)
    sin_a = math.sin(angle_rad)
    return _v_add(
        _v_add(_v_scale(v, cos_a), _v_scale(_v_cross(k, v), sin_a)),
        _v_scale(k, _v_dot(k, v) * (1.0 - cos_a)),
    )


def _rotation_between_vectors(u: Vec3, v: Vec3, vec_to_rotate: Vec3) -> Vec3:
    u = _v_norm(u)
    v = _v_norm(v)
    dot = max(-1.0, min(1.0, _v_dot(u, v)))
    if dot > 0.999999:
        return vec_to_rotate
    if dot < -0.999999:
        ref = (1.0, 0.0, 0.0) if abs(u[0]) < 0.9 else (0.0, 1.0, 0.0)
        axis = _v_norm(_v_cross(u, ref))
        return _rotate_vec_around_axis(vec_to_rotate, axis, math.pi)
    axis = _v_norm(_v_cross(u, v))
    angle = math.acos(dot)
    return _rotate_vec_around_axis(vec_to_rotate, axis, angle)


def _intersect_line_plane(
    line_pt: Vec3,
    line_dir: Vec3,
    plane_pt: Vec3,
    plane_normal: Vec3,
) -> Vec3:
    denom = _v_dot(line_dir, plane_normal)
    if abs(denom) < 1e-9:
        return line_pt
    t = _v_dot(_v_sub(plane_pt, line_pt), plane_normal) / denom
    if abs(t) > 1e4:
        return line_pt
    return _v_add(line_pt, _v_scale(line_dir, t))


# ---------------------------------------------------------------------------
# Edge Smoothing (Dihedral Angle)
# ---------------------------------------------------------------------------

def _point_xyz(pt: Any) -> Optional[Vec3]:
    if pt is None:
        return None
    pos = getattr(pt, "position", None)
    if pos is not None and pos is not pt:
        pt = pos

    if isinstance(pt, (tuple, list)) and len(pt) >= 3:
        try:
            return (float(pt[0]), float(pt[1]), float(pt[2]))
        except Exception:
            return None

    coords: List[float] = []
    for attr in ("x", "y", "z"):
        if not hasattr(pt, attr):
            return None
        val = getattr(pt, attr)
        if callable(val):
            try:
                val = val()
            except Exception:
                return None
        try:
            coords.append(float(val))
        except Exception:
            return None

    return (coords[0], coords[1], coords[2])


def _vec_norm_unit(v: Optional[Vec3]) -> Optional[Vec3]:
    if v is None:
        return None
    length = _v_len(v)
    if length <= 1e-12:
        return None
    return (v[0] / length, v[1] / length, v[2] / length)


def _face_normal_unit(face: Any) -> Optional[Vec3]:
    if face is None:
        return None

    fn_normal = getattr(face, "normal", None)
    if callable(fn_normal):
        try:
            norm = _vec_norm_unit(_point_xyz(fn_normal()))
            if norm is not None:
                return norm
        except Exception:
            pass

    verts = getattr(face, "loop", None)
    if verts is None:
        verts = getattr(face, "vertices", None)
        if callable(verts):
            try:
                verts = verts()
            except Exception:
                verts = []

    pts = [p for p in (_point_xyz(v) for v in (verts or [])) if p is not None]
    if len(pts) < 3:
        return None

    nx = ny = nz = 0.0
    count = len(pts)
    for idx in range(count):
        curr = pts[idx]
        nxt = pts[(idx + 1) % count]
        nx += (curr[1] - nxt[1]) * (curr[2] + nxt[2])
        ny += (curr[2] - nxt[2]) * (curr[0] + nxt[0])
        nz += (curr[0] - nxt[0]) * (curr[1] + nxt[1])
    return _vec_norm_unit((nx, ny, nz))


def _dihedral_angle_deg(face_a: Any, face_b: Any) -> float:
    n1 = _face_normal_unit(face_a)
    n2 = _face_normal_unit(face_b)
    if n1 is None or n2 is None:
        return 0.0
    cos_theta = max(-1.0, min(1.0, _v_dot(n1, n2)))
    return math.degrees(math.acos(cos_theta))


def _set_edge_soft(edge: Any, is_soft: bool) -> None:
    soft_val = bool(is_soft)
    if _mesh_edge_flags is not None and _mesh_stamp_edge_flags is not None:
        try:
            current = _mesh_edge_flags(edge)
            flags = (
                list(current)
                if isinstance(current, (tuple, list)) and len(current) >= 4
                else list(_MESH_EDGE_FLAG_DEFAULTS)
            )
            flags[0] = soft_val
            _mesh_stamp_edge_flags(edge, tuple(flags))
        except Exception:
            pass

    if hasattr(edge, "soft"):
        try:
            edge.soft = soft_val
        except Exception:
            pass


def _smooth_mesh_edges(mesh: Any, max_angle_deg: float = 30.0) -> int:
    """Mark edges between adjacent faces within max_angle_deg as soft."""
    if mesh is None or max_angle_deg <= 0.0:
        return 0

    edges = getattr(mesh, "edges", None)
    if callable(edges):
        try:
            edges = edges()
        except Exception:
            edges = []
    if not edges:
        return 0

    softened = 0
    for edge in edges:
        faces = getattr(edge, "faces", None)
        if callable(faces):
            try:
                faces = faces()
            except Exception:
                faces = []
        face_list = list(faces or [])
        if len(face_list) != 2:
            continue
        ang = _dihedral_angle_deg(face_list[0], face_list[1])
        if ang <= max_angle_deg + 1e-9:
            _set_edge_soft(edge, True)
            softened += 1
    return softened


# ---------------------------------------------------------------------------
# Scene Extraction & Path Ordering
# ---------------------------------------------------------------------------

def _as_vec3(pt: Any) -> Vec3:
    if hasattr(pt, "position"):
        pos = getattr(pt, "position")
        return _as_vec3(pos() if callable(pos) else pos)
    if hasattr(pt, "point"):
        p = getattr(pt, "point")
        return _as_vec3(p() if callable(p) else p)

    if hasattr(pt, "x") and hasattr(pt, "y"):
        rx = getattr(pt, "x")
        ry = getattr(pt, "y")
        rz = getattr(pt, "z", 0.0)
        x = rx() if callable(rx) else rx
        y = ry() if callable(ry) else ry
        z = rz() if callable(rz) else rz
        return (float(x), float(y), float(z))

    if callable(getattr(pt, "to_tuple", None)):
        return _as_vec3(pt.to_tuple())
    if callable(getattr(pt, "toTuple", None)):
        return _as_vec3(pt.toTuple())
    if callable(getattr(pt, "to_a", None)):
        return _as_vec3(pt.to_a())

    return (
        float(pt[0]),
        float(pt[1]),
        float(pt[2]) if len(pt) > 2 else 0.0,
    )


def _extract_edge_endpoints(edge: Any) -> Optional[Tuple[Vec3, Vec3]]:
    for a_name, b_name in (("start", "end"), ("v0", "v1"), ("p0", "p1"), ("a", "b")):
        va = getattr(edge, a_name, None)
        vb = getattr(edge, b_name, None)
        if va is not None and vb is not None:
            pa = _as_vec3(va() if callable(va) else va)
            pb = _as_vec3(vb() if callable(vb) else vb)
            if _v_dist(pa, pb) > 1e-7:
                return (pa, pb)

    verts = getattr(edge, "vertices", None) or getattr(edge, "points", None)
    if verts is not None:
        seq = list(verts() if callable(verts) else verts)
        if len(seq) >= 2:
            pa = _as_vec3(seq[0])
            pb = _as_vec3(seq[-1])
            if _v_dist(pa, pb) > 1e-7:
                return (pa, pb)
    return None


def _pt_key(pt: Vec3, tol_decimals: int = 5) -> Tuple[float, float, float]:
    return (round(pt[0], tol_decimals), round(pt[1], tol_decimals), round(pt[2], tol_decimals))


def _chain_joined_edges(edges: Sequence[Any]) -> Tuple[List[Vec3], bool]:
    """Order joined edges into a non-branching continuous path (or closed loop)."""
    segments: List[Tuple[Vec3, Vec3]] = []
    for e in edges:
        seg = _extract_edge_endpoints(e)
        if seg is not None:
            segments.append(seg)

    if not segments:
        raise ValueError(tr("No valid edges found in selection."))

    degree: Dict[Tuple[float, float, float], int] = {}
    for a, b in segments:
        ka = _pt_key(a)
        kb = _pt_key(b)
        degree[ka] = degree.get(ka, 0) + 1
        degree[kb] = degree.get(kb, 0) + 1

    if any(deg > 2 for deg in degree.values()):
        raise ValueError(
            tr(
                "The selected path either branches or is not continuous! "
                "Cannot make a sweep extrusion. Select a single continuous path."
            )
        )

    end_keys = [k for k, deg in degree.items() if deg == 1]
    if len(end_keys) == 0:
        is_closed = True
        start_pt = segments[0][0]
    elif len(end_keys) == 2:
        is_closed = False
        start_pt = next(
            (pt for a, b in segments for pt in (a, b) if _pt_key(pt) == end_keys[0]),
            segments[0][0],
        )
    else:
        raise ValueError(
            tr(
                "The selected path either branches or is not continuous! "
                "Cannot make a sweep extrusion. Select a single continuous path."
            )
        )

    used = [False] * len(segments)
    chain: List[Vec3] = [start_pt]

    while True:
        curr = chain[-1]
        found_idx = -1
        next_pt: Optional[Vec3] = None

        for idx, (a, b) in enumerate(segments):
            if used[idx]:
                continue
            if _v_dist(curr, a) <= 1e-5:
                found_idx = idx
                next_pt = b
                break
            if _v_dist(curr, b) <= 1e-5:
                found_idx = idx
                next_pt = a
                break

        if found_idx < 0 or next_pt is None:
            break

        used[found_idx] = True
        if _v_dist(chain[-1], next_pt) > 1e-7:
            chain.append(next_pt)

    if not all(used):
        raise ValueError(
            tr(
                "The selected path either branches or is not continuous! "
                "Cannot make a sweep extrusion. Select a single continuous path."
            )
        )

    if is_closed and len(chain) > 1 and _v_dist(chain[0], chain[-1]) <= 1e-5:
        chain.pop()

    if len(chain) < 2:
        raise ValueError(tr("The path must have at least two points."))

    return chain, is_closed


def _collect_selection(scene: Any) -> Tuple[List[Any], Any]:
    raw_sel = getattr(scene, "selection", None)
    if callable(raw_sel):
        raw_sel = raw_sel()
    selection = list(raw_sel or [])

    edges: List[Any] = []
    target_mesh = getattr(scene, "loose_mesh", None)

    for item in selection:
        if item is None:
            continue
        tname = type(item).__name__.lower()

        if (
            "edge" in tname
            or "segment" in tname
            or (hasattr(item, "start") and hasattr(item, "end"))
            or (hasattr(item, "v0") and hasattr(item, "v1"))
        ):
            edges.append(item)
        elif tname in ("group", "componentinstance"):
            try:
                from core.group import world_mesh
                wm = world_mesh(item)
                e_iter = getattr(wm, "edges", [])
                edges.extend(list(e_iter() if callable(e_iter) else e_iter))
            except Exception:
                mesh = getattr(item, "mesh", None)
                if mesh is not None:
                    e_iter = getattr(mesh, "edges", [])
                    edges.extend(list(e_iter() if callable(e_iter) else e_iter))

    return edges, target_mesh


# ---------------------------------------------------------------------------
# Tapered / Constant Tube & Pipe Geometry
# ---------------------------------------------------------------------------

def _rings_along_path_with_radius(
    path: List[Vec3],
    is_closed: bool,
    unit_dirs_start: List[Vec3],
    radius_start: float,
    radius_end: float,
) -> List[List[Vec3]]:
    n_pts = len(path)
    seg_count = n_pts if is_closed else n_pts - 1
    seg_dirs: List[Vec3] = []

    for i in range(seg_count):
        p0 = path[i]
        p1 = path[(i + 1) % n_pts]
        d = _v_norm(_v_sub(p1, p0))
        if _v_len(d) < 1e-9:
            raise ValueError(tr("Path contains zero-length segments."))
        seg_dirs.append(d)

    segment_unit_dirs: List[List[Vec3]] = [list(unit_dirs_start)]
    for i in range(1, seg_count):
        prev_dir = seg_dirs[i - 1]
        curr_dir = seg_dirs[i]
        prev_u = segment_unit_dirs[-1]
        curr_u = [_v_norm(_rotation_between_vectors(prev_dir, curr_dir, u_vec)) for u_vec in prev_u]
        segment_unit_dirs.append(curr_u)

    if is_closed or n_pts <= 1:
        ts = [0.0 if n_pts <= 1 else i / float(n_pts) for i in range(n_pts)]
    else:
        cum_lengths = [0.0]
        for i in range(n_pts - 1):
            cum_lengths.append(cum_lengths[-1] + _v_dist(path[i], path[i + 1]))
        total_len = cum_lengths[-1]
        if total_len < 1e-12:
            ts = [i / float(n_pts - 1) for i in range(n_pts)]
        else:
            ts = [dist / total_len for dist in cum_lengths]

    rings: List[List[Vec3]] = []
    for i in range(n_pts):
        pt = path[i]
        r_i = radius_start + (radius_end - radius_start) * ts[i]

        if is_closed:
            d_in = seg_dirs[(i - 1) % seg_count]
            d_out = seg_dirs[i % seg_count]
            u_in = segment_unit_dirs[(i - 1) % seg_count]
            bisector = _v_norm(_v_add(d_in, d_out))
            if _v_len(bisector) < 1e-9:
                bisector = d_out
            ring = [
                _intersect_line_plane(_v_add(pt, _v_scale(u_vec, r_i)), d_in, pt, bisector)
                for u_vec in u_in
            ]
        elif i == 0:
            ring = [_v_add(pt, _v_scale(u_vec, r_i)) for u_vec in segment_unit_dirs[0]]
        elif i == n_pts - 1:
            ring = [_v_add(pt, _v_scale(u_vec, r_i)) for u_vec in segment_unit_dirs[-1]]
        else:
            d_in = seg_dirs[i - 1]
            d_out = seg_dirs[i]
            u_in = segment_unit_dirs[i - 1]
            bisector = _v_norm(_v_add(d_in, d_out))
            if _v_len(bisector) < 1e-9:
                bisector = d_out
            ring = [
                _intersect_line_plane(_v_add(pt, _v_scale(u_vec, r_i)), d_in, pt, bisector)
                for u_vec in u_in
            ]
        rings.append(ring)

    return rings


def _add_face_compat(mesh: Any, pts: Sequence[Vec3]) -> bool:
    if mesh is None or len(pts) < 3:
        return False

    add_fn = getattr(mesh, "add_face", None)
    if not callable(add_fn):
        return False

    qvec_loop = [
        QVector3D(float(p[0]), float(p[1]), float(p[2]))
        for p in pts
    ]

    try:
        face = add_fn(qvec_loop)
        return face is not None and face is not False
    except Exception:
        return False


def _assign_layer_compat(entity: Any, layer_name: str, scene: Any) -> None:
    if not layer_name or entity is None:
        return
    try:
        layers = getattr(scene, "layers", None)
        target_layer = None
        if layers is not None:
            if callable(getattr(layers, "add", None)):
                target_layer = layers.add(layer_name)
            elif hasattr(layers, "__getitem__"):
                try:
                    target_layer = layers[layer_name]
                except Exception:
                    target_layer = None
        if hasattr(entity, "layer"):
            entity.layer = target_layer if target_layer is not None else layer_name
    except Exception:
        pass


def _create_and_register_group(
    scene: Any,
    group_mesh: Any,
    group_name: str,
) -> Any:
    """Create a core.group.Group and register it on the Scene."""
    try:
        from core.group import Group
    except Exception:
        return None

    grp = Group(group_mesh, group_name)

    groups_list = getattr(scene, "groups", None)
    if isinstance(groups_list, list) and grp not in groups_list:
        groups_list.append(grp)

    uid = getattr(grp, "uid", None)
    if uid is not None and callable(getattr(scene, "groups_by_uid", None)):
        try:
            by_uid = scene.groups_by_uid()
            if isinstance(by_uid, dict):
                by_uid[uid] = grp
        except Exception:
            pass

    return grp


def _remove_edges_compat(mesh: Any, edges: Sequence[Any]) -> None:
    """Remove path edges from loose_mesh when moving path into group."""
    if mesh is None or not edges:
        return
    rm_fn = getattr(mesh, "remove_edge", None)
    if not callable(rm_fn):
        return
    for edge in edges:
        try:
            rm_fn(edge)
        except Exception:
            pass


def _emit_tapered_tube_or_pipe(
    mesh: Any,
    path: List[Vec3],
    is_closed: bool,
    start_outer_diam: float,
    start_inner_diam: float,
    end_outer_diam: float,
    end_inner_diam: float,
    segments: int,
    build_inner: bool = True,
    angle_deg: float = 0.0,
) -> int:
    first_dir = _v_norm(_v_sub(path[1], path[0]))
    r_out_start = start_outer_diam / 2.0
    r_in_start = start_inner_diam / 2.0
    r_out_end = end_outer_diam / 2.0
    r_in_end = end_inner_diam / 2.0

    outer_unit_dirs = _unit_polygon_directions(first_dir, segments, cw=False, angle_deg=angle_deg)
    outer_rings = _rings_along_path_with_radius(
        path=path,
        is_closed=is_closed,
        unit_dirs_start=outer_unit_dirs,
        radius_start=r_out_start,
        radius_end=r_out_end,
    )

    created = 0
    span_count = len(outer_rings) if is_closed else len(outer_rings) - 1

    for r in range(span_count):
        ra = outer_rings[r]
        rb = outer_rings[(r + 1) % len(outer_rings)]
        for j in range(segments):
            jn = (j + 1) % segments
            if _add_face_compat(mesh, [ra[j], ra[jn], rb[jn], rb[j]]):
                created += 1

    has_inner = build_inner and ((r_in_start > 1e-9) or (r_in_end > 1e-9))
    if has_inner:
        inner_unit_dirs = _unit_polygon_directions(first_dir, segments, cw=False, angle_deg=angle_deg)
        inner_rings = _rings_along_path_with_radius(
            path=path,
            is_closed=is_closed,
            unit_dirs_start=inner_unit_dirs,
            radius_start=r_in_start,
            radius_end=r_in_end,
        )

        # Parede interna (normais apontando para o interior do furo)
        for r in range(span_count):
            ra = inner_rings[r]
            rb = inner_rings[(r + 1) % len(inner_rings)]
            for j in range(segments):
                jn = (j + 1) % segments
                if _add_face_compat(mesh, [ra[j], rb[j], rb[jn], ra[jn]]):
                    created += 1

        # Tampas anulares nas extremidades (fecha só a espessura da parede, mantendo o furo vazado)
        if not is_closed:
            o_start = outer_rings[0]
            i_start = inner_rings[0]
            if r_in_start > 1e-9:
                for j in range(segments):
                    jn = (j + 1) % segments
                    if _add_face_compat(mesh, [o_start[j], i_start[j], i_start[jn], o_start[jn]]):
                        created += 1
            elif r_out_start > 1e-9:
                if _add_face_compat(mesh, list(reversed(o_start))):
                    created += 1

            o_end = outer_rings[-1]
            i_end = inner_rings[-1]
            if r_in_end > 1e-9:
                for j in range(segments):
                    jn = (j + 1) % segments
                    if _add_face_compat(mesh, [o_end[j], o_end[jn], i_end[jn], i_end[j]]):
                        created += 1
            elif r_out_end > 1e-9:
                if _add_face_compat(mesh, list(o_end)):
                    created += 1

    elif not is_closed:
        # Perfil maciço (sem parede interna): fecha as duas extremidades
        if r_out_start > 1e-9:
            if _add_face_compat(mesh, list(reversed(outer_rings[0]))):
                created += 1
        if r_out_end > 1e-9:
            if _add_face_compat(mesh, list(outer_rings[-1])):
                created += 1

    return created


def _finalize_mesh_geometry(
    mesh: Any,
    smooth_edges: bool = True,
    smooth_angle_deg: float = 30.0,
) -> None:
    if mesh is None:
        return
    weld = getattr(mesh, "weld_coincident", None)
    if callable(weld):
        try:
            weld()
        except Exception:
            pass
    if smooth_edges:
        _smooth_mesh_edges(mesh, max_angle_deg=float(smooth_angle_deg))


# ---------------------------------------------------------------------------
# Parameter Dialog (4 Diameters + Inner Toggle + Segments + Angle + Smooth + Group)
# ---------------------------------------------------------------------------

class _PathSweepDialog(QDialog):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle(tr("Path Sweep Parameters"))
        self.setMinimumWidth(360)

        st = QSettings()
        saved_od_start = st.value(f"{_SETTINGS_PREFIX}/diam_start_outer", 0.110, type=float)
        saved_id_start = st.value(f"{_SETTINGS_PREFIX}/diam_start_inner", 0.100, type=float)
        saved_od_end = st.value(f"{_SETTINGS_PREFIX}/diam_end_outer", 0.110, type=float)
        saved_id_end = st.value(f"{_SETTINGS_PREFIX}/diam_end_inner", 0.100, type=float)
        saved_build_inner = st.value(f"{_SETTINGS_PREFIX}/build_inner", True, type=bool)
        saved_segs = st.value(f"{_SETTINGS_PREFIX}/segments", 24, type=int)
        saved_angle = st.value(f"{_SETTINGS_PREFIX}/angle_deg", 0.0, type=float)
        saved_smooth = st.value(f"{_SETTINGS_PREFIX}/smooth_edges", True, type=bool)
        saved_smooth_angle = st.value(f"{_SETTINGS_PREFIX}/smooth_angle_deg", 30.0, type=float)
        saved_layer = st.value(f"{_SETTINGS_PREFIX}/cline_layer", "XCLINE", type=str)
        saved_in_group = st.value(f"{_SETTINGS_PREFIX}/in_group", True, type=bool)

        layout = QVBoxLayout(self)

        grp_start = QGroupBox(tr("Start Diameters"), self)
        form_start = QFormLayout(grp_start)

        self.sp_od_start = QDoubleSpinBox(grp_start)
        self.sp_od_start.setRange(0.0, 1000.0)
        self.sp_od_start.setDecimals(4)
        self.sp_od_start.setSingleStep(0.01)
        self.sp_od_start.setValue(max(0.0, saved_od_start))
        form_start.addRow(tr("Start outside diameter:"), self.sp_od_start)

        self.sp_id_start = QDoubleSpinBox(grp_start)
        self.sp_id_start.setRange(0.0, 1000.0)
        self.sp_id_start.setDecimals(4)
        self.sp_id_start.setSingleStep(0.01)
        self.sp_id_start.setValue(max(0.0, saved_id_start))
        form_start.addRow(tr("Start inside diameter:"), self.sp_id_start)

        layout.addWidget(grp_start)

        grp_end = QGroupBox(tr("End Diameters"), self)
        form_end = QFormLayout(grp_end)

        self.sp_od_end = QDoubleSpinBox(grp_end)
        self.sp_od_end.setRange(0.0, 1000.0)
        self.sp_od_end.setDecimals(4)
        self.sp_od_end.setSingleStep(0.01)
        self.sp_od_end.setValue(max(0.0, saved_od_end))
        form_end.addRow(tr("End outside diameter:"), self.sp_od_end)

        self.sp_id_end = QDoubleSpinBox(grp_end)
        self.sp_id_end.setRange(0.0, 1000.0)
        self.sp_id_end.setDecimals(4)
        self.sp_id_end.setSingleStep(0.01)
        self.sp_id_end.setValue(max(0.0, saved_id_end))
        form_end.addRow(tr("End inside diameter:"), self.sp_id_end)

        layout.addWidget(grp_end)

        grp_opts = QGroupBox(tr("Section & Path Options"), self)
        opt_form = QFormLayout(grp_opts)

        self.sp_segments = QSpinBox(grp_opts)
        self.sp_segments.setRange(3, 360)
        self.sp_segments.setValue(max(3, saved_segs))
        opt_form.addRow(tr("Number of segments:"), self.sp_segments)

        self.sp_angle = QDoubleSpinBox(grp_opts)
        self.sp_angle.setRange(-360.0, 360.0)
        self.sp_angle.setDecimals(2)
        self.sp_angle.setSingleStep(5.0)
        self.sp_angle.setSuffix("°")
        self.sp_angle.setValue(float(saved_angle))
        opt_form.addRow(tr("Profile rotation angle:"), self.sp_angle)

        self.ck_build_inner = QCheckBox(tr("Build inner wall"), grp_opts)
        self.ck_build_inner.setChecked(saved_build_inner)
        opt_form.addRow("", self.ck_build_inner)

        smooth_row = QWidget(grp_opts)
        smooth_lay = QHBoxLayout(smooth_row)
        smooth_lay.setContentsMargins(0, 0, 0, 0)
        smooth_lay.setSpacing(6)

        self.ck_smooth_edges = QCheckBox(tr("Smooth edges"), smooth_row)
        self.ck_smooth_edges.setChecked(saved_smooth)
        smooth_lay.addWidget(self.ck_smooth_edges)

        self.sp_smooth_angle = QDoubleSpinBox(smooth_row)
        self.sp_smooth_angle.setRange(0.0, 180.0)
        self.sp_smooth_angle.setDecimals(1)
        self.sp_smooth_angle.setSingleStep(1.0)
        self.sp_smooth_angle.setSuffix("°")
        self.sp_smooth_angle.setValue(float(saved_smooth_angle))
        smooth_lay.addWidget(self.sp_smooth_angle, 1)

        opt_form.addRow("", smooth_row)

        self.ed_layer = QLineEdit(grp_opts)
        self.ed_layer.setText(saved_layer)
        self.ed_layer.setPlaceholderText(tr("Blank for none"))
        opt_form.addRow(tr("Path layer name:"), self.ed_layer)

        self.ck_in_group = QCheckBox(tr("Move path into sweep group"), grp_opts)
        self.ck_in_group.setChecked(saved_in_group)
        opt_form.addRow("", self.ck_in_group)

        layout.addWidget(grp_opts)

        note = QLabel(
            tr("Tip: Use 4 segments for square, 6 for hexagonal, or 24+ for circular tubes."),
            self,
        )
        note.setWordWrap(True)
        layout.addWidget(note)

        buttons = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel, self)
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)

        self.ck_build_inner.toggled.connect(self._sync_inner_fields)
        self.ck_smooth_edges.toggled.connect(self._sync_smooth_fields)
        self._sync_inner_fields(self.ck_build_inner.isChecked())
        self._sync_smooth_fields(self.ck_smooth_edges.isChecked())

    def _sync_inner_fields(self, enabled: bool) -> None:
        self.sp_id_start.setEnabled(enabled)
        self.sp_id_end.setEnabled(enabled)

    def _sync_smooth_fields(self, enabled: bool) -> None:
        self.sp_smooth_angle.setEnabled(enabled)

    def values(self) -> Dict[str, Any]:
        return {
            "diam_start_outer": float(self.sp_od_start.value()),
            "diam_start_inner": float(self.sp_id_start.value()),
            "diam_end_outer": float(self.sp_od_end.value()),
            "diam_end_inner": float(self.sp_id_end.value()),
            "build_inner": bool(self.ck_build_inner.isChecked()),
            "segments": int(self.sp_segments.value()),
            "angle_deg": float(self.sp_angle.value()),
            "smooth_edges": bool(self.ck_smooth_edges.isChecked()),
            "smooth_angle_deg": float(self.sp_smooth_angle.value()),
            "cline_layer": self.ed_layer.text().strip(),
            "in_group": bool(self.ck_in_group.isChecked()),
        }


# ---------------------------------------------------------------------------
# Diameter Validation per End
# ---------------------------------------------------------------------------

def _normalize_end_diameters(
    win: Any,
    label: str,
    od: float,
    idiam: float,
    check_inner: bool,
) -> Optional[Tuple[float, float]]:
    if not check_inner:
        if od <= 0.0:
            QMessageBox.warning(
                win,
                tr("Path Sweep"),
                tr("{end}: outside diameter must be greater than zero!").format(end=label),
            )
            return None
        return od, 0.0

    if od <= 0.0 and idiam <= 0.0:
        QMessageBox.warning(
            win,
            tr("Path Sweep"),
            tr("{end}: two zero diameters are not allowed!").format(end=label),
        )
        return None

    if abs(od - idiam) < 1e-9:
        idiam = 0.0
        QMessageBox.information(
            win,
            tr("Path Sweep"),
            tr("{end}: equal diameters are not allowed! Inside diameter is reset to zero.").format(end=label),
        )

    if idiam > od:
        od, idiam = idiam, od
        QMessageBox.information(
            win,
            tr("Path Sweep"),
            tr("{end}: inside diameter cannot be larger than outside diameter! Values were swapped.").format(end=label),
        )

    return od, idiam


# ---------------------------------------------------------------------------
# Public Entry Point
# ---------------------------------------------------------------------------

def run(app, params: Optional[dict] = None) -> None:
    win = getattr(app, "window", None)
    try:
        params = params or {}
        scene = getattr(app, "scene", None)
        if scene is None:
            QMessageBox.warning(
                win,
                tr("Path Sweep"),
                tr("Active scene is unavailable."),
            )
            return

        edges, target_mesh = _collect_selection(scene)

        if not edges:
            QMessageBox.information(
                win,
                tr("Path Sweep"),
                tr("No edges selected to sweep along path."),
            )
            return

        path_pts, is_closed = _chain_joined_edges(edges)

        if "diam_start_outer" not in params and "diam_outer" not in params:
            dlg = _PathSweepDialog(win)
            if dlg.exec() != QDialog.Accepted:
                return
            cfg = dlg.values()

            st = QSettings()
            st.setValue(f"{_SETTINGS_PREFIX}/diam_start_outer", cfg["diam_start_outer"])
            st.setValue(f"{_SETTINGS_PREFIX}/diam_start_inner", cfg["diam_start_inner"])
            st.setValue(f"{_SETTINGS_PREFIX}/diam_end_outer", cfg["diam_end_outer"])
            st.setValue(f"{_SETTINGS_PREFIX}/diam_end_inner", cfg["diam_end_inner"])
            st.setValue(f"{_SETTINGS_PREFIX}/build_inner", cfg["build_inner"])
            st.setValue(f"{_SETTINGS_PREFIX}/segments", cfg["segments"])
            st.setValue(f"{_SETTINGS_PREFIX}/angle_deg", cfg["angle_deg"])
            st.setValue(f"{_SETTINGS_PREFIX}/smooth_edges", cfg["smooth_edges"])
            st.setValue(f"{_SETTINGS_PREFIX}/smooth_angle_deg", cfg["smooth_angle_deg"])
            st.setValue(f"{_SETTINGS_PREFIX}/cline_layer", cfg["cline_layer"])
            st.setValue(f"{_SETTINGS_PREFIX}/in_group", cfg["in_group"])
        else:
            fallback_od = float(params.get("diam_outer", 0.110))
            fallback_id = float(params.get("diam_inner", 0.100))
            cfg = {
                "diam_start_outer": float(params.get("diam_start_outer", fallback_od)),
                "diam_start_inner": float(params.get("diam_start_inner", fallback_id)),
                "diam_end_outer": float(params.get("diam_end_outer", fallback_od)),
                "diam_end_inner": float(params.get("diam_end_inner", fallback_id)),
                "build_inner": bool(params.get("build_inner", True)),
                "segments": int(params.get("segments", 24)),
                "angle_deg": float(params.get("angle_deg", 0.0)),
                "smooth_edges": bool(params.get("smooth_edges", True)),
                "smooth_angle_deg": float(
                    params.get("smooth_angle_deg", params.get("smooth_angle", 30.0))
                ),
                "cline_layer": str(params.get("cline_layer", "XCLINE")).strip(),
                "in_group": bool(params.get("in_group", True)),
            }

        build_inner = bool(cfg.get("build_inner", True))

        norm_start = _normalize_end_diameters(
            win,
            tr("Start"),
            cfg["diam_start_outer"],
            cfg["diam_start_inner"],
            check_inner=build_inner,
        )
        if norm_start is None:
            return
        od_start, id_start = norm_start

        norm_end = _normalize_end_diameters(
            win,
            tr("End"),
            cfg["diam_end_outer"],
            cfg["diam_end_inner"],
            check_inner=build_inner,
        )
        if norm_end is None:
            return
        od_end, id_end = norm_end

        segments = max(3, int(cfg["segments"]))
        angle_deg = float(cfg.get("angle_deg", 0.0))
        smooth_edges = bool(cfg.get("smooth_edges", True))
        smooth_angle_deg = float(cfg.get("smooth_angle_deg", 30.0))
        cline_layer = cfg["cline_layer"]
        in_group = cfg["in_group"]

        has_any_inner = build_inner and ((id_start > 1e-9) or (id_end > 1e-9))
        n_spans = len(path_pts) if is_closed else len(path_pts) - 1
        est_tris = segments * n_spans * (4 if has_any_inner else 2)
        if est_tris > MAX_TRIANGLES:
            QMessageBox.warning(
                win,
                tr("Path Sweep"),
                tr(
                    "About {n} triangles exceed the safe limit of {max}. "
                    "Reduce segments or simplify the path."
                ).format(n=f"{est_tris:,}", max=f"{MAX_TRIANGLES:,}"),
            )
            return

        if target_mesh is None:
            QMessageBox.critical(
                win,
                tr("Path Sweep"),
                tr("Active scene mesh is unavailable."),
            )
            return

        created_count = [0]

        def mutate(scene_):
            loose = getattr(scene_, "loose_mesh", None) or target_mesh
            grp_name = (
                f"OD={od_start:g}->{od_end:g} ID={id_start:g}->{id_end:g}"
                if has_any_inner
                else f"D={od_start:g}->{od_end:g}"
            )

            if in_group:
                try:
                    from core.group import Mesh as GroupMesh
                    dest_mesh = GroupMesh()
                except Exception:
                    dest_mesh = loose

                created_count[0] = _emit_tapered_tube_or_pipe(
                    mesh=dest_mesh,
                    path=path_pts,
                    is_closed=is_closed,
                    start_outer_diam=od_start,
                    start_inner_diam=id_start,
                    end_outer_diam=od_end,
                    end_inner_diam=id_end,
                    segments=segments,
                    build_inner=build_inner,
                    angle_deg=angle_deg,
                )
                _finalize_mesh_geometry(
                    dest_mesh,
                    smooth_edges=smooth_edges,
                    smooth_angle_deg=smooth_angle_deg,
                )

                if cline_layer:
                    for edge in edges:
                        _assign_layer_compat(edge, cline_layer, scene_)

                _create_and_register_group(scene_, dest_mesh, grp_name)
                _remove_edges_compat(loose, edges)
            else:
                created_count[0] = _emit_tapered_tube_or_pipe(
                    mesh=loose,
                    path=path_pts,
                    is_closed=is_closed,
                    start_outer_diam=od_start,
                    start_inner_diam=id_start,
                    end_outer_diam=od_end,
                    end_inner_diam=id_end,
                    segments=segments,
                    build_inner=build_inner,
                    angle_deg=angle_deg,
                )
                _finalize_mesh_geometry(
                    loose,
                    smooth_edges=smooth_edges,
                    smooth_angle_deg=smooth_angle_deg,
                )

                if cline_layer:
                    for edge in edges:
                        _assign_layer_compat(edge, cline_layer, scene_)

            return created_count[0]

        from core.history import SnapshotImport

        viewport = getattr(app, "viewport", None)
        history = getattr(viewport, "history", None) if viewport is not None else None
        if history is not None and callable(getattr(history, "execute", None)):
            history.execute(SnapshotImport(mutate))
        else:
            mutate(scene)

        notify = getattr(viewport, "notify_scene_changed", None) if viewport is not None else None
        if callable(notify):
            notify()
        if hasattr(scene, "version"):
            scene.version += 1

        QMessageBox.information(
            win,
            tr("Path Sweep"),
            tr("Sweep completed: {n} face(s) generated.").format(n=created_count[0]),
        )
    except Exception as exc:
        traceback.print_exc()
        QMessageBox.critical(
            win,
            tr("Path Sweep"),
            tr("Error during sweep: {e}").format(e=exc),
        )