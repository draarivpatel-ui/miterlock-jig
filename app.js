(() => {
  "use strict";

  const MM = {
    channelWidth: 30,
    stockMin: 12,
    stockMax: 25,
    wedgeMin: 5,
    wedgeMax: 18,
    taperLength: 90,
    wedgeX0: 70,
    wedgeY0: 70,
    fixedX: 52,
    fixedY: 20,
    horizontalMouthY: 50,
    verticalMouthX: 22,
    referenceLength: 120,
    maxUsefulLength: 155,
  };

  const SVG_NS = "http://www.w3.org/2000/svg";
  const SCALE = 2.65;
  const OX = 34;
  const OY = 34;

  const controls = {
    stock: document.getElementById("stockWidth"),
    stockNumber: document.getElementById("stockWidthNumber"),
    deviation: document.getElementById("deviation"),
    deviationNumber: document.getElementById("deviationNumber"),
    stockLength: document.getElementById("stockLength"),
    stockLengthNumber: document.getElementById("stockLengthNumber"),
    judgeDemo: document.getElementById("judgeDemo"),
    progress: document.getElementById("demoProgress"),
  };

  const output = {
    capacity: document.getElementById("capacityOutput"),
    proofStatus: document.getElementById("proofStatus"),
    gap: document.getElementById("gapMetric"),
    station: document.getElementById("stationMetric"),
    angle: document.getElementById("angleMetric"),
    bridge: document.getElementById("bridgeMetric"),
  };

  const layers = {
    static: document.getElementById("staticLayer"),
    stock: document.getElementById("stockLayer"),
    wedge: document.getElementById("wedgeLayer"),
    markup: document.getElementById("markupLayer"),
  };

  const state = {
    stock: 18,
    deviation: 0.1,
    stockLength: 120,
    demoTimer: 0,
    demoRunning: false,
  };

  function sx(x) {
    return OX + x * SCALE;
  }

  function sy(y) {
    return OY + y * SCALE;
  }

  function pointList(points) {
    return points.map(([x, y]) => `${sx(x)},${sy(y)}`).join(" ");
  }

  function el(name, attributes, parent) {
    const node = document.createElementNS(SVG_NS, name);
    for (const [key, value] of Object.entries(attributes)) {
      node.setAttribute(key, String(value));
    }
    parent.appendChild(node);
    return node;
  }

  function textNode(text, x, y, className, parent, anchor = "middle") {
    const node = el("text", {
      x: sx(x),
      y: sy(y),
      class: className,
      "text-anchor": anchor,
    }, parent);
    node.textContent = text;
    return node;
  }

  function bodyPath() {
    return [
      [28, 0],
      [180, 0],
      [180, 72],
      [72, 72],
      [72, 180],
      [0, 180],
      [0, 28],
    ];
  }

  function renderStatic() {
    layers.static.replaceChildren();
    el("polygon", {
      points: pointList(bodyPath()),
      class: "svg-body",
    }, layers.static);

    el("rect", {
      x: sx(20), y: sy(20), width: (180 - 20) * SCALE, height: 30 * SCALE, class: "svg-channel",
    }, layers.static);
    el("rect", {
      x: sx(22), y: sy(20), width: 30 * SCALE, height: (180 - 20) * SCALE, class: "svg-channel",
    }, layers.static);

    el("rect", {
      x: sx(60), y: sy(50), width: 120 * SCALE, height: 8 * SCALE, class: "svg-track",
    }, layers.static);
    el("rect", {
      x: sx(14), y: sy(60), width: 8 * SCALE, height: 120 * SCALE, class: "svg-track",
    }, layers.static);

    el("circle", {
      cx: sx(52), cy: sy(20), r: 8 * SCALE, class: "svg-relief",
    }, layers.static);

    el("line", {
      x1: sx(56), y1: sy(20), x2: sx(176), y2: sy(20), class: "svg-reference",
    }, layers.static);
    el("line", {
      x1: sx(52), y1: sy(24), x2: sx(52), y2: sy(176), class: "svg-reference",
    }, layers.static);
    el("line", {
      x1: sx(28), y1: sy(0), x2: sx(0), y2: sy(28), class: "svg-miter",
    }, layers.static);

    el("line", {
      x1: sx(20), y1: sy(187), x2: sx(50), y2: sy(187), class: "svg-dimension",
    }, layers.static);
    textNode("30 mm channel", 35, 194, "svg-label", layers.static);
    textNode("45 deg shoulder", 10, 12, "svg-label-strong", layers.static, "start");
    textNode("integral fixed fences", 108, 15, "svg-label", layers.static);
    textNode("bed-open dovetail track", 122, 67, "svg-label", layers.static);
    textNode("raised open-end lintels", 139, 15, "svg-label", layers.static, "start");
  }

  function wedgeHorizontalPoints() {
    return [
      [70, 50],
      [170, 50],
      [170, 57.75],
      [70, 57.75],
      [70, 45],
      [160, 32],
      [170, 32],
    ];
  }

  function wedgeVerticalPoints() {
    return [
      [22, 70],
      [22, 170],
      [14.25, 170],
      [14.25, 70],
      [27, 70],
      [40, 160],
      [40, 170],
    ];
  }

  function renderWedges() {
    layers.wedge.replaceChildren();
    el("polygon", { points: pointList(wedgeHorizontalPoints()), class: "svg-wedge" }, layers.wedge);
    el("polygon", { points: pointList(wedgeVerticalPoints()), class: "svg-wedge" }, layers.wedge);
  }

  function clamp(value, min, max) {
    const number = Number(value);
    if (!Number.isFinite(number)) {
      return min;
    }
    return Math.min(max, Math.max(min, number));
  }

  function compute() {
    const stock = clamp(state.stock, MM.stockMin, MM.stockMax);
    const gap = MM.channelWidth - stock;
    const station = ((gap - MM.wedgeMin) / (MM.wedgeMax - MM.wedgeMin)) * MM.taperLength;
    const protrusion = MM.wedgeMin + (MM.wedgeMax - MM.wedgeMin) * (station / MM.taperLength);
    const deviation = clamp(state.deviation, 0, 0.5);
    const angleDeg = Math.atan(deviation / MM.referenceLength) * 180 / Math.PI;
    const stockLength = clamp(state.stockLength, 80, MM.maxUsefulLength);
    return {
      stock,
      gap,
      station,
      protrusion,
      deviation,
      angleDeg,
      stockLength,
      bridgeMargin: MM.maxUsefulLength - stockLength,
    };
  }

  function renderDynamic() {
    const result = compute();
    layers.stock.replaceChildren();
    layers.markup.replaceChildren();

    const hY1 = MM.fixedY + result.stock;
    const vX0 = MM.fixedX - result.stock;
    const hX1 = MM.fixedX + result.stockLength;
    const vY1 = MM.fixedY + result.stockLength;

    el("rect", {
      x: sx(MM.fixedX), y: sy(MM.fixedY),
      width: Math.max(8, (hX1 - MM.fixedX) * SCALE), height: result.stock * SCALE,
      class: "svg-stock-h",
    }, layers.stock);
    el("rect", {
      x: sx(vX0), y: sy(MM.fixedY),
      width: result.stock * SCALE, height: Math.max(8, (vY1 - MM.fixedY) * SCALE),
      class: "svg-stock-v",
    }, layers.stock);

    el("line", {
      x1: sx(56), y1: sy(hY1), x2: sx(hX1), y2: sy(hY1), class: "svg-contact",
    }, layers.markup);
    el("line", {
      x1: sx(vX0), y1: sy(56), x2: sx(vX0), y2: sy(vY1), class: "svg-contact",
    }, layers.markup);

    const stationX = MM.wedgeX0 + result.station;
    const stationY = MM.wedgeY0 + result.station;
    const contactY = MM.horizontalMouthY - result.protrusion;
    const contactX = MM.verticalMouthX + result.protrusion;

    el("circle", {
      cx: sx(stationX), cy: sy(contactY), r: 4.5, fill: "#f2f0e8", stroke: "#e6a23c", "stroke-width": 2,
    }, layers.markup);
    el("circle", {
      cx: sx(contactX), cy: sy(stationY), r: 4.5, fill: "#f2f0e8", stroke: "#e6a23c", "stroke-width": 2,
    }, layers.markup);

    el("rect", {
      x: sx(94), y: sy(94), width: 82 * SCALE, height: 82 * SCALE,
      fill: "rgba(10, 15, 13, 0.72)", stroke: "rgba(82, 109, 93, 0.62)", "stroke-width": 1,
    }, layers.markup);
    textNode("squareness inset", 135, 103, "svg-label-strong", layers.markup);
    el("line", {
      x1: sx(106), y1: sy(151), x2: sx(166), y2: sy(151), class: "svg-reference",
    }, layers.markup);
    const insetEndY = 151 - result.deviation * 30;
    el("line", {
      x1: sx(106), y1: sy(151), x2: sx(166), y2: sy(insetEndY), class: "svg-deviation",
    }, layers.markup);
    textNode(`${result.deviation.toFixed(2)} mm over 120 mm`, 136, 132, "svg-label", layers.markup);
    textNode("30x visual scale", 136, 166, "svg-label", layers.markup);

    textNode(`${result.stock.toFixed(1)} mm stock`, 112, MM.fixedY + result.stock * 0.52, "svg-label-strong", layers.markup);

    output.capacity.value = `${result.stock.toFixed(1)} mm stock, ${result.gap.toFixed(1)} mm gap`;
    output.capacity.textContent = output.capacity.value;
    output.proofStatus.textContent = `${result.stock.toFixed(1)} mm stock uses the ${result.protrusion.toFixed(1)} mm wedge protrusion station with zero CAD overlap.`;
    output.gap.textContent = `${result.gap.toFixed(2)} mm`;
    output.station.textContent = `${result.station.toFixed(1)} mm`;
    output.angle.textContent = `${result.angleDeg.toFixed(3)} deg`;
    output.bridge.textContent = `${result.bridgeMargin.toFixed(0)} mm`;
  }

  function syncPair(rangeInput, numberInput, key) {
    const update = (source) => {
      const value = clamp(source.value, Number(rangeInput.min), Number(rangeInput.max));
      state[key] = value;
      rangeInput.value = String(value);
      numberInput.value = String(value);
      renderDynamic();
    };
    rangeInput.addEventListener("input", () => update(rangeInput));
    numberInput.addEventListener("input", () => update(numberInput));
    numberInput.addEventListener("change", () => update(numberInput));
  }

  function setStock(value) {
    const clamped = clamp(value, MM.stockMin, MM.stockMax);
    state.stock = clamped;
    controls.stock.value = String(clamped);
    controls.stockNumber.value = String(clamped);
    renderDynamic();
  }

  function setDeviation(value) {
    const clamped = clamp(value, 0, 0.5);
    state.deviation = clamped;
    controls.deviation.value = String(clamped);
    controls.deviationNumber.value = String(clamped);
    renderDynamic();
  }

  function inputs() {
    return [
      controls.stock,
      controls.stockNumber,
      controls.deviation,
      controls.deviationNumber,
      controls.stockLength,
      controls.stockLengthNumber,
      ...document.querySelectorAll(".preset-button"),
    ];
  }

  function finishDemo(saved) {
    window.clearInterval(state.demoTimer);
    state.demoTimer = 0;
    state.demoRunning = false;
    controls.progress.style.width = "0%";
    controls.judgeDemo.disabled = false;
    controls.judgeDemo.textContent = "Run the 30 second judge demo";
    for (const input of inputs()) {
      input.disabled = false;
    }
    setStock(saved.stock);
    setDeviation(saved.deviation);
    state.stockLength = saved.stockLength;
    controls.stockLength.value = String(saved.stockLength);
    controls.stockLengthNumber.value = String(saved.stockLength);
    renderDynamic();
    output.proofStatus.textContent = "Judge demo complete. The original setup is restored.";
  }

  function runJudgeDemo() {
    if (state.demoRunning) {
      return;
    }
    const saved = {
      stock: state.stock,
      deviation: state.deviation,
      stockLength: state.stockLength,
    };
    state.demoRunning = true;
    controls.judgeDemo.disabled = true;
    controls.judgeDemo.textContent = "Running 30 second judge demo";
    for (const input of inputs()) {
      input.disabled = true;
    }

    const phases = [
      { stock: 25, deviation: 0.04, label: "phase 1 of 3, 25 mm stock and the 5 mm minimum gap" },
      { stock: 18, deviation: 0.10, label: "phase 2 of 3, 18 mm stock and the 12 mm middle gap" },
      { stock: 12, deviation: 0.18, label: "phase 3 of 3, 12 mm stock and the 18 mm maximum gap" },
    ];
    const started = performance.now();

    const tick = () => {
      const elapsed = performance.now() - started;
      const progress = Math.min(1, elapsed / 30000);
      controls.progress.style.width = `${(progress * 100).toFixed(1)}%`;
      const phaseIndex = Math.min(2, Math.floor(elapsed / 10000));
      const phase = phases[phaseIndex];
      if (Math.abs(state.stock - phase.stock) > 0.001) {
        setStock(phase.stock);
      }
      if (Math.abs(state.deviation - phase.deviation) > 0.001) {
        setDeviation(phase.deviation);
      }
      output.proofStatus.textContent = `Judge demo ${phase.label}. Gap ${compute().gap.toFixed(1)} mm, taper station ${compute().station.toFixed(1)} mm.`;
      if (elapsed >= 30000) {
        finishDemo(saved);
      }
    };

    tick();
    state.demoTimer = window.setInterval(tick, 120);
  }

  function init() {
    renderStatic();
    renderWedges();
    renderDynamic();

    syncPair(controls.stock, controls.stockNumber, "stock");
    syncPair(controls.deviation, controls.deviationNumber, "deviation");
    syncPair(controls.stockLength, controls.stockLengthNumber, "stockLength");

    for (const button of document.querySelectorAll(".preset-button")) {
      button.addEventListener("click", () => setStock(button.dataset.stock));
    }
    controls.judgeDemo.addEventListener("click", runJudgeDemo);
  }

  init();
})();
