"""Scene-persistent Multi-Chain Library & Batch Simulator for ApexOverlap.

Stores named chains (e.g., Hair_L, Hair_R, Tail, Cape) alongside their independent
OverlapSettings and collider lists on a hidden Maya `network` node inside the scene,
so animators can batch-simulate & bake every secondary chain in one click.
"""

from __future__ import annotations

import json
import time
from dataclasses import asdict, dataclass, field
from typing import Callable, Dict, List, Optional, Sequence

from ..constants import SCENE_STORAGE_NODE
from ..presets import OverlapSettings
from .baker import BakeReport, bake_chains_overlap


@dataclass
class StoredChainEntry:
    """A named chain configuration stored inside the Maya scene."""

    name: str
    nodes: List[str]
    settings: Dict = field(default_factory=lambda: OverlapSettings().to_dict())
    colliders: List[str] = field(default_factory=list)
    enabled: bool = True
    # Several strands (e.g. skirt panels). Empty -> `nodes` is one single chain (older scenes).
    chains: List[List[str]] = field(default_factory=list)

    def get_settings(self) -> OverlapSettings:
        return OverlapSettings.from_dict(self.settings)

    def get_chains(self) -> List[List[str]]:
        if self.chains:
            return [list(c) for c in self.chains if c]
        return [list(self.nodes)] if self.nodes else []


class SceneChainManager:
    """Reads/writes StoredChainEntry records to a lightweight Maya `network` node."""

    ATTR_NAME = "apexChainLibraryJson"

    def _ensure_storage_node(self) -> str:
        import maya.cmds as cmds

        if not cmds.objExists(SCENE_STORAGE_NODE):
            node = cmds.createNode("network", name=SCENE_STORAGE_NODE)
            cmds.addAttr(node, ln=self.ATTR_NAME, dt="string")
            cmds.setAttr(f"{node}.{self.ATTR_NAME}", "{}", type="string")
            return node
        if not cmds.attributeQuery(self.ATTR_NAME, node=SCENE_STORAGE_NODE, exists=True):
            cmds.addAttr(SCENE_STORAGE_NODE, ln=self.ATTR_NAME, dt="string")
            cmds.setAttr(f"{SCENE_STORAGE_NODE}.{self.ATTR_NAME}", "{}", type="string")
        return SCENE_STORAGE_NODE

    def _read_raw(self) -> Dict[str, dict]:
        import maya.cmds as cmds

        if not cmds.objExists(SCENE_STORAGE_NODE):
            return {}
        if not cmds.attributeQuery(self.ATTR_NAME, node=SCENE_STORAGE_NODE, exists=True):
            return {}
        raw = cmds.getAttr(f"{SCENE_STORAGE_NODE}.{self.ATTR_NAME}") or "{}"
        try:
            data = json.loads(raw)
            return data if isinstance(data, dict) else {}
        except ValueError:
            return {}

    def _write_raw(self, data: Dict[str, dict]) -> None:
        import maya.cmds as cmds

        node = self._ensure_storage_node()
        cmds.setAttr(f"{node}.{self.ATTR_NAME}", json.dumps(data, ensure_ascii=False), type="string")

    def list_chains(self) -> List[StoredChainEntry]:
        raw = self._read_raw()
        entries: List[StoredChainEntry] = []
        for name, item in raw.items():
            if isinstance(item, dict):
                entries.append(
                    StoredChainEntry(
                        name=name,
                        nodes=list(item.get("nodes", [])),
                        settings=dict(item.get("settings", {})),
                        colliders=list(item.get("colliders", [])),
                        enabled=bool(item.get("enabled", True)),
                        chains=[list(c) for c in item.get("chains", []) if isinstance(c, list)],
                    )
                )
        return entries

    def get_chain(self, name: str) -> Optional[StoredChainEntry]:
        raw = self._read_raw()
        item = raw.get(name)
        if not isinstance(item, dict):
            return None
        return StoredChainEntry(
            name=name,
            nodes=list(item.get("nodes", [])),
            settings=dict(item.get("settings", {})),
            colliders=list(item.get("colliders", [])),
            enabled=bool(item.get("enabled", True)),
            chains=[list(c) for c in item.get("chains", []) if isinstance(c, list)],
        )

    def save_chain(
        self,
        name: str,
        nodes: Sequence[str],
        settings: OverlapSettings,
        colliders: Sequence[str] = (),
        enabled: bool = True,
        chains: Optional[Sequence[Sequence[str]]] = None,
    ) -> StoredChainEntry:
        clean = name.strip()
        if not clean:
            raise ValueError("Chain name cannot be empty.")
        chain_list = [list(c) for c in (chains or []) if c]
        entry = StoredChainEntry(
            name=clean,
            nodes=list(nodes),
            settings=settings.to_dict(),
            colliders=list(colliders),
            enabled=enabled,
            chains=chain_list if len(chain_list) > 1 else [],
        )
        raw = self._read_raw()
        raw[clean] = asdict(entry)
        self._write_raw(raw)
        return entry

    def set_enabled(self, name: str, enabled: bool) -> None:
        raw = self._read_raw()
        if name in raw:
            raw[name]["enabled"] = bool(enabled)
            self._write_raw(raw)

    def delete_chain(self, name: str) -> bool:
        raw = self._read_raw()
        if name in raw:
            del raw[name]
            self._write_raw(raw)
            return True
        return False

    def batch_bake(
        self,
        start_frame: float,
        end_frame: float,
        only_enabled: bool = True,
        progress_cb: Optional[Callable[[float], None]] = None,
    ) -> BakeReport:
        """Bake all enabled stored chains sequentially inside ONE single Maya undo chunk."""
        import maya.cmds as cmds

        t0 = time.perf_counter()
        entries = [e for e in self.list_chains() if (e.enabled or not only_enabled)]
        if not entries:
            return BakeReport()

        total_nodes: List[str] = []
        total_written = 0
        total_raw = 0
        max_peak = 0.0
        last_layer = ""

        cmds.undoInfo(openChunk=True, chunkName="ApexOverlapBatchBake")
        try:
            for idx, entry in enumerate(entries):
                valid_chains = [[n for n in c if cmds.objExists(n)] for c in entry.get_chains()]
                valid_chains = [c for c in valid_chains if c]
                if not valid_chains:
                    continue

                def _sub_cb(p: float, i: int = idx, count: int = len(entries)) -> None:
                    if progress_cb:
                        progress_cb((i + p) / float(count))

                rep = bake_chains_overlap(
                    chains=valid_chains,
                    settings=entry.get_settings(),
                    start_frame=start_frame,
                    end_frame=end_frame,
                    collider_nodes=entry.colliders,
                    chain_label=entry.name,
                    progress_cb=_sub_cb,
                    open_undo_chunk=False,
                )
                total_nodes.extend(rep.baked_nodes)
                total_written += rep.keys_written
                total_raw += rep.keys_before_simplify
                if rep.max_overlap_deg > max_peak:
                    max_peak = rep.max_overlap_deg
                last_layer = rep.layer_name
        finally:
            cmds.undoInfo(closeChunk=True)

        if progress_cb:
            progress_cb(1.0)

        return BakeReport(
            node_count=len(total_nodes),
            keys_written=total_written,
            keys_before_simplify=total_raw,
            max_overlap_deg=max_peak,
            layer_name=last_layer,
            elapsed_sec=time.perf_counter() - t0,
            baked_nodes=total_nodes,
        )
