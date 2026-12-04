import assert from "node:assert/strict";
import fs from "node:fs";
import test from "node:test";
import vm from "node:vm";

const context = { window: {} };
vm.createContext(context);
vm.runInContext(fs.readFileSync(new URL("../globe_rules.js", import.meta.url), "utf8"), context);
const R = context.window.globeRules;

const quiet = (id, arr) => ({ id, status: "no_signal", predicted_arrival_h: arr });
const gap = (id, arr) => ({ id, status: "no_data", predicted_arrival_h: arr });
const possible = (id, arr, known) => ({ id, status: "possible", predicted_arrival_h: arr, known_by_h: known });

test("one quiet buoy and the rest with no data is not an all-clear", () => {
  // M7.7 Panama, 9 Oct 2026 (us6000u18k): tracker stayed "quake".
  const buoys = [
    gap("32411", 1.99), gap("32413", 3.44), quiet("43413", 3.47),
    gap("43412", 4.66), gap("32401", 4.76), gap("32402", 5.65),
    gap("46411", 9.18), gap("46407", 9.78), gap("46404", 10.38),
    gap("46419", 10.97), gap("46416", 11.19), gap("51407", 11.72),
  ];
  assert.equal(R.allClear(buoys, 12), false);
  assert.equal(R.quietNow(buoys[2], 12), true);
  assert.equal(buoys.filter(b => R.inPlay(b, 12)).length, 0);
});

test("three quiet buoys stand down, and not before their windows close", () => {
  const buoys = [quiet("a", 2), quiet("b", 4), quiet("c", 6), gap("d", 8)];
  assert.equal(R.allClear(buoys, 7), false);          // c's window ends at 7.5 h
  assert.equal(R.allClear(buoys, 7.5), true);
  assert.equal(R.inPlay(buoys[2], 7), true);
});

test("a later confirmation overrides an all-clear, without looking ahead", () => {
  const buoys = [
    quiet("a", 1), quiet("b", 2), quiet("c", 3),
    { id: "d", status: "confirmed", predicted_arrival_h: 8, known_by_h: 9, amplitude_m: 0.4 },
  ];
  assert.equal(R.allClear(buoys, 5), true);
  assert.equal(R.allClear(buoys, 9), false);
  assert.equal(R.buoyVisual(buoys[3], 8), "watch");
  assert.equal(R.buoyVisual(buoys[3], 9), "confirmed");
});

test("a slow-data possible hit is not quiet and does not confirm", () => {
  const b = possible("52403", 4, 6);
  assert.equal(R.quietNow(b, 10), false);
  assert.equal(R.buoyVisual(b, 5), "watch");
  assert.equal(R.buoyVisual(b, 6), "possible");
  assert.equal(R.buoyVisual(b, 10), "possible");
  const buoys = [quiet("a", 1), quiet("b", 2), b];
  assert.equal(R.allClear(buoys, 10), false);
});

test("a buoy still inside its 90-minute window is not painted quiet", () => {
  const b = quiet("43413", 3.47);
  assert.equal(R.buoyVisual(b, 3.5), "watch");
  assert.equal(R.buoyVisual(b, 3.47 + 1.5), "quiet");
  assert.equal(R.inPlay(b, 3.5), true);
});
