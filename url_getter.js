(function () {
  'use strict';

  // 备注：用于在微信公众号后台页面拦截接口响应并提取文章链接。

  // 防止重复安装
  if (window._wxCollectorRunning) {
    console.warn('[!] 检测到旧实例，先清理...');
    window._wxCollectorRunning = false;
  }
  window._wxCollectorRunning = true;

  const CONFIG = {
    TARGET_URL_KEYWORD: 'list_ex',
    PAGE_CLICK_INTERVAL: 2500,
    MAX_WAIT_RESPONSE: 10000,
    AUTO_STOP_ON_COMPLETE: true,
  };

  const STATE = {
    allArticles: [],
    isRunning: false,
    currentPage: 1,
    totalCount: null,
    pendingResponse: null,
    hasFirstPageData: false,
    interceptInstalled: false,
  };

  // ============================================================
  // 核心：统一响应处理
  // ============================================================
  function handleResponse(responseText) {
    let outerJson;
    try {
      outerJson = JSON.parse(responseText);
    } catch (e) {
      return;
    }

    if (!outerJson.publish_page) return;

    const publishPage = typeof outerJson.publish_page === 'string'
      ? JSON.parse(outerJson.publish_page)
      : outerJson.publish_page;

    if (STATE.totalCount === null && publishPage.total_count !== undefined) {
      STATE.totalCount = publishPage.total_count;
      console.log(`%c[i] 总文章数: ${STATE.totalCount}`, 'color: #2196F3;');
    }

    const publishList = publishPage.publish_list || [];
    let pageCount = 0;

    publishList.forEach((publishItem) => {
      const publishInfo = publishItem.publish_info;
      if (!publishInfo) return;

      const infoObj = typeof publishInfo === 'string'
        ? JSON.parse(publishInfo)
        : publishInfo;

      (infoObj.appmsgex || []).forEach((article) => {
        const title = article.title || '';
        const link  = article.link || article.content_url || '';
        const date  = article.create_time
          ? new Date(article.create_time * 1000).toISOString().slice(0, 10)
          : '';

        if (title && link && !STATE.allArticles.some(a => a.link === link)) {
          STATE.allArticles.push({ title, link, date });
          pageCount++;
        }
      });
    });

    STATE.hasFirstPageData = true;
    console.log(
      `%c[+] 第 ${STATE.currentPage} 页 +${pageCount} 篇，累计 ${STATE.allArticles.length} 篇`,
      'color: #FF9800;'
    );

    if (STATE.pendingResponse) {
      STATE.pendingResponse(pageCount);
      STATE.pendingResponse = null;
    }
  }

  // ============================================================
  // 拦截器：XHR
  // ============================================================
  function installXHRInterceptor() {
    const OriginalXHR = window.XMLHttpRequest;

    function PatchedXHR() {
      const xhr = new OriginalXHR();
      const originalOpen = xhr.open.bind(xhr);
      const originalSend = xhr.send.bind(xhr);
      let _url = '';

      xhr.open = function (method, url, ...rest) {
        _url = url;
        return originalOpen(method, url, ...rest);
      };

      xhr.send = function (...args) {
        if (_url.includes(CONFIG.TARGET_URL_KEYWORD)) {
          xhr.addEventListener('readystatechange', function () {
            if (xhr.readyState === 4 && xhr.status === 200) {
              handleResponse(xhr.responseText);
            }
          });
        }
        return originalSend(...args);
      };

      return xhr;
    }

    PatchedXHR.prototype = OriginalXHR.prototype;
    window.XMLHttpRequest = PatchedXHR;
    console.log('%c[✓] XHR 拦截器已安装', 'color: #4CAF50;');
  }

  // ============================================================
  // 拦截器：Fetch API（关键修复！）
  // ============================================================
  function installFetchInterceptor() {
    const originalFetch = window.fetch.bind(window);

    window.fetch = async function (input, init, ...rest) {
      const url = typeof input === 'string' ? input : input?.url || '';

      if (url.includes(CONFIG.TARGET_URL_KEYWORD)) {
        console.log('[调试] Fetch 拦截到请求:', url.split('?')[0]);
        try {
          const response = await originalFetch(input, init, ...rest);
          const cloned = response.clone();
          cloned.text().then(text => handleResponse(text)).catch(() => {});
          return response;
        } catch (e) {
          throw e;
        }
      }

      return originalFetch(input, init, ...rest);
    };

    console.log('%c[✓] Fetch 拦截器已安装', 'color: #4CAF50;');
  }

  // ============================================================
  // 等待响应
  // ============================================================
  function waitForResponse() {
    return new Promise((resolve) => {
      STATE.pendingResponse = resolve;
      setTimeout(() => {
        if (STATE.pendingResponse === resolve) {
          STATE.pendingResponse = null;
          resolve(-1);
        }
      }, CONFIG.MAX_WAIT_RESPONSE);
    });
  }

  // ============================================================
  // 翻页：优先用输入框跳转（最稳定）
  // ============================================================
  function clickNextPage() {
    const pageNums = document.querySelectorAll('.weui-desktop-pagination__num');
    const currentPageInDOM = pageNums[0] ? parseInt(pageNums[0].textContent) : STATE.currentPage;
    const totalPages       = pageNums[1] ? parseInt(pageNums[1].textContent) : null;

    console.log(`[调试] DOM当前页: ${currentPageInDOM}, 总页: ${totalPages}`);

    if (totalPages && currentPageInDOM >= totalPages) {
      console.log('[i] 已到最后一页');
      return false;
    }

    const nextPage = currentPageInDOM + 1;

    // ── 方案1: 输入框跳转（最稳定）──────────────────────────
    const input   = document.querySelector('.weui-desktop-pagination__input');
    const jumpBtn = document.querySelector('.weui-desktop-pagination__form .weui-desktop-link');

    if (input && jumpBtn) {
      // 兼容 React/Vue 受控输入
      const nativeSetter = Object.getOwnPropertyDescriptor(
        window.HTMLInputElement.prototype, 'value'
      ).set;
      nativeSetter.call(input, String(nextPage));
      input.dispatchEvent(new Event('input',  { bubbles: true }));
      input.dispatchEvent(new Event('change', { bubbles: true }));

      setTimeout(() => jumpBtn.click(), 150);
      console.log(`[调试] 方案1：跳转到第 ${nextPage} 页`);
      return true;
    }

    // ── 方案2: 点击 > 箭头按钮 ──────────────────────────────
    // 找到包含上一页和下一页的容器，取最后一个可点击元素
    const navSpan = document.querySelector('.weui-desktop-pagination__nav');
    if (navSpan) {
      const btns = navSpan.querySelectorAll('a, button');
      // 最后一个按钮通常是下一页
      const lastBtn = btns[btns.length - 1];
      if (lastBtn) {
        console.log(`[调试] 方案2：点击容器内最后一个按钮`);
        lastBtn.click();
        return true;
      }
    }

    // ── 方案3: 直接点 > SVG 图标所在的可点击元素 ────────────
    const allBtns = document.querySelectorAll(
      '.weui-desktop-pagination a, .weui-desktop-pagination button'
    );
    if (allBtns.length >= 2) {
      const nextBtn = allBtns[allBtns.length - 1]; // 最后一个
      console.log(`[调试] 方案3：点击分页区最后一个按钮`);
      nextBtn.click();
      return true;
    }

    console.warn('[!] 所有方案均失败');
    return false;
  }

  // ============================================================
  // 主循环
  // ============================================================
  async function startCollecting() {
    if (STATE.isRunning) {
      console.warn('[!] 已在运行');
      return;
    }
    STATE.isRunning = true;
    window._wxCollectorRunning = true;

    console.log('%c[▶] 开始收集...', 'color: #9C27B0; font-size: 14px;');

    if (STATE.hasFirstPageData && STATE.allArticles.length > 0) {
      console.log(`[i] 已有 ${STATE.allArticles.length} 篇，直接开始翻页`);
    } else {
      console.log('[i] 等待第一页响应...');
      const r = await waitForResponse();
      if (r === -1) {
        console.error('[✗] 超时，请确认弹窗已打开');
        STATE.isRunning = false;
        return;
      }
    }

    while (STATE.isRunning) {
      if (STATE.totalCount !== null && STATE.allArticles.length >= STATE.totalCount) {
        console.log('%c[✓] 已收集全部', 'color: #4CAF50;');
        break;
      }

      await sleep(CONFIG.PAGE_CLICK_INTERVAL);
      if (!STATE.isRunning) break;

      const clicked = clickNextPage();
      if (!clicked) {
        console.log('%c[✓] 无更多页面', 'color: #4CAF50;');
        break;
      }

      STATE.currentPage++;
      console.log(`[→] 等待第 ${STATE.currentPage} 页...`);

      const r = await waitForResponse();
      if (r === -1) {
        console.warn(`[!] 第 ${STATE.currentPage} 页超时，停止`);
        break;
      }
    }

    console.log(
      `%c[✓] 完成！共 ${STATE.allArticles.length} 篇`,
      'color: #4CAF50; font-size: 16px; font-weight: bold;'
    );

    downloadCSV();
    STATE.isRunning = false;
  }

  // ============================================================
  // 导出
  // ============================================================
  function downloadCSV() {
    if (STATE.allArticles.length === 0) {
      console.warn('[!] 无数据');
      return;
    }
    const BOM = '\uFEFF';
    const rows = STATE.allArticles.map(({ title, link, date }) => [
      `"${title.replace(/"/g, '""')}"`,
      `"${link.replace(/"/g, '""')}"`,
      `"${date}"`,
    ]);
    const csv = BOM + [['标题','链接','发布日期'], ...rows].map(r => r.join(',')).join('\n');
    const blob = new Blob([csv], { type: 'text/csv;charset=utf-8;' });
    const a = document.createElement('a');
    a.href = URL.createObjectURL(blob);
    a.download = `微信文章_${STATE.allArticles.length}篇_${new Date().toISOString().slice(0,10)}.csv`;
    document.body.appendChild(a);
    a.click();
    document.body.removeChild(a);
    console.log(`%c[↓] 已下载: ${a.download}`, 'color: #2196F3;');
  }

  function sleep(ms) { return new Promise(r => setTimeout(r, ms)); }

  // ============================================================
  // 安装拦截器
  // ============================================================
  if (!window.__wxInterceptorInstalled) {
    installXHRInterceptor();
    installFetchInterceptor();
    window.__wxInterceptorInstalled = true;
  } else {
    console.log('[i] 拦截器已存在，跳过安装');
  }

  // ============================================================
  // 全局接口
  // ============================================================
  window._wxCollector = {
    start: startCollecting,
    stop: () => {
      STATE.isRunning = false;
      window._wxCollectorRunning = false;
      console.log('[■] 已停止');
      if (STATE.allArticles.length > 0) downloadCSV();
    },
    download: downloadCSV,
    getData: () => STATE.allArticles,
    getState: () => ({ ...STATE, pendingResponse: !!STATE.pendingResponse }),
    reset: () => {
      Object.assign(STATE, {
        allArticles: [], currentPage: 1, totalCount: null,
        isRunning: false, hasFirstPageData: false, pendingResponse: null
      });
      console.log('[↺] 已重置');
    },
    debugPagination: () => {
      document.querySelectorAll('[class*="pagination"]').forEach((el, i) => {
        console.log(`[${i}] ${el.className}\n`, el.innerHTML.slice(0, 400));
      });
    },
  };

  console.log('%c[✓] 工具就绪，运行 _wxCollector.start()', 'color:#9C27B0;font-weight:bold;');
})();
