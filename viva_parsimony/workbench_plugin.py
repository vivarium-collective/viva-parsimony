"""The ``parsimony-3d`` workbench plugin.

Surfaces every saved 3D packed-cell scene in the workspace in one roomy rail
page. The page lists all packs (study + name + placed-count) and, on select,
embeds the bundled parsimony three.js viewer full-area via the workbench's
generic contributed-viewer route, replacing the per-study 640px embeds on the
Analyses tab.

The plugin re-uses the workspace's existing 3D surface rather than inventing a
new one: its ``GET /packs`` route mirrors core's
``GET /api/saved-visualizations`` discovery
(:func:`vivarium_workbench.lib.saved_visualizations.build_saved_visualizations`)
— the same ``studies/<study>/viz/3d/*.pack.json`` scan, the same root-relative
``pack_url``/``meta_url`` construction, and the same ``n_placed`` summed from the
``.meta.json`` ingredient counts — so a pack the Analyses tab shows is exactly a
pack this gallery shows, at the same URL.

``scan_packs`` is pure (stdlib only): it never imports fastapi or
vivarium_workbench, so ``import viva_parsimony`` (and the package's tests) work
without the workbench installed. The fastapi router and the
:class:`WorkbenchPlugin` subclass are built under guarded lazy imports — the
entry-point is only ever loaded inside a running workbench, where both are
present.

Entry-point (declared in ``pyproject.toml`` — the canonical, non-shim path, as
this module lives at ``viva_parsimony/workbench_plugin.py``)::

    parsimony-3d = "viva_parsimony.workbench_plugin:ParsimonyViewerPlugin"
"""
from __future__ import annotations

import json
from pathlib import Path
from typing import List

# ---------------------------------------------------------------------------
# Pure discovery — no fastapi / vivarium_workbench import, so this is importable
# and testable without the workbench.
# ---------------------------------------------------------------------------

#: The 3D viewer bundle ships inside this import package (``<pkg>/viewer/``); the
#: workbench serves it at ``/contributed-viewer/<pkg>/``.
VIEWER_PACKAGE = "viva_parsimony"


def scan_packs(ws_root) -> List[dict]:
    """Discover every saved 3D pack across the workspace.

    Mirrors core's saved-visualizations scan: walk each
    ``studies/<study>/viz/3d/*.pack.json`` (flat, investigation-nested, and
    ``workspace/studies/...`` layouts are all covered by the recursive glob),
    and return, per pack, the same shape core returns::

        {study, name, pack_url, meta_url, n_placed, created}

    - ``pack_url`` / ``meta_url`` are root-relative (``"/" + path-relative-to-
      ws_root``), so they match the URL the workbench already serves the pack at.
    - ``n_placed`` is summed from the ``.meta.json`` sidecar's ingredient
      ``count`` values (``None`` when there is no/invalid sidecar).
    - ``created`` is the pack file's mtime as an int.

    Pure (no socket I/O, no workbench import). ``ws_root`` is the workspace root.
    """
    ws_root = Path(ws_root)
    out: List[dict] = []
    # A pack is a direct child of a ``viz/3d`` directory, anywhere under the
    # workspace. That matches core's ``study_dir/viz/3d/*.pack.json`` for the
    # flat, investigation-nested, and workspace/-prefixed study layouts.
    for pack in ws_root.glob("**/viz/3d/*.pack.json"):
        if not pack.is_file():
            continue
        try:
            rel = pack.relative_to(ws_root).as_posix()
        except ValueError:
            continue
        # pack -> .../viz/3d ; parents[2] is the study directory.
        study = pack.parents[2].name
        name = pack.name[: -len(".pack.json")]

        meta = pack.with_name(pack.name.replace(".pack.json", ".meta.json"))
        meta_url = None
        n_placed = None
        if meta.is_file():
            try:
                meta_url = "/" + meta.relative_to(ws_root).as_posix()
            except ValueError:
                meta_url = None
            try:
                md = json.loads(meta.read_text(encoding="utf-8"))
                ing = md.get("ingredients") or {}
                total = sum(
                    int(v.get("count", 0))
                    for v in ing.values()
                    if isinstance(v, dict)
                )
                n_placed = total or None
            except Exception:
                n_placed = None

        try:
            created = int(pack.stat().st_mtime)
        except Exception:
            created = None

        out.append({
            "study": study,
            "name": name,
            "pack_url": "/" + rel,
            "meta_url": meta_url,
            "n_placed": n_placed,
            "created": created,
        })

    out.sort(key=lambda p: (p["study"], p["name"]))
    return out


def packs_payload(ws_root) -> dict:
    """The ``GET /packs`` response, as a pure function (no fastapi) so the workbench
    publisher can bake it into an offline bundle via ``reg.snapshot``."""
    found = scan_packs(ws_root)
    return {"packs": found, "viewer_package": VIEWER_PACKAGE, "count": len(found)}


# ---------------------------------------------------------------------------
# FastAPI router — built only when fastapi + the workbench deps are importable.
# ---------------------------------------------------------------------------

router = None
try:  # pragma: no cover - exercised only inside a running workbench
    from fastapi import APIRouter, Depends
    from vivarium_workbench.api.deps import get_workspace

    router = APIRouter(tags=["Parsimony 3D"])

    @router.get("/packs", summary="List every saved 3D packed-cell scene in the workspace")
    def packs(ws: Path = Depends(get_workspace)) -> dict:
        """Every 3D pack across the workspace, for the Parsimony 3D gallery.

        Mirrors ``GET /api/saved-visualizations`` discovery; each entry's
        ``pack_url`` is the same URL the workbench serves the pack at, ready to
        drop into ``/contributed-viewer/<pkg>/index.html?file=<pack_url>``.
        """
        return packs_payload(ws)
except Exception:  # fastapi / workbench not installed — API disabled, import still works
    router = None


# ---------------------------------------------------------------------------
# The plugin object. The entry-point loads this inside the workbench, where
# WorkbenchPlugin is importable.
# ---------------------------------------------------------------------------

try:  # pragma: no cover - exercised only inside a running workbench
    from vivarium_workbench.plugins import WorkbenchPlugin as _Base
except Exception:
    _Base = object  # type: ignore[assignment,misc]


class ParsimonyViewerPlugin(_Base):
    """Register the parsimony-3d gallery page + its ``/packs`` API."""

    name = "parsimony-3d"

    def register(self, reg) -> None:
        if router is not None:
            reg.api_router(router)              # -> /api/plugins/parsimony-3d/*
        reg.static_dir("static")               # -> /plugins/parsimony-3d/*
        reg.ui("static/plugin.json")           # the 3D Cells rail page
        # Offline snapshot: in a published (read-only) bundle there is no live backend,
        # so the gallery's ctx.api('/packs') would 404 and the 3D viewer assets would be
        # missing. Bake the /packs listing, stage the pack data it references, and stage
        # the 3D viewer bundle so the gallery works offline. hasattr-guarded for back-compat
        # with workbenches that predate reg.snapshot.
        if hasattr(reg, "snapshot"):
            reg.snapshot(
                routes={"/packs": packs_payload},
                asset_globs=[
                    "**/viz/3d/*.pack.json",
                    "**/viz/3d/*.meta.json",
                    # Stage only the two coarsest LOD tiers (lod0+lod1). A full LOD set is
                    # ~700MB+ for a dense scene (lod3 alone dominates) — far too heavy for a
                    # static bundle / GitHub Pages. The viewer is demand-driven and fail-soft:
                    # when it wants a finer LOD that is not staged it rejects that one load and
                    # keeps the coarser mesh (or its sphere placeholder), so the scene renders
                    # in coarse->medium detail offline with no errors; only deep-zoom crispness
                    # is lost. Finer tiers remain available on the live backend.
                    "**/viz/3d/meshes/*.lod0.obj",
                    "**/viz/3d/meshes/*.lod1.obj",
                ],
                viewer_packages=[VIEWER_PACKAGE],
            )
