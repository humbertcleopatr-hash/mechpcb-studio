"""Unified ECAD-MCAD Intermediate Representation (`mecad_ir.json`) and unit helpers."""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
import json
from pathlib import Path
from typing import Any

MIL_TO_MM: float = 0.0254
MM_TO_MIL: float = 1.0 / MIL_TO_MM


def mil_to_mm(val_mil: float) -> float:
    return round(float(val_mil) * MIL_TO_MM, 5)


def mm_to_mil(val_mm: float) -> float:
    return round(float(val_mm) * MM_TO_MIL, 4)


@dataclass
class Transform2DTo3D:
    """Rigid/scale alignment mapping 2D PCB (mm) coordinates into exported PCB.step (mm) frame."""

    scale_x: float = 1.0
    scale_y: float = 1.0
    offset_x_mm: float = 0.0
    offset_y_mm: float = 0.0
    pcb_bottom_z_mm: float = 0.0
    pcb_top_z_mm: float = 1.6
    rms_error_mm: float = 0.0
    method: str = "identity"

    def pcb_to_step_xy(self, x_mm: float, y_mm: float) -> tuple[float, float]:
        return (
            round(self.scale_x * x_mm + self.offset_x_mm, 4),
            round(self.scale_y * y_mm + self.offset_y_mm, 4),
        )

    def step_vec_to_pcb_mil(self, dx_step_mm: float, dy_step_mm: float) -> tuple[float, float]:
        dx_pcb_mm = dx_step_mm / (self.scale_x if self.scale_x != 0 else 1.0)
        dy_pcb_mm = dy_step_mm / (self.scale_y if self.scale_y != 0 else 1.0)
        return (mm_to_mil(dx_pcb_mm), mm_to_mil(dy_pcb_mm))


@dataclass
class BoardOutlineSpec:
    min_x_mm: float
    min_y_mm: float
    max_x_mm: float
    max_y_mm: float
    width_mm: float
    height_mm: float
    thickness_mm: float = 1.6
    corner_radius_mm: float = 0.0
    layers: int = 2
    shape_kind: str = "rect"  # "rect" | "rounded_rect" | "circle" | "polygon"
    vertices_mm: list[list[float]] = field(default_factory=list)


@dataclass
class MountingHoleSpec:
    id: str
    x_mm: float
    y_mm: float
    step_x_mm: float
    step_y_mm: float
    drill_dia_mm: float
    pad_dia_mm: float
    screw_standard: str = "M2.5"
    edge_min_gap_mm: float = 4.0


@dataclass
class ComponentSpec:
    designator: str
    primitive_id: str
    package: str
    value: str
    category: str
    layer: str  # "top" | "bottom"
    x_mm: float
    y_mm: float
    step_x_mm: float
    step_y_mm: float
    rotation_deg: float
    body_width_mm: float
    body_length_mm: float
    height_mm: float
    bbox_min_mm: list[float] = field(default_factory=list)
    bbox_max_mm: list[float] = field(default_factory=list)
    edge_facing: str | None = None  # "left" | "right" | "front" | "rear" | None
    edge_inset_mm: float | None = None
    power_mw: float = 0.0
    replaceable_low_profile_h_mm: float | None = None
    locked: bool = False
    lcsc_part: str = ""
    connector_subtype: str = ""


@dataclass
class EnclosureParams:
    topology: str = "standard"  # "standard" | "desktop_tilt" | "flange_mount"
    tilt_deg: float = 0.0
    fastening: str = "screw_boss"  # "screw_boss" | "snap_fit" | "hybrid"
    cantilever_buttons: bool = True
    thermal_vents: bool = True
    forbid_cutout: bool = False
    forbid_part_swap: bool = False
    wall_mm: float = 2.0
    clearance_xy_mm: float = 0.30
    bottom_clearance_mm: float = 2.4
    top_headroom_mm: float = 1.6
    max_external_height_mm: float | None = None
    rabbet_lip_height_mm: float = 1.8
    rabbet_xy_gap_mm: float = 0.20
    rabbet_z_gap_mm: float = 0.30
    boss_type: str = "heat_set"
    boss_od_mm: float = 6.0
    boss_id_mm: float = 3.6
    boss_rib_span_mm: float = 4.5
    boss_rib_thickness_mm: float = 1.4
    top_clamp_collar_od_mm: float = 5.6
    usbc_opening_w_mm: float = 9.6
    usbc_opening_h_mm: float = 3.8
    usbc_recess_w_mm: float = 12.8
    usbc_recess_h_mm: float = 7.0
    usbc_port_wall_max_mm: float = 1.0
    outer_fillet_r_mm: float = 2.5
    bottom_chamfer_mm: float = 0.8
    skylight_cutout_targets: list[str] = field(default_factory=list)
    boss_dcut_keepout_targets: list[str] = field(default_factory=list)


@dataclass
class MecadIR:
    project_name: str
    project_dir: str
    eprj3_path: str
    step_path: str
    client_version: str
    board: BoardOutlineSpec
    transform: Transform2DTo3D
    mounting_holes: list[MountingHoleSpec] = field(default_factory=list)
    components: list[ComponentSpec] = field(default_factory=list)
    enclosure_params: EnclosureParams = field(default_factory=EnclosureParams)
    schema_version: str = "mechpcb_ir/0.4"

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    def save(self, path: str | Path) -> Path:
        out = Path(path)
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(json.dumps(self.to_dict(), indent=2, ensure_ascii=False) + "\n", encoding="utf-8", newline="\n")
        return out

    @classmethod
    def load(cls, path: str | Path) -> MecadIR:
        raw = json.loads(Path(path).read_text(encoding="utf-8"))
        ep_raw = dict(raw.get("enclosure_params", {}))
        valid_ep_keys = set(EnclosureParams.__dataclass_fields__.keys())
        ep_clean = {k: v for k, v in ep_raw.items() if k in valid_ep_keys}
        valid_comp_keys = set(ComponentSpec.__dataclass_fields__.keys())
        return cls(
            schema_version=raw.get("schema_version", "mechpcb_ir/0.3"),
            project_name=raw["project_name"],
            project_dir=raw["project_dir"],
            eprj3_path=raw["eprj3_path"],
            step_path=raw["step_path"],
            client_version=raw.get("client_version", ""),
            board=BoardOutlineSpec(**raw["board"]),
            transform=Transform2DTo3D(**raw["transform"]),
            mounting_holes=[MountingHoleSpec(**h) for h in raw.get("mounting_holes", [])],
            components=[
                ComponentSpec(**{k: v for k, v in c.items() if k in valid_comp_keys})
                for c in raw.get("components", [])
            ],
            enclosure_params=EnclosureParams(**ep_clean),
        )
