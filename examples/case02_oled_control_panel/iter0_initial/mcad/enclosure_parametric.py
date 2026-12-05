"""Auto-generated parametric regeneration script for `mcad`."""
from pathlib import Path
from mechpcb.schema import MecadIR
from mechpcb.mcad_generator import generate_enclosure

if __name__ == "__main__":
    ir = MecadIR.load(r"D:/jlc-contest/03-mechpcb-studio/examples/case02_oled_control_panel/iter0_initial/mecad_ir.json")
    manifest = generate_enclosure(ir, Path(__file__).parent)
    print("Generated enclosure artifacts:", manifest)
