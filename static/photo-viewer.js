// 证件照点击放大：原生 JS，无依赖。只读取页面上已有的图片地址，
// 不参与会话令牌 _s 的传递，多账号标签页互不干扰。
(function () {
  'use strict';

  var overlay = null;
  var bigImg = null;

  function ensureOverlay() {
    if (overlay) return;

    overlay = document.createElement('div');
    overlay.className = 'photo-lightbox';
    overlay.setAttribute('role', 'dialog');
    overlay.setAttribute('aria-label', '证件照大图');

    bigImg = document.createElement('img');
    bigImg.className = 'photo-lightbox-img';
    bigImg.alt = '证件照大图';

    var close = document.createElement('button');
    close.type = 'button';
    close.className = 'photo-lightbox-close';
    close.textContent = '\u00d7';
    close.setAttribute('aria-label', '关闭');
    close.addEventListener('click', closeViewer);

    overlay.appendChild(close);
    overlay.appendChild(bigImg);
    // 点遮罩空白处关闭；点在图片本身上不关闭，方便仔细查看
    overlay.addEventListener('click', function (e) {
      if (e.target === overlay) closeViewer();
    });
    document.body.appendChild(overlay);
  }

  function openViewer(src) {
    ensureOverlay();
    bigImg.src = src;
    overlay.classList.add('open');
    document.body.classList.add('lightbox-open');
  }

  function closeViewer() {
    if (!overlay) return;
    overlay.classList.remove('open');
    document.body.classList.remove('lightbox-open');
    bigImg.removeAttribute('src');
  }

  // 事件委托：模板里所有带 zoomable 类的证件照都可点，包括折叠面板里的图片
  document.addEventListener('click', function (e) {
    var t = e.target;
    if (t && t.classList && t.classList.contains('zoomable')) {
      e.preventDefault();
      openViewer(t.currentSrc || t.src);
    }
  });

  document.addEventListener('keydown', function (e) {
    if (e.key === 'Escape') closeViewer();
  });
})();
