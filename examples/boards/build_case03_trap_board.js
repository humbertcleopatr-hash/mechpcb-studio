'use strict';
/**
 * Complete authored schematic + 2-layer routed PCB `case03_trap_design.json`
 * for `trap-control-board.eprj3` (Case 03 Subcase A / Abnormal Sample 1:
 * Multi-trap board with recessed USB-C, edge-starved M2.5 hole MH1, and high-heat TP4056).
 */
const fs = require('fs');
const path = require('path');

const OUT_DESIGN = path.join(__dirname, 'case03_trap_design.json');
const DX = 180; // Shift internal layout +180 mil so J1 can start recessed at x=290 mil and be pushed to x=129 mil

const base = JSON.parse(fs.readFileSync('D:/jlc-contest/01-cli-warmup/design.json', 'utf8'));
base.name = 'trap-control-board';
base.notes = [
  'MechPCB Studio 标准测试案例 3A（异常样例 1）：多重机电装配死穴注入板（Type-C 内缩 4.24mm + MH1 贴边 2.54mm + TP4056 密封积热）'
];
base.board = {
  width: 2180,   // 55.37 mm
  height: 1400,  // 35.56 mm
  layers: 2
};

const shiftedPlace = {};
for (const [des, pos] of Object.entries(base.pcb.place)) {
  if (des === 'MH1') {
    // Trap 2: Edge-starved mounting hole (100 mil = 2.54 mm from left edge < 3.0 mm boss radius, while >=12 mil copper edge rule)
    shiftedPlace[des] = [100, 105, 0];
  } else if (des === 'MH4') {
    shiftedPlace[des] = [180, 1240, 0];
  } else if (des === 'MH2') {
    shiftedPlace[des] = [2020, 160, 0];
  } else if (des === 'MH3') {
    shiftedPlace[des] = [2020, 1240, 0];
  } else if (des === 'C2') {
    shiftedPlace[des] = [1810, 1240, 90];
  } else if (des === 'J1') {
    // Trap 1: USB-C recessed inward at x=290 mil (left face at 167 mil = 4.24 mm inset from left board edge!)
    shiftedPlace[des] = [290, 700, 90];
  } else {
    shiftedPlace[des] = [ +(pos[0] + DX).toFixed(2), pos[1], pos[2] ];
  }
}
base.pcb.place = shiftedPlace;

// Place J1's two GND vias at [420, 555] and [420, 845] (>=22 mil clear of J1 VBUS pads AND >=34 mil clear of VBUS vias @[460,600/800])
base.pcb.vias = base.pcb.vias.map((v) => {
  if (v.at[0] === 185 && v.at[1] === 574) return { ...v, at: [420, 555] };
  if (v.at[0] === 185 && v.at[1] === 826) return { ...v, at: [420, 845] };
  return { ...v, at: [ +(v.at[0] + DX).toFixed(2), v.at[1] ] };
});

base.pcb.tracks = base.pcb.tracks.map((t) => {
  // Replace J1 GND escape stubs & Layer-2 spine connections cleanly
  if (t.net === 'GND' && t.layer === 1 && t.points.length === 2 && t.points[0][0] === 227.4 && t.points[0][1] === 574) {
    return { ...t, points: [[387.4, 574], [420, 574], [420, 555]] };
  }
  if (t.net === 'GND' && t.layer === 1 && t.points.length === 2 && t.points[0][0] === 227.4 && t.points[0][1] === 826) {
    return { ...t, points: [[387.4, 826], [420, 826], [420, 845]] };
  }
  if (t.net === 'GND' && t.layer === 2 && t.points[0][0] === 185 && t.points[0][1] === 574 && t.points[1][1] === 870) {
    const rest = t.points.slice(2).map((p) => [ +(p[0] + DX).toFixed(2), p[1] ]);
    return { ...t, points: [[420, 555], [420, 845], [420, 870], ...rest] };
  }
  if (t.net === 'GND' && t.layer === 2 && t.points[0][0] === 185 && t.points[0][1] === 574 && t.points[1][1] === 530) {
    const rest = t.points.slice(2).map((p) => [ +(p[0] + DX).toFixed(2), p[1] ]);
    return { ...t, points: [[420, 555], [420, 530], ...rest] };
  }

  const pts = t.points.map((p) => [ +(p[0] + DX).toFixed(2), p[1] ]);
  for (const pt of pts) {
    if (Math.abs(pt[0] - 407.4) < 0.2) pt[0] = 387.4;
    if ((t.net === 'VBAT' || t.net === 'GND') && Math.abs(pt[0] - 1885) < 0.2) pt[0] = 1810;
  }
  return { ...t, points: pts };
});

fs.writeFileSync(OUT_DESIGN, JSON.stringify(base, null, 2));
console.log('Wrote authored case03_trap_design.json ->', OUT_DESIGN);
