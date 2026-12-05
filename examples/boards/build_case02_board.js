'use strict';
/**
 * Complete authored schematic + 2-layer routed PCB `case02_design.json`
 * for `oled-control-panel.eprj3` (Case 02 / Normal Sample 1:
 * Rounded-corner R3.0mm embedded OLED + dual buttons + USB-C + AMS1117 control panel).
 */
const fs = require('fs');
const path = require('path');

const OUT_DIR = path.join(__dirname);
const OUT_DESIGN = path.join(OUT_DIR, 'case02_design.json');

const design = {
  name: 'oled-control-panel',
  notes: [
    'MechPCB Studio 标准测试案例 2（正常样例 1）：桌面 25° 倾角嵌入式交互控制板整机板壳一体生成'
  ],
  board: {
    width: 2360,   // ~60.0 mm
    height: 1650,  // ~42.0 mm
    layers: 2
  },
  sheet: { schematic: 'Schematic1', name: 'P1' },
  powers: { VBUS: 'up', '3V3': 'up', GND: 'down' },
  blocks: [
    { title: 'USB-C & AMS1117-3.3 POWER', parts: ['J1', 'R1', 'R2', 'C1', 'U1', 'C2', 'R5', 'D1'] },
    { title: 'MCU + 0.96 OLED + DUAL BUTTONS', parts: ['U2', 'C3', 'R3', 'R4', 'OLED1', 'SW1', 'SW2'] },
    { title: 'MOUNTING HOLES (4x M2.5)', parts: ['MH1', 'MH2', 'MH3', 'MH4'] }
  ],
  parts: [
    {
      id: 'J1',
      name: 'TYPE-C-31-M-12',
      value: 'USB-C-6P',
      pinoutSource: '按立创官方库 TYPE-C-31-M-12 (C165948) 核实',
      symbol: {
        name: 'USB_C_6P',
        designator: 'J',
        pitch: 30,
        pins: ['A4B9:VBUS:P:R', 'B4A9:VBUS:P:R', 'A5:CC1:B:R', 'B5:CC2:B:R', 'A1B12:GND:P:L', 'B1A12:GND:P:L']
      },
      footprint: {
        name: 'USB-C_SMD-TYPE-C-31-M-12_1_PWR',
        designator: 'J',
        pads: [
          ['A4B9', -94.5, -97.4, 23.6, 51.2],
          ['A1B12', -126, -97.4, 23.6, 51.2],
          ['A5', -49.2, -97.4, 11.8, 51.2],
          ['B5', 68.9, -97.4, 11.8, 51.2],
          ['B4A9', 94.5, -97.4, 23.6, 51.2],
          ['B1A12', 126, -97.4, 23.6, 51.2]
        ],
        outline: [-194, -123, 194, 123]
      },
      pins: { A4B9: 'VBUS', B4A9: 'VBUS', A1B12: 'GND', B1A12: 'GND', A5: 'CC1', B5: 'CC2' }
    },
    { id: 'R1', symbol: 'RES', footprint: 'R0603', value: '5.1k', pins: { '1': 'CC1', '2': 'GND' } },
    { id: 'R2', symbol: 'RES', footprint: 'R0603', value: '5.1k', pins: { '1': 'CC2', '2': 'GND' } },
    { id: 'C1', symbol: 'CAP', footprint: 'C0603', value: '10uF', pins: { '1': 'VBUS', '2': 'GND' } },
    {
      id: 'U1',
      name: 'AMS1117-3.3',
      value: 'AMS1117-3.3',
      pinoutSource: '按 AMS1117-3.3 SOT-223 数据手册核实 (1:GND, 2:VOUT, 3:VIN, 4:TAB_VOUT)',
      symbol: {
        name: 'AMS1117_SOT223',
        designator: 'U',
        pitch: 30,
        pins: ['3:VIN:P:L', '1:GND:P:L', '2:VOUT:P:R', '4:TAB:P:R']
      },
      footprint: {
        name: 'SOT223_AMS1117',
        designator: 'U',
        pads: [
          [1, -90.5, -116.9, 43.3, 78.0],
          [2, 0, -116.9, 43.3, 78.0],
          [3, 90.5, -116.9, 43.3, 78.0],
          [4, 0, 116.9, 141.7, 78.0]
        ],
        outline: [-135, -150, 135, 150]
      },
      pins: { '1': 'GND', '2': '3V3', '3': 'VBUS', '4': '3V3' }
    },
    { id: 'C2', symbol: 'CAP', footprint: 'C0603', value: '10uF', pins: { '1': '3V3', '2': 'GND' } },
    { id: 'R5', symbol: 'RES', footprint: 'R0603', value: '1k', pins: { '1': '3V3', '2': 'STAT_A' } },
    { id: 'D1', symbol: 'LED', footprint: 'LED0603', value: 'STAT_LED', polarity: { '1': '+', '2': '-' }, pins: { '1': 'STAT_A', '2': 'GND' } },

    {
      id: 'U2',
      name: 'CH32V003J4M6',
      value: 'CH32V003J4M6',
      pinoutSource: '按 WCH CH32V003J4M6 SOP-8 数据手册核实 (1:PD6,2:VSS,3:PA2,4:VDD,5:PC1_SDA,6:PC2_SCL,7:PC4,8:PD1)',
      symbol: {
        name: 'MCU_SOP8',
        designator: 'U',
        pitch: 30,
        pins: ['4:VDD:P:L', '2:VSS:P:L', '1:BTN1:I:L', '3:BTN2:I:L', '5:SDA:B:R', '6:SCL:O:R', '7:NC1:B:R', '8:NC2:B:R']
      },
      footprint: { auto: 'SOP8' },
      pins: { '1': 'BTN_MENU', '2': 'GND', '3': 'BTN_OK', '4': '3V3', '5': 'I2C_SDA', '6': 'I2C_SCL', '7': 'NC', '8': 'NC' }
    },
    { id: 'C3', symbol: 'CAP', footprint: 'C0603', value: '100nF', pins: { '1': '3V3', '2': 'GND' } },
    { id: 'R3', symbol: 'RES', footprint: 'R0603', value: '4.7k', pins: { '1': '3V3', '2': 'I2C_SDA' } },
    { id: 'R4', symbol: 'RES', footprint: 'R0603', value: '4.7k', pins: { '1': '3V3', '2': 'I2C_SCL' } },
    {
      id: 'OLED1',
      name: 'OLED_096_I2C',
      value: 'SSD1306_0.96_OLED',
      pinoutSource: '按标准 0.96寸 4针 I2C OLED 模块核实 (1:GND, 2:VCC, 3:SCL, 4:SDA)',
      symbol: {
        name: 'OLED_4P',
        designator: 'OLED',
        pitch: 30,
        pins: ['2:VCC:P:L', '1:GND:P:L', '3:SCL:I:L', '4:SDA:B:L']
      },
      footprint: {
        name: 'OLED_096_27X27MM',
        designator: 'OLED',
        pads: [
          [1, -150, 440, 60, 60, 36],
          [2, -50, 440, 60, 60, 36],
          [3, 50, 440, 60, 60, 36],
          [4, 150, 440, 60, 60, 36]
        ],
        outline: [-530, -530, 530, 530]
      },
      pins: { '1': 'GND', '2': '3V3', '3': 'I2C_SCL', '4': 'I2C_SDA' }
    },
    ...[['SW1', 'BTN_MENU'], ['SW2', 'BTN_OK']].map(([id, net]) => ({
      id,
      name: 'TS-1187A',
      value: id,
      symbol: {
        name: 'SW_TACT_4P_' + id,
        designator: 'SW',
        pitch: 30,
        pins: ['1:A1:P:L', '2:A2:P:L', '3:B1:P:R', '4:B2:P:R']
      },
      footprint: {
        name: 'SW_SMD_6X6',
        designator: 'SW',
        pads: [[1, -100, -70, 60, 50], [2, -100, 70, 60, 50], [3, 100, -70, 60, 50], [4, 100, 70, 60, 50]],
        outline: [-125, -125, 125, 125]
      },
      pins: { '1': 'GND', '2': 'GND', '3': net, '4': net }
    })),
    ...['MH1', 'MH2', 'MH3', 'MH4'].map((id) => ({
      id,
      symbol: 'TEST_POINT',
      footprint: { name: 'MH_M25', designator: 'H', pads: [[1, 0, 0, 175, 175, 106.3]], outline: [-88, -88, 88, 88] },
      name: 'MOUNTING_HOLE',
      value: 'M2.5',
      pins: { '1': 'NC' }
    }))
  ],
  sch: {
    frames: {
      '1': [60, 450, 860, 780],
      '2': [60, 60, 1080, 410],
      '3': [890, 450, 1110, 780]
    },
    place: {
      J1: [160, 600, 0],
      R1: [270, 510, 270],
      R2: [330, 510, 270],
      C1: [390, 600, 270],
      U1: [510, 600, 0],
      C2: [630, 600, 270],
      R5: [710, 680, 0],
      D1: [800, 680, 0],

      SW1: [160, 290, 0],
      SW2: [160, 160, 0],
      U2: [400, 240, 0],
      C3: [520, 140, 270],
      R3: [600, 310, 270],
      R4: [670, 310, 270],
      OLED1: [850, 240, 0],

      MH1: [940, 660, 0],
      MH2: [1030, 660, 0],
      MH3: [940, 540, 0],
      MH4: [1030, 540, 0]
    },
    wires: [
      // Block 1: J1 + CC1/CC2 + VBUS + AMS1117 + 3V3 + Status LED
      { net: 'GND', points: [[110, 595], [90, 595], [90, 585]] },
      { net: 'GND', points: [[110, 585], [90, 585], [90, 550]], label: false },
      { net: 'CC1', points: [[210, 605], [270, 605], [270, 530]] },
      { net: 'GND', points: [[270, 490], [270, 470]], label: false },
      { net: 'CC2', points: [[210, 615], [330, 615], [330, 530]] },
      { net: 'GND', points: [[330, 490], [330, 470]], label: false },

      { net: 'VBUS', points: [[210, 585], [230, 585], [230, 595]] },
      { net: 'VBUS', points: [[210, 595], [230, 595], [230, 650], [390, 650]] },
      { net: 'VBUS', points: [[390, 620], [390, 650]] },
      { net: 'VBUS', points: [[390, 650], [390, 670]], label: false },
      { net: 'VBUS', points: [[390, 650], [450, 650], [450, 585], [490, 585]] },
      { net: 'GND', points: [[390, 580], [390, 550]], label: false },
      { net: 'GND', points: [[490, 615], [465, 615], [465, 700]], label: false },

      { net: '3V3', points: [[530, 585], [565, 585], [565, 615]] },
      { net: '3V3', points: [[530, 615], [565, 615], [565, 650], [630, 650]] },
      { net: '3V3', points: [[630, 620], [630, 650]] },
      { net: '3V3', points: [[630, 650], [630, 710]], label: false },
      { net: '3V3', points: [[630, 650], [665, 650], [665, 680], [690, 680]] },
      { net: 'GND', points: [[630, 580], [630, 550]], label: false },
      { net: 'STAT_A', points: [[730, 680], [780, 680]] },
      { net: 'GND', points: [[820, 680], [840, 680], [840, 630]], label: false },

      // Block 2: SW1/SW2 + U2 + I2C + OLED1
      { net: 'GND', points: [[140, 305], [110, 305], [110, 275]] },
      { net: 'GND', points: [[140, 275], [110, 275], [110, 240]], label: false },
      { net: 'BTN_MENU', points: [[180, 305], [210, 305], [210, 275]] },
      { net: 'BTN_MENU', points: [[180, 275], [210, 275], [210, 245], [350, 245]] },

      { net: 'GND', points: [[140, 175], [110, 175], [110, 145]] },
      { net: 'GND', points: [[140, 145], [110, 145], [110, 110]], label: false },
      { net: 'BTN_OK', points: [[180, 175], [240, 175], [240, 145]] },
      { net: 'BTN_OK', points: [[180, 145], [240, 145], [240, 175]] },
      { net: 'BTN_OK', points: [[240, 175], [260, 175], [260, 255], [350, 255]] },

      { net: '3V3', points: [[350, 225], [310, 225], [310, 340]], label: false },
      { net: 'GND', points: [[350, 235], [330, 235], [330, 160]], label: false },

      { net: '3V3', points: [[520, 160], [520, 180]], label: false },
      { net: 'GND', points: [[520, 120], [520, 100]], label: false },

      { net: '3V3', points: [[600, 330], [600, 360], [670, 360]] },
      { net: '3V3', points: [[670, 330], [670, 360]] },
      { net: '3V3', points: [[670, 360], [670, 380]], label: false },

      { net: 'I2C_SDA', points: [[450, 225], [600, 225], [600, 290]] },
      { net: 'I2C_SDA', points: [[600, 285], [600, 290]] },
      { net: 'I2C_SDA', points: [[600, 285], [830, 285]] },

      { net: 'I2C_SCL', points: [[450, 235], [670, 235], [670, 255]] },
      { net: 'I2C_SCL', points: [[670, 255], [670, 290]] },
      { net: 'I2C_SCL', points: [[670, 255], [830, 255]] },

      { net: '3V3', points: [[830, 195], [780, 195], [780, 150]], label: false },
      { net: 'GND', points: [[830, 225], [750, 225], [750, 130]], label: false }
    ],
    flags: [
      { net: 'GND', at: [90, 550], kind: 'down' },
      { net: 'GND', at: [270, 470], kind: 'down' },
      { net: 'GND', at: [330, 470], kind: 'down' },
      { net: 'VBUS', at: [390, 670], kind: 'up' },
      { net: 'GND', at: [390, 550], kind: 'down' },
      { net: 'GND', at: [465, 700], kind: 'down' },
      { net: '3V3', at: [630, 710], kind: 'up' },
      { net: 'GND', at: [630, 550], kind: 'down' },
      { net: 'GND', at: [840, 630], kind: 'down' },

      { net: 'GND', at: [110, 240], kind: 'down' },
      { net: 'GND', at: [110, 110], kind: 'down' },
      { net: '3V3', at: [310, 340], kind: 'up' },
      { net: 'GND', at: [330, 160], kind: 'down' },
      { net: '3V3', at: [520, 180], kind: 'up' },
      { net: 'GND', at: [520, 100], kind: 'down' },
      { net: '3V3', at: [670, 380], kind: 'up' },
      { net: '3V3', at: [780, 150], kind: 'up' },
      { net: 'GND', at: [750, 130], kind: 'down' }
    ]
  },
  pcb: {
    rules: { clearance: 8, trackWidth: 10, edgeClearance: 12, minDrill: 12, minRing: 4, minAngle: 45 },
    place: {
      MH1: [180, 180, 0],
      MH2: [2180, 180, 0],
      MH3: [2180, 1470, 0],
      MH4: [180, 1470, 0],

      J1: [130, 820, 90],
      R1: [370, 770.8, 0],     // pad1(CC1):[340.34,770.8], pad2(GND):[399.66,770.8]
      R2: [370, 888.9, 0],     // pad1(CC2):[340.34,888.9], pad2(GND):[399.66,888.9]
      C1: [370, 1040, 0],      // pad1(VBUS):[342.44,1040], pad2(GND):[397.56,1040]
      U1: [620, 1140, 0],      // 1(GND):[529.5,1023.1], 2(3V3):[620,1023.1], 3(VBUS):[710.5,1023.1], 4(3V3):[620,1256.9]
      C2: [620, 860, 0],       // pad1(3V3):[592.44,860], pad2(GND):[647.56,860]
      R5: [420, 1380, 0],      // pad1(3V3):[390.34,1380], pad2(STAT_A):[449.66,1380]
      D1: [580, 1380, 180],    // rot=180 -> pad1+(STAT_A):[548.9,1380], pad2-(GND):[611.1,1380]

      U2: [920, 660, 0],       // L:813.5 y=735(BTN_MENU),685(GND),635(BTN_OK),585(3V3); R:1026.5 y=585(SDA),635(SCL),685(NC),735(NC)
      C3: [920, 440, 0],       // pad1(3V3):[892.44,440], pad2(GND):[947.56,440]
      R4: [1180, 1360, 270],   // rot=270 -> pad1(3V3):[1180,1389.66], pad2(SCL):[1180,1330.34]
      R3: [1270, 1360, 270],   // rot=270 -> pad1(3V3):[1270,1389.66], pad2(SDA):[1270,1330.34]
      OLED1: [1520, 960, 0],   // x=990..2050 (clear of MH3@2180!), pads y=1400: 1(GND):1370, 2(3V3):1470, 3(SCL):1570, 4(SDA):1670
      SW1: [1380, 280, 0],     // 1,2(GND):[1280,210/350], 3,4(BTN_MENU):[1480,210/350]
      SW2: [1880, 280, 0]      // 1,2(GND):[1780,210/350], 3,4(BTN_OK):[1980,210/350]
    },
    tracks: [
      // CC1 / CC2
      { net: 'CC1', layer: 1, width: 10, points: [[227.4, 770.8], [340.34, 770.8]] },
      { net: 'CC2', layer: 1, width: 10, points: [[227.4, 888.9], [340.34, 888.9]] },

      // VBUS (clean Layer 2 jump to U1.3)
      { net: 'VBUS', layer: 1, width: 12, points: [[227.4, 725.5], [282, 725.5], [282, 720]] },
      { net: 'VBUS', layer: 2, width: 16, points: [[282, 720], [282, 920]] },
      { net: 'VBUS', layer: 1, width: 12, points: [[282, 920], [282, 914.5], [227.4, 914.5]] },
      { net: 'VBUS', layer: 1, width: 16, points: [[282, 920], [282, 1040], [342.44, 1040]] },
      { net: 'VBUS', layer: 1, width: 16, points: [[342.44, 1040], [342.44, 1110]] },
      { net: 'VBUS', layer: 2, width: 16, points: [[342.44, 1110], [770, 1110], [770, 1023.1]] },
      { net: 'VBUS', layer: 1, width: 16, points: [[770, 1023.1], [710.5, 1023.1]] },

      // 3V3 Power Tree (routes cleanly DOWN from C2.1, never crossing C2.2)
      { net: '3V3', layer: 1, width: 18, points: [[620, 1023.1], [620, 1256.9]] },
      { net: '3V3', layer: 1, width: 16, points: [[620, 1023.1], [592.44, 1023.1], [592.44, 860]] },
      { net: '3V3', layer: 1, width: 14, points: [[620, 1256.9], [390.34, 1256.9], [390.34, 1380]] },
      { net: '3V3', layer: 1, width: 16, points: [[592.44, 860], [592.44, 585], [813.5, 585]] },
      { net: '3V3', layer: 1, width: 14, points: [[813.5, 585], [813.5, 440], [892.44, 440]] },
      { net: '3V3', layer: 1, width: 16, points: [[620, 1256.9], [960, 1256.9], [960, 1510], [1470, 1510], [1470, 1400]] },
      { net: '3V3', layer: 1, width: 14, points: [[1180, 1389.66], [1180, 1510]] },
      { net: '3V3', layer: 1, width: 14, points: [[1270, 1389.66], [1270, 1510]] },

      // STAT_A
      { net: 'STAT_A', layer: 1, width: 10, points: [[449.66, 1380], [548.9, 1380]] },

      // I2C_SCL (jumps to Layer 2 at [1180,1210]) & I2C_SDA (100% Layer 1) — zero crossings!
      { net: 'I2C_SCL', layer: 1, width: 10, points: [[1026.5, 635], [1180, 635], [1180, 1330.34]] },
      { net: 'I2C_SCL', layer: 2, width: 12, points: [[1180, 1210], [1570, 1210], [1570, 1400]] },

      { net: 'I2C_SDA', layer: 1, width: 10, points: [[1026.5, 585], [1270, 585], [1270, 1330.34], [1670, 1330.34], [1670, 1400]] },

      // Buttons BTN_MENU (outer L2 x=690, y=390) & BTN_OK (inner L2 x=750, y=510) — zero crossings!
      { net: 'BTN_MENU', layer: 1, width: 10, points: [[1480, 210], [1480, 350], [1480, 390]] },
      { net: 'BTN_MENU', layer: 2, width: 12, points: [[1480, 390], [690, 390], [690, 735]] },
      { net: 'BTN_MENU', layer: 1, width: 10, points: [[690, 735], [813.5, 735]] },

      { net: 'BTN_OK', layer: 1, width: 10, points: [[1980, 210], [1980, 350], [1980, 510]] },
      { net: 'BTN_OK', layer: 2, width: 12, points: [[1980, 510], [750, 510], [750, 635]] },
      { net: 'BTN_OK', layer: 1, width: 10, points: [[750, 635], [813.5, 635]] },

      // Explicit GND escape stubs + Layer-2 GND outer ring
      { net: 'GND', layer: 1, width: 14, points: [[227.4, 694], [185, 694]] },
      { net: 'GND', layer: 1, width: 14, points: [[227.4, 946], [185, 946]] },
      { net: 'GND', layer: 1, width: 12, points: [[399.66, 770.8], [422, 770.8]] },
      { net: 'GND', layer: 1, width: 12, points: [[399.66, 888.9], [422, 888.9]] },
      { net: 'GND', layer: 1, width: 12, points: [[397.56, 1040], [422, 1040]] },
      { net: 'GND', layer: 1, width: 14, points: [[529.5, 1023.1], [529.5, 960]] },
      { net: 'GND', layer: 1, width: 12, points: [[647.56, 860], [680, 860]] },
      { net: 'GND', layer: 1, width: 12, points: [[611.1, 1380], [660, 1380]] },
      { net: 'GND', layer: 1, width: 12, points: [[813.5, 685], [875, 685]] },
      { net: 'GND', layer: 1, width: 12, points: [[947.56, 440], [995, 440]] },
      { net: 'GND', layer: 1, width: 14, points: [[1280, 350], [1280, 210], [1220, 210]] },
      { net: 'GND', layer: 1, width: 14, points: [[1780, 350], [1780, 210], [1720, 210]] },

      // Layer-2 GND backbone (clear of VBUS@[282,720] & [342..770,1110], BTN_MENU@390, BTN_OK@510)
      { net: 'GND', layer: 2, width: 20, points: [[185, 694], [185, 980], [310, 980], [310, 1200], [660, 1200], [660, 1380], [660, 1560], [1370, 1560], [1370, 1400]] },
      { net: 'GND', layer: 2, width: 16, points: [[422, 770.8], [422, 888.9], [422, 1040], [529.5, 1040], [529.5, 960]] },
      { net: 'GND', layer: 2, width: 16, points: [[529.5, 960], [680, 960], [680, 860], [875, 860], [875, 685]] },
      { net: 'GND', layer: 2, width: 20, points: [[185, 694], [185, 640], [340, 640], [340, 110], [995, 110], [995, 320]] },
      { net: 'GND', layer: 1, width: 12, points: [[995, 320], [995, 440]] },
      { net: 'GND', layer: 2, width: 20, points: [[995, 110], [1220, 110], [1220, 210]] },
      { net: 'GND', layer: 2, width: 20, points: [[1220, 110], [1720, 110], [1720, 210]] },
      { net: 'GND', layer: 2, width: 16, points: [[340, 640], [422, 640], [422, 770.8]] }
    ],
    vias: [
      { net: 'VBUS', at: [282, 720], diameter: 26, drill: 12 },
      { net: 'VBUS', at: [282, 920], diameter: 26, drill: 12 },
      { net: 'VBUS', at: [342.44, 1110], diameter: 26, drill: 12 },
      { net: 'VBUS', at: [770, 1023.1], diameter: 26, drill: 12 },

      { net: 'I2C_SCL', at: [1180, 1210], diameter: 26, drill: 12 },

      { net: 'BTN_MENU', at: [1480, 390], diameter: 26, drill: 12 },
      { net: 'BTN_MENU', at: [690, 735], diameter: 26, drill: 12 },
      { net: 'BTN_OK', at: [1980, 510], diameter: 26, drill: 12 },
      { net: 'BTN_OK', at: [750, 635], diameter: 26, drill: 12 },

      { net: 'GND', at: [185, 694], diameter: 26, drill: 12 },
      { net: 'GND', at: [185, 946], diameter: 26, drill: 12 },
      { net: 'GND', at: [422, 770.8], diameter: 26, drill: 12 },
      { net: 'GND', at: [422, 888.9], diameter: 26, drill: 12 },
      { net: 'GND', at: [422, 1040], diameter: 26, drill: 12 },
      { net: 'GND', at: [529.5, 960], diameter: 26, drill: 12 },
      { net: 'GND', at: [680, 860], diameter: 26, drill: 12 },
      { net: 'GND', at: [660, 1380], diameter: 26, drill: 12 },
      { net: 'GND', at: [875, 685], diameter: 26, drill: 12 },
      { net: 'GND', at: [995, 320], diameter: 26, drill: 12 },
      { net: 'GND', at: [1220, 210], diameter: 26, drill: 12 },
      { net: 'GND', at: [1720, 210], diameter: 26, drill: 12 }
    ]
  }
};

// Remove zero-length placeholder segment
design.pcb.tracks = design.pcb.tracks.filter(t => !(t.points.length === 2 && t.points[0][0] === t.points[1][0] && t.points[0][1] === t.points[1][1]));

fs.writeFileSync(OUT_DESIGN, JSON.stringify(design, null, 2));
console.log('Wrote authored case02_design.json');
