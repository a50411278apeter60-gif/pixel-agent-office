/*
 * crisp-text.js — 픽셀 글꼴(FS Pixel Sans)을 유지하면서 숫자·영문을 또렷하게.
 *
 * 이전 버전의 문제: 자기 자신이 바꾼 font-size 를 다시 읽어 목표 크기를 계산해서,
 * "키운다 → 넘친다 → 줄인다 → 자리가 난다 → 다시 키운다" 를 반복하며 글자가
 * 커졌다 작아졌다 버벅였다. 또 style 속성 변화까지 관찰해 스스로를 다시 깨웠다.
 *
 * 이번 방식(깜빡임 없음):
 *  - 각 요소의 '원래' 글자 크기를 최초 1회만 기억(dataset.paBaseFs)하고, 그 값만 기준으로 삼는다.
 *  - 목표 크기는 그 원래 크기에서 한 번만 계산해 dataset.paTargetFs 에 저장한다.
 *  - 이미 목표대로면 아무 것도 하지 않는다(멱등). 다시 계산해도 같은 값이 나온다.
 *  - 스스로 바꾼 style 변화에는 반응하지 않는다(관찰은 자식/텍스트 변화만).
 */
(function () {
  'use strict';

  var PIXEL_FONT = 'FS Pixel Sans';
  var MIN_PX = 11;

  var style = document.createElement('style');
  style.id = 'pa-crisp-text-style';
  style.textContent = [
    'body, body *{',
    '  -webkit-font-smoothing:none !important;',
    '  -moz-osx-font-smoothing:grayscale !important;',
    '  text-rendering:geometricPrecision !important;',
    '  font-synthesis:none !important;',
    '}',
    'body *{letter-spacing:normal !important;word-spacing:normal !important;font-kerning:none !important;}',
    'body *{text-shadow:none !important;}'
  ].join('\n');
  if (!document.getElementById('pa-crisp-text-style')) {
    (document.head || document.documentElement).appendChild(style);
  }

  function isPixel(cs) {
    return (cs.fontFamily || '').indexOf(PIXEL_FONT) >= 0;
  }

  function evenDown(px) {
    var n = Math.round(px);
    if (n % 2) n -= 1;          // 내림 방향으로만 맞춘다(넘침 방지)
    return Math.max(MIN_PX, n);
  }

  function luminance(rgb) {
    var m = /rgba?\(([^)]+)\)/.exec(rgb || '');
    if (!m) return 1;
    var p = m[1].split(',').map(function (x) { return parseFloat(x); });
    return (0.299 * p[0] + 0.587 * p[1] + 0.114 * p[2]) / 255;
  }

  var applying = false;

  function crisp() {
    if (applying) return 0;
    applying = true;
    var fixed = 0;
    try {
      var els = document.querySelectorAll('body *');
      for (var i = 0; i < els.length; i++) {
        var el = els[i];
        if (el.id === 'pa-dock' || (el.closest && el.closest('#pa-dock'))) continue;
        var hasText = false;
        for (var k = 0; k < el.childNodes.length; k++) {
          var n = el.childNodes[k];
          if (n.nodeType === 3 && n.nodeValue && n.nodeValue.trim()) { hasText = true; break; }
        }
        if (!hasText) continue;
        var cs = getComputedStyle(el);
        if (!isPixel(cs)) continue;
        if (cs.display === 'inline') continue;               // 인라인은 폭 측정 불가

        // 원래 크기를 최초 1회만 기억한다(이후 우리가 바꾼 값에 영향받지 않음)
        var base = parseFloat(el.dataset.paBaseFs || '');
        if (!base) {
          base = parseFloat(cs.fontSize) || 0;
          if (!base) continue;
          el.dataset.paBaseFs = String(base);
        }
        if (!el.dataset.paTargetFs) {
          var room = el.clientWidth || 0;
          var need = el.scrollWidth || 0;
          var target = evenDown(base);
          if (room > 12 && need > room + 1) {
            // 원래 크기로도 넘치는 라벨은 더 줄이지 않고 말줄임으로 처리한다
            el.style.setProperty('overflow', 'hidden', 'important');
            el.style.setProperty('text-overflow', 'ellipsis', 'important');
            el.style.setProperty('white-space', 'nowrap', 'important');
          }
          el.dataset.paTargetFs = String(target);
        }
        var want = parseFloat(el.dataset.paTargetFs);
        if (want && Math.abs((parseFloat(cs.fontSize) || 0) - want) > 0.4) {
          el.style.setProperty('font-size', want + 'px', 'important');
          fixed += 1;
        }
        // 작은 글씨 대비 보정(한 번만)
        if (base <= 15 && !el.dataset.paBright) {
          el.dataset.paBright = '1';
          if (luminance(cs.color) < 0.62) {
            el.style.setProperty('color', 'rgba(232,232,244,0.9)', 'important');
            fixed += 1;
          }
        }
      }
    } finally {
      applying = false;
    }
    return fixed;
  }

  /* 화면이 다시 그려질 때만 한 번 더 적용한다(우리가 만든 style 변화에는 반응하지 않음) */
  var pending = null;
  function schedule() {
    if (pending) return;
    pending = setTimeout(function () { pending = null; crisp(); }, 200);
  }
  try {
    var mo = new MutationObserver(schedule);
    mo.observe(document.documentElement, { childList: true, subtree: true, characterData: true });
  } catch (e) { /* 관찰 실패해도 아래 인터벌이 처리 */ }

  window.addEventListener('load', function () { setTimeout(crisp, 300); });
  setInterval(crisp, 2500);
  window.__paCrispText = crisp;
})();
