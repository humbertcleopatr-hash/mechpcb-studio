"""Auto-generated parametric regeneration script for `mcad`."""
from pathlib import Path
from mechpcb.schema import MecadIR
from mechpcb.mcad_generator import generate_enclosure

if __name__ == "__main__":
    ir = MecadIR.load(r"D:/jlc-contest/03-mechpcb-studio/examples/oshwhub_real_world_showcase/prompt-badge-4layer/mecad_ir.json")
    manifest = generate_enclosure(ir, Path(__file__).parent)
    print("Generated enclosure artifacts:", manifest)
