/* 全站脚本：配色切换、复制 BibTeX、尊重「减少动效」。
   没有依赖。JS 没跑起来时页面内容完整可读，只是少了这几个便利。
   防闪烁的那行脚本内联在 <head>，不在这里。 */

(function () {
  "use strict";

  /* 配色：auto → light → dark。按钮默认 hidden，有 JS 才显示。 */
  var KEY = "pw-theme";
  var ORDER = ["auto", "light", "dark"];
  var btn = document.querySelector(".theme");
  var state = "auto";
  try { state = localStorage.getItem(KEY) || "auto"; } catch (e) {}
  if (ORDER.indexOf(state) === -1) state = "auto";

  function apply() {
    if (state === "auto") document.documentElement.removeAttribute("data-theme");
    else document.documentElement.setAttribute("data-theme", state);
    btn.textContent = "Colours: " + state;
  }

  if (btn) {
    btn.hidden = false;
    apply();
    btn.addEventListener("click", function () {
      state = ORDER[(ORDER.indexOf(state) + 1) % ORDER.length];
      try {
        if (state === "auto") localStorage.removeItem(KEY);
        else localStorage.setItem(KEY, state);
      } catch (e) {}
      apply();
    });
  }

  /* 复制 BibTeX */
  if (navigator.clipboard) {
    document.querySelectorAll(".bib").forEach(function (box) {
      var b = document.createElement("button");
      b.type = "button";
      b.textContent = "Copy";
      b.addEventListener("click", function () {
        navigator.clipboard.writeText(box.querySelector("pre").textContent).then(function () {
          b.textContent = "Copied";
          setTimeout(function () { b.textContent = "Copy"; }, 1500);
        });
      });
      box.appendChild(b);
    });
  }

  /* 演示视频默认自动循环。开了「减少动效」就停下来，给出播放控件。 */
  if (window.matchMedia("(prefers-reduced-motion: reduce)").matches) {
    document.querySelectorAll("video[autoplay]").forEach(function (v) {
      v.removeAttribute("autoplay");
      v.removeAttribute("loop");
      v.controls = true;
      v.pause();
    });
  }
})();
