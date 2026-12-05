"""Auto-generated parametric regeneration script for `mcad`."""
from pathlib import Path
from mechpcb.schema import MecadIR
from mechpcb.mcad_generator import generate_enclosure

if __name__ == "__main__":
    ir = MecadIR.load(r"D:/jlc-contest/03-mechpcb-studio/examples/case03_trap_diagnosis_and_guard/subcase_a_traps/iter1_eco_resolved/mecad_ir.json")
    manifest = generate_enclosure(ir, Path(__file__).parent)
    print("Generated enclosure artifacts:", manifest)
