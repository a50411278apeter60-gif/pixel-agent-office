/*
 * crisp-text.js — 픽셀 글꼴(FS Pixel Sans)을 그대로 쓰면서 숫자·영문이 뭉개지지 않게.
 *
 * 뭉개지는 원인
 *  1) 픽셀 글꼴은 설계 격자(짝수 px)에 맞을 때만 선이 또렷하다. 11px·13px 같은 홀수 크기와
 *     안티에일리어싱이 겹치면 숫자·영문 획이 회색으로 번진다.
 *  2) 어두운 배경 위 흐린 회색 글씨는 대비가 낮아 더 안 보인다.
 *
 * 해결(글꼴은 바꾸지 않는다)
 *  - 안티에일리어싱 끄기(-webkit-font-smoothing:none) + geometricPrecision
 *  - 작은 글씨 크기를 짝수 px 로 맞추고 최소 12px 보장
 *  - letter-spacing 0, 소수점 크기 금지
 *  - 작은 글씨의 흐린 색을 밝게 보정(대비 확보)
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
    /* 픽셀 글꼴은 자간이 벌어지면 획이 어긋난다 */
    'body *{letter-spacing:normal !important;word-spacing:normal !important;font-kerning:none !important;}',
    /* 작은 라벨은 배경과 확실히 갈라지게 */
    'body *{text-shadow:none !important;}'
  ].join('\n');
  if (!document.getElementById('pa-crisp-text-style')) {
    (document.head || document.documentElement).appendChild(style);
  }

  function isPixel(el, cs) {
    return (cs.fontFamily || '').indexOf(PIXEL_FONT) >= 0;
  }

  function snap(px, room, need) {
    // room: 지금 들어갈 수 있는 폭, need: 원래 크기로 그렸을 때 필요한 폭
    var n = Math.round(px);
    if (n % 2) n += 1;                       // 우선 짝수로 올려 또렷하게
    var limit = (need > 0 && room > 0) ? Math.floor(n * room / need) : n;
    if (limit < n) {                         // 올리면 넘칠 때는 내림
      n = limit;
      if (n % 2) n -= 1;
    }
    if (n < MIN_PX) {
      // 최소 크기로도 자리가 모자라면 억지로 키우지 않는다(눌린 느낌의 원인)
      var fitsMin = (need > 0 && room > 0) ? (MIN_PX * need / Math.max(px, 1)) <= room : true;
      n = fitsMin ? MIN_PX : Math.max(8, Math.floor(px));
    }
    return Math.max(8, n);
  }

  function luminance(rgb) {
    var m = /rgba?\(([^)]+)\)/.exec(rgb || '');
    if (!m) return 1;
    var p = m[1].split(',').map(function (x) { return parseFloat(x); });
    return (0.299 * p[0] + 0.587 * p[1] + 0.114 * p[2]) / 255;
  }

  function brighten(el, cs) {
    var lum = luminance(cs.color);
    if (lum >= 0.62) return false;
    var alpha = 1;
    var m = /rgba\(([^)]+)\)/.exec(cs.color || '');
    if (m) {
      var parts = m[1].split(',');
      if (parts.length > 3) alpha = parseFloat(parts[3]);
    }
    // 흐린 회색 → 밝은 회백색(대비 확보). 완전 투명 요소는 건드리지 않는다.
    if (alpha < 0.35) return false;
    el.style.setProperty('color', 'rgba(232,232,244,' + Math.max(0.85, alpha) + ')', 'important');
    return true;
  }

  function crisp() {
    var els = document.querySelectorAll('body *');
    var fixed = 0;
    for (var i = 0; i < els.length; i++) {
      var el = els[i];
      if (el.id === 'pa-dock' || (el.closest && el.closest('#pa-dock'))) continue; // 우리 패널은 별도 규칙
      var hasText = false;
      for (var k = 0; k < el.childNodes.length; k++) {
        var n = el.childNodes[k];
        if (n.nodeType === 3 && n.nodeValue && n.nodeValue.trim()) { hasText = true; break; }
      }
      if (!hasText) continue;
      var cs = getComputedStyle(el);
      if (!isPixel(el, cs)) continue;
      var size = parseFloat(cs.fontSize) || 0;
      if (!size) continue;
      // 인라인 요소는 clientWidth 가 0/1 로 나와 폭 판단이 불가능하다 → 건드리지 않는다
      if (cs.display === 'inline' || cs.display === 'inline-block' && el.clientWidth < 12) continue;
      var room = el.clientWidth || 0;
      var need = el.scrollWidth || 0;
      if (room > 0 && room < 12) continue;   // 폭이 1px 같은 라벨은 건드리면 오히려 눌린다
      var target = snap(size, room, need);
      if (Math.abs(target - size) > 0.4) {
        el.style.setProperty('font-size', target + 'px', 'important');
        fixed += 1;
      }
      // 한 줄짜리 라벨이 칸보다 길면 말줄임 처리
      var single = cs.whiteSpace === 'nowrap' || (need > room + 1 && room > 0 && el.children.length === 0);
      if (single && need > room + 1 && room > 0) {
        el.style.setProperty('overflow', 'hidden', 'important');
        el.style.setProperty('text-overflow', 'ellipsis', 'important');
        el.style.setProperty('white-space', 'nowrap', 'important');
        fixed += 1;
      }
      if (size <= 15 && brighten(el, cs)) fixed += 1;
    }
    return fixed;
  }

  var timer = setInterval(crisp, 900);
  window.addEventListener('load', function () { setTimeout(crisp, 500); });

  /* React 가 자주 다시 그려 인라인 스타일이 초기화되므로, DOM 변화 즉시 다시 적용한다. */
  var pending = null;
  function schedule() {
    if (pending) return;
    pending = setTimeout(function () { pending = null; crisp(); }, 60);
  }
  try {
    var mo = new MutationObserver(schedule);
    mo.observe(document.documentElement, { childList: true, subtree: true, characterData: true, attributes: true,
                                          attributeFilter: ['style', 'class'] });
  } catch (e) { /* 관찰 실패해도 인터벌이 처리한다 */ }
  window.__paCrispText = crisp;
})();
