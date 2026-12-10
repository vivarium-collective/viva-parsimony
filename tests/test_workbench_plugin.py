"""Tests for the parsimony-3d workbench plugin's pack-discovery scan.

The scan mirrors vivarium-workbench's core ``GET /api/saved-visualizations``
discovery (``lib/saved_visualizations.build_saved_visualizations``): it walks
every ``studies/<study>/viz/3d/*.pack.json`` across the workspace (flat,
investigation-nested, and ``workspace/studies/...`` layouts), builds
root-relative ``pack_url``/``meta_url`` and sums ``n_placed`` from the
``.meta.json`` sidecar's ingredient counts.

These exercise the pure ``scan_packs`` function directly, so they need neither
fastapi nor vivarium_workbench installed (the class/route wiring is kept thin
and only imported by the workbench at runtime).
"""
from __future__ import annotations

import json

from viva_parsimony.workbench_plugin import (
    ParsimonyViewerPlugin,
    VIEWER_PACKAGE,
    packs_payload,
    scan_packs,
)


def _write_pack(viz3d, name, counts):
    viz3d.mkdir(parents=True, exist_ok=True)
    (viz3d / f"{name}.pack.json").write_text(
        json.dumps({"instances": []}), encoding="utf-8"
    )
    (viz3d / f"{name}.meta.json").write_text(
        json.dumps({"ingredients": {k: {"count": v} for k, v in counts.items()}}),
        encoding="utf-8",
    )


def test_scan_finds_all_packs_across_studies(tmp_path):
    _write_pack(tmp_path / "studies" / "alpha" / "viz" / "3d", "scene1",
                {"ribosome": 10, "rnap": 5})
    _write_pack(tmp_path / "studies" / "beta" / "viz" / "3d", "scene2",
                {"polymerase": 7})

    packs = scan_packs(tmp_path)

    assert len(packs) == 2
    assert {p["study"] for p in packs} == {"alpha", "beta"}
    by_name = {p["name"]: p for p in packs}

    s1 = by_name["scene1"]
    assert s1["study"] == "alpha"
    assert s1["pack_url"] == "/studies/alpha/viz/3d/scene1.pack.json"
    assert s1["meta_url"] == "/studies/alpha/viz/3d/scene1.meta.json"
    assert s1["n_placed"] == 15
    assert isinstance(s1["created"], int)

    s2 = by_name["scene2"]
    assert s2["pack_url"] == "/studies/beta/viz/3d/scene2.pack.json"
    assert s2["n_placed"] == 7


def test_scan_handles_workspace_prefixed_layout(tmp_path):
    # Some workspaces nest studies under a top-level ``workspace/`` dir, served
    # at /workspace/studies/... — the pack_url must carry that prefix verbatim.
    _write_pack(tmp_path / "workspace" / "studies" / "gamma" / "viz" / "3d",
                "scene3", {"a": 3})

    packs = scan_packs(tmp_path)

    assert len(packs) == 1
    p = packs[0]
    assert p["study"] == "gamma"
    assert p["pack_url"] == "/workspace/studies/gamma/viz/3d/scene3.pack.json"
    assert p["n_placed"] == 3


def test_scan_missing_or_bad_meta_is_tolerated(tmp_path):
    viz3d = tmp_path / "studies" / "delta" / "viz" / "3d"
    viz3d.mkdir(parents=True)
    (viz3d / "scene4.pack.json").write_text("{}", encoding="utf-8")
    # no meta sidecar

    packs = scan_packs(tmp_path)

    assert len(packs) == 1
    p = packs[0]
    assert p["meta_url"] is None
    assert p["n_placed"] is None


def test_scan_empty_workspace(tmp_path):
    assert scan_packs(tmp_path) == []


def test_packs_payload_is_pure_and_shapes_the_packs_route(tmp_path):
    # Pure (no fastapi): the publisher calls this to bake /packs offline.
    _write_pack(tmp_path / "studies" / "alpha" / "viz" / "3d", "scene1", {"ribosome": 2})
    payload = packs_payload(tmp_path)
    assert payload["count"] == 1
    assert payload["viewer_package"] == VIEWER_PACKAGE
    assert payload["packs"][0]["pack_url"] == "/studies/alpha/viz/3d/scene1.pack.json"


class _FakeReg:
    """Records what register() declares (no vivarium_workbench needed)."""

    def __init__(self):
        self.snapshot_calls = []

    def api_router(self, *a, **k):
        pass

    def static_dir(self, *a, **k):
        pass

    def ui(self, *a, **k):
        pass

    def snapshot(self, **kwargs):
        self.snapshot_calls.append(kwargs)


def test_register_declares_offline_snapshot():
    reg = _FakeReg()
    ParsimonyViewerPlugin().register(reg)

    assert len(reg.snapshot_calls) == 1
    snap = reg.snapshot_calls[0]
    # /packs is baked from the pure payload fn
    assert snap["routes"]["/packs"] is packs_payload
    # the pack data + the two coarsest mesh LODs are staged (lod2/lod3 omitted to keep
    # the bundle small — the viewer falls back to the coarser mesh for deep zoom)
    assert "**/viz/3d/*.pack.json" in snap["asset_globs"]
    assert "**/viz/3d/meshes/*.lod0.obj" in snap["asset_globs"]
    assert "**/viz/3d/meshes/*.lod1.obj" in snap["asset_globs"]
    assert "**/viz/3d/meshes/**" not in snap["asset_globs"]  # no full-LOD staging
    # the 3D viewer bundle is staged
    assert snap["viewer_packages"] == [VIEWER_PACKAGE]


def test_register_is_backcompat_without_snapshot_support():
    # An older workbench whose registry has no .snapshot must not break plugin load.
    class _OldReg:
        def api_router(self, *a, **k):
            pass

        def static_dir(self, *a, **k):
            pass

        def ui(self, *a, **k):
            pass

    ParsimonyViewerPlugin().register(_OldReg())  # must not raise
