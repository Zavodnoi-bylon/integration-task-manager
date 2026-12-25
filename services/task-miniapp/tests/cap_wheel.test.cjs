const { test } = require("node:test");
const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const vm = require("node:vm");

function bindFormEvents() {
  const nodes = new Map();
  const document = {
    activeElement: null,
    addEventListener() {},
    querySelectorAll: () => [],
    querySelector(selector) {
      if (!nodes.has(selector)) {
        nodes.set(selector, Object.assign(new EventTarget(), {
          value: "",
          blur() {
            if (document.activeElement === this) document.activeElement = null;
          },
        }));
      }
      return nodes.get(selector);
    },
  };
  const source = fs.readFileSync(path.join(__dirname, "../src/dest_miniapp/web/assets/app.js"), "utf8");
  vm.runInNewContext(source.replace(/\}\)\(\);\s*$/, "renderLandingRows = () => {}; bindEvents();})();"), {
    window: {}, document, sessionStorage: { getItem: () => "" },
  });
  return document;
}

for (const selector of ["#cap-input", "#draft-cap"]) {
  test(selector + " releases focus before native stepping and lets the wheel scroll", () => {
    const document = bindFormEvents();
    const input = document.querySelector(selector);
    input.value = "50";
    document.activeElement = input;
    const wheel = new Event("wheel", { cancelable: true });
    assert.equal(input.dispatchEvent(wheel), true, "scroll must not be cancelled");
    assert.notEqual(document.activeElement, input);
    assert.equal(input.value, "50");
  });
}

test("wheel handling is scoped to CAP, not the rate field", () => {
  const document = bindFormEvents();
  const rate = document.querySelector("#destination-rate");
  document.activeElement = rate;
  rate.dispatchEvent(new Event("wheel"));
  assert.equal(document.activeElement, rate);
});
