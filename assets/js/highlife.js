/* news-tapestry 页的可运行画布。
   规则、参数、颜色、绘制顺序都照搬项目里的 sketch.js（v2），只去掉了新闻和情绪模型。
   改这里之前先对照原代码：页面上写着「和项目用同一套规则与参数」。

   结构：<figure data-live="highlife"> 里先放静态图，JS 跑起来后换成画布，
   并把 #bands 表格里的档位名变成按钮。没有 JS 时读者看到的就是静态图和普通表格。 */

(function () {
  "use strict";

  var fig = document.querySelector('[data-live="highlife"]');
  var table = document.getElementById("bands");
  if (!fig || !table) return;

  // 顺序与表格一致：step 帧数 / 突变率 / 初始密度 / 背景层透明度 / 光晕透明度
  var BANDS = [
    { c: [255, 223, 0],   step: 3,  mut: 0.005,  seed: 0.4,  wash: 20, glow: 30 },
    { c: [0, 255, 127],   step: 5,  mut: 0.002,  seed: 0.3,  wash: 35, glow: 15 },
    { c: [100, 149, 237], step: 8,  mut: 0.001,  seed: 0.25, wash: 40, glow: 0 },
    { c: [220, 20, 60],   step: 12, mut: 0.0005, seed: 0.2,  wash: 50, glow: 0 },
    { c: [75, 0, 130],    step: 20, mut: 0,      seed: 0.15, wash: 60, glow: 0 }
  ];

  var small = window.innerWidth <= 768;
  var W = small ? 350 : 800, H = small ? 250 : 500, S = small ? 6 : 8;
  var COLS = Math.floor(W / S), ROWS = Math.floor(H / S);

  var canvas = document.createElement("canvas");
  canvas.width = W;
  canvas.height = H;
  canvas.setAttribute("role", "img");
  canvas.setAttribute("aria-label", "Cellular automaton running in the selected sentiment band");
  var ctx = canvas.getContext("2d");

  var grid = new Uint8Array(COLS * ROWS), next = new Uint8Array(COLS * ROWS);
  var band = 1, frame = 0, gen = 0, alive = 0;

  function reseed() {
    alive = 0;
    for (var k = 0; k < grid.length; k++) alive += grid[k] = Math.random() < BANDS[band].seed ? 1 : 0;
    gen = 0;
  }

  function step() {
    var mut = BANDS[band].mut;
    alive = 0;
    for (var y = 0; y < ROWS; y++) {
      var up = ((y + ROWS - 1) % ROWS) * COLS, mid = y * COLS, dn = ((y + 1) % ROWS) * COLS;
      for (var x = 0; x < COLS; x++) {
        var l = (x + COLS - 1) % COLS, r = (x + 1) % COLS;
        var n = grid[up + l] + grid[up + x] + grid[up + r] + grid[mid + l] + grid[mid + r] +
                grid[dn + l] + grid[dn + x] + grid[dn + r];
        var on = grid[mid + x] ? (n === 2 || n === 3) : (n === 3 || n === 6);
        if (!on && Math.random() < mut) on = true;
        alive += next[mid + x] = on ? 1 : 0;
      }
    }
    var t = grid; grid = next; next = t;
    gen++;
  }

  function draw() {
    var b = BANDS[band], rgb = b.c.join(",");
    ctx.fillStyle = "rgba(20,20,30," + b.wash / 255 + ")";
    ctx.fillRect(0, 0, W, H);
    // 逐列逐格，先光晕后实心，和 sketch.js 的 renderAutomata 顺序一致
    var solid = "rgb(" + rgb + ")", halo = b.glow > 5 ? "rgba(" + rgb + "," + b.glow / 255 + ")" : "";
    ctx.fillStyle = solid;
    for (var i = 0; i < COLS; i++) {
      for (var j = 0; j < ROWS; j++) {
        if (!grid[j * COLS + i]) continue;
        if (halo) {
          ctx.fillStyle = halo;
          ctx.fillRect(i * S - 1, j * S - 1, S + 2, S + 2);
          ctx.fillStyle = solid;
        }
        ctx.fillRect(i * S, j * S, S - 1, S - 1);
      }
    }
  }

  function tick() {
    if (frame++ % BANDS[band].step === 0) step();
    draw();
  }

  /* 控件 */
  var bar = document.createElement("div");
  bar.className = "live__bar";
  function button(text, fn) {
    var b = document.createElement("button");
    b.type = "button";
    b.textContent = text;
    b.addEventListener("click", fn);
    return b;
  }
  var toggle = button("Pause", function () { setRunning(!running); });
  var again = button("Reseed", function () { reseed(); draw(); report(); });
  var out = document.createElement("span");
  bar.append(toggle, again, out);

  function report() {
    out.textContent = "generation " + gen + ", " + alive + " of " + grid.length + " cells alive";
  }

  var rows = table.querySelectorAll("tbody tr"), picks = [];
  rows.forEach(function (tr, i) {
    var label = tr.querySelector("th span");
    var b = button(label.textContent, function () { select(i); });
    label.replaceWith(b);
    picks.push(b);
  });

  function select(i) {
    band = i;
    picks.forEach(function (b, k) { b.setAttribute("aria-pressed", String(k === i)); });
    reseed();
    draw();
    report();
  }

  /* 循环。原项目按 60fps 的帧数计时，这里用固定步长，
     高刷新率屏幕上速度不变。只在画布可见、且没有暂停时运行。 */
  var running = !window.matchMedia("(prefers-reduced-motion: reduce)").matches;
  var visible = false, last = 0, acc = 0, raf = 0, reported = 0;

  function loop(now) {
    raf = requestAnimationFrame(loop);
    acc += Math.min(now - last, 100);
    last = now;
    while (acc >= 1000 / 60) { tick(); acc -= 1000 / 60; }
    if (now - reported > 250) { report(); reported = now; }
  }
  function sync() {
    cancelAnimationFrame(raf);
    if (running && visible) { last = performance.now(); acc = 0; raf = requestAnimationFrame(loop); }
  }
  function setRunning(on) {
    running = on;
    toggle.textContent = on ? "Pause" : "Run";
    report();
    sync();
  }

  fig.querySelector("img").replaceWith(canvas);
  canvas.after(bar);
  var live = fig.querySelector("[data-live-caption]");
  live.previousElementSibling.remove();
  live.hidden = false;

  ctx.fillStyle = "rgb(20,20,30)";
  ctx.fillRect(0, 0, W, H);
  select(1);
  setRunning(running);
  if (!running) for (var k = 0; k < 300; k++) tick();   // 减少动效：给一张跑过一会儿的静止画面
  report();

  new IntersectionObserver(function (es) {
    visible = es[es.length - 1].isIntersecting;
    sync();
  }).observe(canvas);
})();
