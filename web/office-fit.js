/*
 * office-fit.js — 오피스 화면 비율 고정 (데스크톱/모바일 동일한 모습)
 *
 * 원본 UI 는 오피스 캔버스를 "남은 공간 전부"에 맞춰 그린다. 그래서 넓은
 * 데스크톱 창(예: 1180×780)에서는 캔버스가 1180×295 처럼 납작해져 바닥 타일과
 * 캐릭터가 세로로 눌리고, 휴대폰(412×860)에서는 거의 정사각형으로 보인다.
 * 같은 사무실이 화면 크기에 따라 다르게 보이던 원인이다.
 *
 * 해결: 오피스 격자 비율(21칸 × 22칸)을 유지한 채 가운데 정렬한다.
 *  - 넓은 창: 세로 높이에 맞춰 정사각형에 가까운 오피스가 가운데 놓인다.
 *  - 휴대폰: 지금과 동일(폭이 모자라면 max-width 로 잘리므로 모습이 그대로다).
 */
(function () {
  'use strict';

  /*
   * 안전장치: 이 스크립트는 원본 앱 위에 얹는 보조 기능이다.
   * 어떤 이유로든 예외가 반복되면 스스로 멈춰 원본 화면이 그려지는 것을 방해하지 않는다.
   */
  var failCount = 0;
  var disabled = false;
  function safe(fn) {
    return function () {
      if (disabled) return;
      try { return fn.apply(this, arguments); }
      catch (e) {
        failCount += 1;
        if (failCount >= 5) { disabled = true; try { console.warn('[office-fit] 비활성화:', e && e.message); } catch (x) {} }
      }
    };
  }

  var COLS = 21;
  var ROWS = 22;

  var style = document.createElement('style');
  style.id = 'pa-office-fit-style';
  style.textContent = [
    /* 오피스 캔버스: 격자 비율 고정 + 가운데 정렬 */
    'canvas.pa-office-fit{',
    '  width:auto !important;',
    '  height:auto !important;',
    '  max-width:100% !important;',
    '  max-height:100% !important;',
    '  margin:auto !important;',
    '  image-rendering:pixelated;',
    '}',
    /* 캔버스를 감싸는 영역도 가운데 정렬해 좌우 여백이 생겨도 사무실이 중앙에 오게 한다 */
    'div.pa-office-host{display:flex !important;align-items:center !important;justify-content:center !important;}'
  ,
    /* 하단 채팅 막대도 같은 폭으로 맞춰 모바일과 같은 구성으로 보이게 */
    '@media (min-width:940px){',
    '  #pa-dock{max-width:820px !important;margin-left:auto !important;margin-right:auto !important;border-radius:12px 12px 0 0;}',
    '}'
  ].join('\n');
  if (!document.getElementById('pa-office-fit-style')) {
    (document.head || document.documentElement).appendChild(style);
  }


  /*
   * 레이아웃마다 칸 수가 다를 수 있으므로, 실제 레이아웃의 cols/rows 로 비율을 맞춘다.
   * (예전에는 21:22 로 고정해서, 다른 크기의 레이아웃을 고르면 사무실이 눌려 보였다)
   */
  var ratioKey = '';
  function syncRatio() {
    fetch('/api/layout', { cache: 'no-store' })
      .then(function (r) { return r.json(); })
      .then(function (j) {
        var cols = (j && (j.cols || (j.layout && j.layout.cols))) || COLS;
        var rows = (j && (j.rows || (j.layout && j.layout.rows))) || ROWS;
        var key = cols + 'x' + rows;
        if (key === ratioKey) return;
        ratioKey = key;
        layoutRatio = { cols: cols, rows: rows };
        document.documentElement.style.setProperty('--pa-office-ratio', cols + ' / ' + rows);
        fitAll();
      })
      .catch(function () {});
  }
  syncRatio();
  setInterval(function () { if (!disabled) syncRatio(); }, 3000);



  /*
   * 캔버스 크기를 바꾼 뒤 앱이 내부 버퍼를 다시 재도록 resize 를 한 번 알린다.
   * 단, resize 가 또 크기 변화를 일으켜 되먹임(무한 루프)이 되지 않도록
   *  - 같은 크기에는 다시 알리지 않고
   *  - 전체 6회까지만 알린다.
   */
  var remindTimer = null;
  var remindCount = 0;
  var remindKey = '';
  function scheduleReminder(key) {
    if (key && key === remindKey) return;
    if (remindCount >= 6) return;
    remindKey = key || '';
    remindCount += 1;
    if (remindTimer) clearTimeout(remindTimer);
    remindTimer = setTimeout(function () {
      remindTimer = null;
      try { window.dispatchEvent(new Event('resize')); } catch (e) { /* 무시 */ }
    }, 150);
  }

  /* 비율을 지키는 최대 크기로 캔버스를 직접 배치한다(찌그러짐 방지) */


  var layoutRatio = { cols: COLS, rows: ROWS };
  function fitCanvasSize(c) {
    var host = c.parentElement;
    if (!host) return;
    var box = host.parentElement || host;
    var cs = getComputedStyle(box);
    var boxW = box.clientWidth - (parseFloat(cs.paddingLeft) || 0) - (parseFloat(cs.paddingRight) || 0);
    var boxH = box.clientHeight - (parseFloat(cs.paddingTop) || 0) - (parseFloat(cs.paddingBottom) || 0);
    if (!boxW || !boxH) return;
    var raw = Math.min(boxW / layoutRatio.cols, boxH / layoutRatio.rows);
    if (!(raw > 0.5)) return;
    /*
     * 배율은 '공간을 꽉 채우는' 값으로 둔다(정수로 내리면 오피스가 작아져 빈 공간이 크게 남는다).
     * 이름표가 어긋났던 진짜 원인은 배율의 소수 여부가 아니라
     * '캔버스 CSS 크기와 내부 버퍼 크기가 달라' 생긴 왜곡이었다.
     * 컨테이너와 캔버스 크기를 같게 유지하면 타일과 이름표가 같은 배율로 그려져 정렬된다.
     */
    var scale = raw;
    var w = Math.round(layoutRatio.cols * scale);
    var h = Math.round(layoutRatio.rows * scale);
    /*
     * 원본 앱은 '컨테이너 크기'로 캔버스 내부 버퍼를 잡고 그 안에 오피스를 채워 그린다.
     * 그래서 캔버스만 줄이면 버퍼는 넓은 채로 남아 타일이 가로로 늘어나 보인다(눌림).
     * → 컨테이너(부모)를 격자 비율 크기로 만들고, 캔버스는 그 100% 로 둔다.
     */
    var key = w + 'x' + h;
    if (host.dataset.paFit === key) return;
    host.dataset.paFit = key;
    host.style.setProperty('width', w + 'px', 'important');
    host.style.setProperty('height', h + 'px', 'important');
    host.style.setProperty('flex', '0 0 auto', 'important');
    c.style.setProperty('width', '100%', 'important');
    c.style.setProperty('height', '100%', 'important');
    scheduleReminder(key);
  }

  function fitAll() {
    var list = document.querySelectorAll('canvas');
    for (var i = 0; i < list.length; i++) {
      if (isOfficeCanvas(list[i])) fitCanvasSize(list[i]);
    }
  }

  function isOfficeCanvas(c) {
    if (!c || c.tagName !== 'CANVAS') return false;
    if (c.classList.contains('pa-office-fit')) return true;
    var r = c.getBoundingClientRect();
    // 오피스 캔버스 = 가장 큰 캔버스. (예전엔 '화면 폭의 60% 이상'을 요구해서,
    //  사이드바·패널이 있는 좁은 창에서는 오피스를 못 찾아 원본의 '남은 공간 채우기'
    //  크기 그대로 그려져 타일이 찌그러졌다)
    if (r.width < 200 || r.height < 150) return false;
    var biggest = 0;
    var list = document.querySelectorAll('canvas');
    for (var i = 0; i < list.length; i++) {
      var rr = list[i].getBoundingClientRect();
      biggest = Math.max(biggest, rr.width * rr.height);
    }
    return r.width * r.height >= biggest * 0.9;
  }


  /*
   * 넓은 데스크톱 창에서는 앱 전체를 휴대폰과 같은 한 줄 폭으로 가운데 놓는다.
   * (오피스·하단 막대·버튼 배치가 모바일과 같은 구성으로 보이게)
   */
  var SHELL_MAX = 0;   // 0 = 제한 없음(원본처럼 전체 폭 사용)
  function shellFit() {
    var wide = SHELL_MAX > 0 && window.innerWidth >= SHELL_MAX + 120;
    var el = document.querySelector('#root > div') || document.body.firstElementChild;
    if (!el || el.id === 'pa-dock') return;
    if (wide) {
      el.style.maxWidth = SHELL_MAX + 'px';
      el.style.marginLeft = 'auto';
      el.style.marginRight = 'auto';
      el.style.boxShadow = '0 0 0 1px rgba(255,255,255,.07)';
    } else {
      el.style.maxWidth = '';
      el.style.marginLeft = '';
      el.style.marginRight = '';
      el.style.boxShadow = '';
    }
  }

  function fit() {
    var list = document.querySelectorAll('canvas');
    for (var i = 0; i < list.length; i++) {
      var c = list[i];
      if (!isOfficeCanvas(c)) continue;
      if (!c.classList.contains('pa-office-fit')) c.classList.add('pa-office-fit');
      var host = c.parentElement;
      if (host && !host.classList.contains('pa-office-host')) {
        host.classList.add('pa-office-host');
      }
      fitCanvasSize(c);            // 비율을 지키는 크기로 직접 배치
    }
  }

  var pending = false;
  function schedule() {
    if (pending) return;
    pending = true;
    setTimeout(safe(function () { pending = false; fit(); shellFit(); }), 60);
  }

  window.addEventListener('resize', schedule);
  window.addEventListener('orientationchange', schedule);
  document.addEventListener('DOMContentLoaded', schedule);
  schedule(); shellFit();
  // 캔버스는 React 가 다시 만들 수 있으므로 주기적으로도 확인한다(가벼운 작업)
  setInterval(safe(function () { fit(); shellFit(); }), 1000);
  window.__paOfficeFit = fit;
})();
