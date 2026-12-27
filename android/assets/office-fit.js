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

  var COLS = 21;
  var ROWS = 22;

  var style = document.createElement('style');
  style.id = 'pa-office-fit-style';
  style.textContent = [
    /* 오피스 캔버스: 격자 비율 고정 + 가운데 정렬 */
    'canvas.pa-office-fit{',
    '  aspect-ratio:var(--pa-office-ratio, ' + COLS + ' / ' + ROWS + ') !important;',
    '  width:auto !important;',
    '  height:100% !important;',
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
        document.documentElement.style.setProperty('--pa-office-ratio', cols + ' / ' + rows);
      })
      .catch(function () {});
  }
  syncRatio();
  setInterval(syncRatio, 3000);

  function isOfficeCanvas(c) {
    if (!c || c.tagName !== 'CANVAS') return false;
    if (c.classList.contains('pa-office-fit')) return true;
    var r = c.getBoundingClientRect();
    // 오피스 캔버스는 화면 폭을 거의 다 쓰는 큰 캔버스다(스프라이트·미니맵 제외)
    if (r.width < 240 || r.height < 100) return false;
    if (r.width < window.innerWidth * 0.6) return false;
    return true;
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
    }
  }

  var pending = false;
  function schedule() {
    if (pending) return;
    pending = true;
    setTimeout(function () { pending = false; try { fit(); shellFit(); } catch (e) { /* 무시 */ } }, 60);
  }

  window.addEventListener('resize', schedule);
  window.addEventListener('orientationchange', schedule);
  document.addEventListener('DOMContentLoaded', schedule);
  schedule(); shellFit();
  // 캔버스는 React 가 다시 만들 수 있으므로 주기적으로도 확인한다(가벼운 작업)
  setInterval(function () { fit(); shellFit(); }, 1000);
  window.__paOfficeFit = fit;
})();
