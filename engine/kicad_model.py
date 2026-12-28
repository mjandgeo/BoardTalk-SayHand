# -*- coding: utf-8 -*-
"""Minimal KiCad 7-9 `.kicad_pcb` / `.kicad_sch` reader used by BoardTalk.

Only the standard library is used.  The PCB reader extracts:
  - board outline (Edge.Cuts graphics) and bounding box
  - footprints / components with properties, position, layer, rotation, pads and nets
  - tracks (segments), vias
  - net statistics (pin count, track length, layers, vias)
  - title block and basic metrics

The board model is deliberately render-oriented (millimetres, same coordinates
as the KiCad file) and small enough to ship as one JSON per board.
"""
from __future__ import annotations

import math
import re

_TOKEN_RE = re.compile(r'\(|\)|"(?:\\.|[^"\\])*"|[^\s()]+')


def _unescape(s: str) -> str:
    out = []
    i = 0
    while i < len(s):
        c = s[i]
        if c == "\\" and i + 1 < len(s):
            n = s[i + 1]
            out.append({"n": "\n", "t": "\t", "r": "\r", '"': '"', "\\": "\\"}.get(n, n))
            i += 2
        else:
            out.append(c)
            i += 1
    return "".join(out)


def parse_sexpr(text: str):
    """Parse one S-expression document into nested lists of strings."""
    stack = []
    root = None
    for m in _TOKEN_RE.finditer(text):
        tok = m.group(0)
        if tok == "(":
            new = []
            if stack:
                stack[-1].append(new)
            if root is None:
                root = new
            stack.append(new)
        elif tok == ")":
            if stack:
                stack.pop()
        else:
            if tok.startswith('"'):
                val = _unescape(tok[1:-1])
            else:
                val = tok
            if stack:
                stack[-1].append(val)
    return root


def children(node, name):
    return [c for c in node if isinstance(c, list) and c and c[0] == name]


def first_child(node, name):
    for c in node:
        if isinstance(c, list) and c and c[0] == name:
            return c
    return None


def num(x, default=0.0):
    try:
        return float(x)
    except Exception:
        return default


def _rot(dx, dy, deg):
    """Rotate a footprint-local offset into board coordinates (KiCad convention)."""
    if not deg:
        return dx, dy
    a = math.radians(deg)
    ca, sa = math.cos(a), math.sin(a)
    # KiCad stores angles counter-clockwise on a Y-down canvas.
    return dx * ca + dy * sa, -dx * sa + dy * ca


def _polygon_bbox(points):
    if not points:
        return None
    xs = [p[0] for p in points]
    ys = [p[1] for p in points]
    return [min(xs), min(ys), max(xs), max(ys)]


def _net_name(node):
    """Return (code, name) from `(net 1 "GND")`."""
    if not node or len(node) < 2:
        return None, None
    code = None
    name = ""
    for v in node[1:]:
        if isinstance(v, str) and not name and not re.fullmatch(r"-?\d+", v):
            name = v
        elif isinstance(v, str) and code is None:
            try:
                code = int(v)
            except Exception:
                pass
    return code, name


def _pad_shape(pad):
    parts = [x for x in pad if isinstance(x, str)]
    # (pad "1" smd rect ...)
    ptype = parts[2] if len(parts) > 2 else ""
    shape = parts[3] if len(parts) > 3 else "rect"
    return ptype, shape


def read_pcb(path: str) -> dict:
    text = open(path, "r", encoding="utf-8", errors="replace").read()
    root = parse_sexpr(text)
    if not root or root[0] != "kicad_pcb":
        raise ValueError("not a kicad_pcb file: " + path)

    net_table = {}
    for n in children(root, "net"):
        code, name = _net_name(n)
        if code is not None:
            net_table[code] = name or ""

    def net_label(code, fallback=""):
        if code is None:
            return ""
        return net_table.get(code, fallback or "")

    tb = first_child(root, "title_block")
    title_block = {}
    if tb:
        for key in ("title", "date", "rev", "company", "comment"):
            vals = [c[1] for c in children(tb, key) if len(c) > 1]
            if vals:
                title_block[key] = vals[0] if key != "comment" else vals

    layers_node = first_child(root, "layers")
    layers = []
    if layers_node:
        for c in layers_node:
            if isinstance(c, list) and len(c) >= 2:
                layers.append({"id": c[0], "name": c[1], "type": c[2] if len(c) > 2 else ""})

    # ---- footprints ---------------------------------------------------------
    components = []
    net_pins = {}

    for fp in children(root, "footprint") + children(root, "module"):
        fp_lib = fp[1] if len(fp) > 1 and isinstance(fp[1], str) else ""
        at = first_child(fp, "at")
        fx, fy, frot = 0.0, 0.0, 0.0
        if at:
            fx = num(at[1]) if len(at) > 1 else 0.0
            fy = num(at[2]) if len(at) > 2 else 0.0
            frot = num(at[3]) if len(at) > 3 else 0.0
        layer_node = first_child(fp, "layer")
        layer = layer_node[1] if layer_node and len(layer_node) > 1 else "F.Cu"
        props = {}
        for pr in children(fp, "property"):
            if len(pr) >= 3:
                props[pr[1]] = pr[2]
        # Legacy fp_text reference / value
        for t in children(fp, "fp_text"):
            if len(t) >= 3:
                if t[1] == "reference":
                    props.setdefault("Reference", t[2])
                elif t[1] == "value":
                    props.setdefault("Value", t[2])
        ref = props.get("Reference", "")
        val = props.get("Value", "")
        descr_node = first_child(fp, "descr")
        descr = props.get("Description") or (descr_node[1] if descr_node and len(descr_node) > 1 else "")
        attrs = []
        attr = first_child(fp, "attr")
        if attr:
            attrs = [x for x in attr[1:] if isinstance(x, str)]
        sheetfile = ""
        sheetname = ""
        for propname, key in (("Sheetfile", "sheetfile"), ("Sheetname", "sheetname")):
            if propname in props:
                if key == "sheetfile":
                    sheetfile = props[propname]
                else:
                    sheetname = props[propname]

        pads = []
        for pad in children(fp, "pad"):
            if len(pad) < 4:
                continue
            pnum = pad[1] if isinstance(pad[1], str) else ""
            ptype, pshape = _pad_shape(pad)
            pat = first_child(pad, "at")
            lx = num(pat[1]) if pat and len(pat) > 1 else 0.0
            ly = num(pat[2]) if pat and len(pat) > 2 else 0.0
            prot = num(pat[3]) if pat and len(pat) > 3 else 0.0
            ox, oy = _rot(lx, ly, frot)
            px, py = fx + ox, fy + oy
            sz = first_child(pad, "size")
            pw = num(sz[1]) if sz and len(sz) > 1 else 0.0
            ph = num(sz[2]) if sz and len(sz) > 2 else pw
            net_node = first_child(pad, "net")
            ncode, nname = _net_name(net_node)
            if ncode is None and net_node and len(net_node) > 1:
                # (net "name") without code
                nname = net_node[1] if isinstance(net_node[1], str) else ""
            nname = net_label(ncode) if ncode is not None else (nname or "")
            drill_node = first_child(pad, "drill")
            drill = 0.0
            if drill_node and len(drill_node) > 1 and isinstance(drill_node[1], str):
                drill = num(drill_node[1])
            layers_node2 = first_child(pad, "layers")
            player = "F.Cu"
            if layers_node2:
                ll = [x for x in layers_node2[1:] if isinstance(x, str)]
                if any(x.startswith("B.") for x in ll) and not any(x.startswith("F.") for x in ll):
                    player = "B.Cu"
            pads.append({
                "num": pnum, "type": ptype, "shape": pshape,
                "x": round(px, 3), "y": round(py, 3), "rot": round((frot + prot) % 360, 2),
                "w": round(pw, 3), "h": round(ph, 3), "drill": drill,
                "layer": player, "net": nname,
            })
            if nname:
                net_pins.setdefault(nname, []).append({"ref": ref, "pad": pnum})

        comp_nets = sorted({p["net"] for p in pads if p["net"]})
        components.append({
            "ref": ref, "value": val, "footprint": props.get("Footprint") or fp_lib,
            "lib_footprint": fp_lib, "x": round(fx, 3), "y": round(fy, 3),
            "rot": round(frot % 360, 2), "layer": layer, "descr": descr,
            "attrs": attrs, "sheetfile": sheetfile, "sheetname": sheetname,
            "pads": pads, "nets": comp_nets,
        })

    # ---- tracks / vias ------------------------------------------------------
    tracks = []
    for seg in children(root, "segment"):
        s = first_child(seg, "start")
        e = first_child(seg, "end")
        if not s or not e:
            continue
        w = first_child(seg, "width")
        lay = first_child(seg, "layer")
        nn = first_child(seg, "net")
        code, nname = _net_name(nn)
        nname = net_label(code) if code is not None else (nname or "")
        tracks.append({
            "layer": lay[1] if lay and len(lay) > 1 else "",
            "net": nname,
            "x1": round(num(s[1]), 3), "y1": round(num(s[2]), 3),
            "x2": round(num(e[1]), 3), "y2": round(num(e[2]), 3),
            "w": round(num(w[1]), 3) if w and len(w) > 1 else 0.25,
        })
    # arcs tracks (KiCad stores (arc (start..)(mid..)(end..)) in pcb tracks too)
    for arc in children(root, "arc"):
        if first_child(arc, "start") and first_child(arc, "end"):
            s = first_child(arc, "start")
            e = first_child(arc, "end")
            m = first_child(arc, "mid")
            w = first_child(arc, "width")
            lay = first_child(arc, "layer")
            nn = first_child(arc, "net")
            code, nname = _net_name(nn)
            nname = net_label(code) if code is not None else (nname or "")
            tracks.append({
                "layer": lay[1] if lay and len(lay) > 1 else "", "net": nname,
                "x1": round(num(s[1]), 3), "y1": round(num(s[2]), 3),
                "x2": round(num(e[1]), 3), "y2": round(num(e[2]), 3),
                "mx": round(num(m[1]), 3) if m and len(m) > 1 else None,
                "my": round(num(m[2]), 3) if m and len(m) > 2 else None,
                "w": round(num(w[1]), 3) if w and len(w) > 1 else 0.25,
                "arc": True,
            })

    vias = []
    for v in children(root, "via"):
        at = first_child(v, "at")
        sz = first_child(v, "size")
        dr = first_child(v, "drill")
        nn = first_child(v, "net")
        code, nname = _net_name(nn)
        nname = net_label(code) if code is not None else (nname or "")
        vias.append({
            "x": round(num(at[1]), 3) if at and len(at) > 1 else 0.0,
            "y": round(num(at[2]), 3) if at and len(at) > 2 else 0.0,
            "size": round(num(sz[1]), 3) if sz and len(sz) > 1 else 0.6,
            "drill": round(num(dr[1]), 3) if dr and len(dr) > 1 else 0.3,
            "net": nname,
        })

    # ---- board outline ------------------------------------------------------
    edge_lines = []
    for gl in children(root, "gr_line"):
        lay = first_child(gl, "layer")
        if lay and len(lay) > 1 and lay[1] == "Edge.Cuts":
            s = first_child(gl, "start")
            e = first_child(gl, "end")
            if s and e:
                edge_lines.append([num(s[1]), num(s[2]), num(e[1]), num(e[2])])
    for gr in children(root, "gr_rect"):
        lay = first_child(gr, "layer")
        if lay and len(lay) > 1 and lay[1] == "Edge.Cuts":
            s = first_child(gr, "start")
            e = first_child(gr, "end")
            if s and e:
                x1, y1, x2, y2 = num(s[1]), num(s[2]), num(e[1]), num(e[2])
                edge_lines += [[x1, y1, x2, y1], [x2, y1, x2, y2], [x2, y2, x1, y2], [x1, y2, x1, y1]]
    # KiCad 9 rounded board corners: (gr_arc (start ..) (mid ..) (end ..) (layer "Edge.Cuts"))
    def _arc_pts(sx, sy, mx, my, ex, ey, n=10):
        # circumcenter of three points
        d = 2 * (sx * (my - ey) + mx * (ey - sy) + ex * (sy - my))
        if abs(d) < 1e-9:
            return [(sx, sy), (ex, ey)]
        ux = ((sx * sx + sy * sy) * (my - ey) + (mx * mx + my * my) * (ey - sy) + (ex * ex + ey * ey) * (sy - my)) / d
        uy = ((sx * sx + sy * sy) * (ex - mx) + (mx * mx + my * my) * (sx - ex) + (ex * ex + ey * ey) * (mx - sx)) / d
        r = math.hypot(sx - ux, sy - uy)
        a0 = math.atan2(sy - uy, sx - ux)
        am = math.atan2(my - uy, mx - ux)
        a1 = math.atan2(ey - uy, ex - ux)
        # choose direction that passes through the mid angle
        def norm(a):
            while a < 0:
                a += 2 * math.pi
            return a % (2 * math.pi)
        # try counter-clockwise sweep from a0 to a1
        sweep = (a1 - a0) % (2 * math.pi)
        mid_sweep = (am - a0) % (2 * math.pi)
        if mid_sweep > sweep:
            sweep = sweep - 2 * math.pi  # go clockwise instead
        pts = []
        for i in range(n + 1):
            a = a0 + sweep * i / n
            pts.append((ux + r * math.cos(a), uy + r * math.sin(a)))
        return pts

    for ga in children(root, "gr_arc"):
        lay = first_child(ga, "layer")
        if lay and len(lay) > 1 and lay[1] == "Edge.Cuts":
            s = first_child(ga, "start")
            m = first_child(ga, "mid")
            e = first_child(ga, "end")
            if s and m and e:
                pts = _arc_pts(num(s[1]), num(s[2]), num(m[1]), num(m[2]), num(e[1]), num(e[2]))
                for i in range(len(pts) - 1):
                    edge_lines.append([pts[i][0], pts[i][1], pts[i + 1][0], pts[i + 1][1]])

    # KiCad 9 may put board outline as gr_poly
    for gp in children(root, "gr_poly"):
        lay = first_child(gp, "layer")
        if lay and len(lay) > 1 and lay[1] == "Edge.Cuts":
            pts = first_child(gp, "pts")
            if pts:
                xy = [(num(p[1]), num(p[2])) for p in children(pts, "xy")]
                for i in range(len(xy)):
                    a = xy[i]
                    b = xy[(i + 1) % len(xy)]
                    edge_lines.append([a[0], a[1], b[0], b[1]])

    # chain edge segments into an ordered polygon for nice rendering
    outline = []
    if edge_lines:
        # build adjacency by rounded endpoint key
        def key(x, y):
            return (round(x, 2), round(y, 2))
        adj = {}
        for x1, y1, x2, y2 in edge_lines:
            adj.setdefault(key(x1, y1), []).append((key(x2, y2), x2, y2))
        start = None
        for k, v in adj.items():
            if len(v) == 1:
                start = k
                break
        if start is None:
            start = next(iter(adj))
        pts = []
        cur = start
        seen = set()
        while cur is not None and len(pts) < 20000:
            pts.append([round(cur[0], 3), round(cur[1], 3)])
            nxt = None
            for cand in adj.get(cur, []):
                edge_id = (cur, cand[0])
                if edge_id not in seen:
                    seen.add(edge_id)
                    nxt = cand
                    break
            cur = (nxt[0]) if nxt else None
        outline = pts

    # ---- zones --------------------------------------------------------------
    zones = []
    for z in children(root, "zone"):
        nn = first_child(z, "net")
        nname = nn[1] if nn and len(nn) > 1 else ""
        ncode, nlabel = _net_name(nn)
        if ncode is not None:
            nname = net_label(ncode) or nname
        lay = first_child(z, "layer")
        lay2 = first_child(z, "layers")
        zl = []
        if lay and len(lay) > 1:
            zl.append(lay[1])
        if lay2:
            zl += [x for x in lay2[1:] if isinstance(x, str)]
        poly = first_child(z, "polygon")
        pts = []
        if poly:
            pts_n = first_child(poly, "pts")
            if pts_n:
                pts = [[round(num(p[1]), 2), round(num(p[2]), 2)] for p in children(pts_n, "xy")]
        zbbox = _polygon_bbox(pts)
        zones.append({"net": nname, "layers": zl, "points": pts, "bbox": zbbox, "points_n": len(pts)})

    # ---- aggregate net statistics ------------------------------------------
    net_stats = {}
    for name, pins in net_pins.items():
        net_stats[name] = {"name": name, "pins": pins, "tracks_count": 0, "length_mm": 0.0, "layers": [], "vias": 0}
    for t in tracks:
        n = t["net"] or ""
        st = net_stats.setdefault(n, {"name": n, "pins": [], "tracks_count": 0, "length_mm": 0.0, "layers": [], "vias": 0})
        st["tracks_count"] += 1
        if "arc" in t and t.get("mx") is not None:
            # approximate arc length by chord + sagitta; fine for stats
            d = math.hypot(t["x2"] - t["x1"], t["y2"] - t["y1"])
            st["length_mm"] += d * 1.03
        else:
            st["length_mm"] += math.hypot(t["x2"] - t["x1"], t["y2"] - t["y1"])
        if t["layer"] and t["layer"] not in st["layers"]:
            st["layers"].append(t["layer"])
    for v in vias:
        n = v["net"] or ""
        st = net_stats.setdefault(n, {"name": n, "pins": [], "tracks_count": 0, "length_mm": 0.0, "layers": [], "vias": 0})
        st["vias"] += 1

    nets = []
    for name in sorted(net_stats.keys(), key=lambda s: (s == "", s)):
        st = net_stats[name]
        st["length_mm"] = round(st["length_mm"], 2)
        st["layers"] = sorted(st["layers"])
        nets.append(st)

    # board bounds from outline or all geometry
    all_pts = []
    for l in edge_lines:
        all_pts += [[l[0], l[1]], [l[2], l[3]]]
    if not all_pts:
        for c in components:
            all_pts.append([c["x"], c["y"]])
        for p in [p for c in components for p in c["pads"]]:
            all_pts.append([p["x"], p["y"]])
    bounds = _polygon_bbox(all_pts) or [0, 0, 100, 100]
    size = {"w": round(bounds[2] - bounds[0], 3), "h": round(bounds[3] - bounds[1], 3)}

    # component category / basic role (curated enrichment happens in build_models)
    total_len = sum(t["length_mm"] for t in nets if t["name"])
    stats = {
        "footprints": len(components),
        "components_populated": len([c for c in components if c["ref"]]),
        "nets": len([n for n in nets if n["name"]]),
        "pads": sum(len(c["pads"]) for c in components),
        "tracks": len(tracks),
        "track_length_mm": round(total_len, 1),
        "vias": len(vias),
        "zones": len(zones),
        "board_area_mm2": round(size["w"] * size["h"], 1),
    }

    return {
        "title_block": title_block,
        "layers": [l["name"] for l in layers],
        "size_mm": size,
        "bounds": [round(b, 3) for b in bounds],
        "outline": outline,
        "outline_segments": [[round(v, 3) for v in l] for l in edge_lines],
        "components": components,
        "nets": nets,
        "tracks": tracks,
        "vias": vias,
        "zones": zones,
        "stats": stats,
    }


def summarize(model: dict):
    return {
        "size_mm": model["size_mm"],
        "stats": model["stats"],
        "top_nets": [(n["name"], len(n["pins"]), n["tracks_count"], n["length_mm"], n["vias"]) for n in sorted(model["nets"], key=lambda x: -len(x["pins"]))[:12]],
    }


if __name__ == "__main__":
    import sys, json
    if len(sys.argv) < 2:
        print("usage: kicad_model.py <file.kicad_pcb>")
        raise SystemExit(2)
    m = read_pcb(sys.argv[1])
    print(json.dumps(summarize(m), ensure_ascii=False, indent=1))
    print("\nComponents:")
    for c in m["components"]:
        print(" ", c["ref"], "|", c["value"], "|", c["footprint"], "|", c["x"], c["y"], c["rot"], c["layer"], "| nets:", len(c["nets"]))
