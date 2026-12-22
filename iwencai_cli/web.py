from __future__ import annotations


ACCOUNT_MANAGER_HTML = r'''<!doctype html>
<html lang="zh-CN">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>问财账号管理</title>
  <style>
    :root {
      color-scheme: dark;
      --ink: #e6edf3;
      --muted: #9ca9b5;
      --line: #30363d;
      --panel: #161b22;
      --canvas: #0d1117;
      --accent: #2f81f7;
      --accent-dark: #58a6ff;
      --green: #3fb950;
      --yellow: #d29922;
      --red: #f85149;
    }

    * { box-sizing: border-box; }

    body {
      margin: 0;
      background: var(--canvas);
      color: var(--ink);
      font: 14px/1.5 "Segoe UI", "Microsoft YaHei", sans-serif;
    }

    .shell {
      width: min(1440px, calc(100% - 40px));
      margin: 0 auto;
      padding: 28px 0 48px;
    }

    header {
      display: flex;
      align-items: flex-start;
      justify-content: space-between;
      gap: 24px;
      margin-bottom: 22px;
    }

    h1, h2, p { margin: 0; }
    h1 { font-size: 24px; letter-spacing: 0; }
    h2 { font-size: 16px; }
    .subtitle { color: var(--muted); margin-top: 5px; }

    .service-state {
      color: var(--green);
      border-left: 3px solid var(--green);
      padding: 4px 0 4px 10px;
      white-space: nowrap;
    }
    .header-status { display: grid; gap: 8px; justify-items: end; }
    .current-account { color: var(--muted); font-size: 12px; text-align: right; }
    .current-query { color: var(--accent-dark); font-size: 12px; max-width: 420px; text-align: right; }

    .panel {
      background: var(--panel);
      border: 1px solid var(--line);
      border-radius: 6px;
      padding: 18px;
      margin-bottom: 16px;
    }

    .toolbar {
      display: flex;
      align-items: flex-end;
      justify-content: space-between;
      gap: 18px;
      flex-wrap: wrap;
    }

    .form-grid {
      display: grid;
      grid-template-columns: minmax(150px, 1.1fr) minmax(180px, 1.5fr) 110px auto;
      gap: 10px;
      flex: 1;
      min-width: min(100%, 700px);
    }

    label { display: grid; gap: 5px; color: var(--muted); font-size: 12px; }
    input {
      width: 100%;
      height: 36px;
      border: 1px solid #3d444d;
      border-radius: 4px;
      padding: 0 10px;
      color: var(--ink);
      background: #0d1117;
      font: inherit;
    }

    button {
      height: 36px;
      border: 1px solid #3d444d;
      border-radius: 4px;
      padding: 0 12px;
      background: #21262d;
      color: var(--ink);
      cursor: pointer;
      font: inherit;
      white-space: nowrap;
    }

    button:hover { border-color: var(--accent); color: var(--accent-dark); }
    button:disabled { opacity: .55; cursor: wait; }
    button.primary { border-color: var(--accent); background: var(--accent); color: #fff; }
    button.primary:hover { background: var(--accent-dark); color: #fff; }
    button.danger:hover { border-color: var(--red); color: var(--red); }

    .summary {
      display: grid;
      grid-template-columns: repeat(4, minmax(130px, 1fr));
      gap: 1px;
      background: var(--line);
      border: 1px solid var(--line);
      margin-bottom: 16px;
    }

    .metric { background: var(--panel); padding: 13px 16px; }
    .metric-label { color: var(--muted); font-size: 12px; }
    .metric-value { font-size: 20px; font-weight: 600; margin-top: 2px; }

    .table-wrap { overflow-x: auto; }
    table { width: 100%; border-collapse: collapse; min-width: 980px; }
    th, td { border-bottom: 1px solid var(--line); padding: 12px 10px; text-align: left; vertical-align: middle; }
    th { color: var(--muted); font-size: 12px; font-weight: 600; background: #21262d; white-space: nowrap; }
    tbody tr:last-child td { border-bottom: 0; }
    tbody tr:hover { background: #1c2128; }
    .account-name { font-weight: 600; }
    .account-notes, .secondary { color: var(--muted); font-size: 12px; margin-top: 2px; }
    .status { display: inline-flex; align-items: center; gap: 6px; white-space: nowrap; }
    .status::before { content: ""; width: 8px; height: 8px; border-radius: 50%; background: #6e7681; }
    .status.ok { color: var(--green); }
    .status.ok::before { background: var(--green); }
    .status.warn { color: var(--yellow); }
    .status.warn::before { background: var(--yellow); }
    .status.bad { color: var(--red); }
    .status.bad::before { background: var(--red); }
    .quota { min-width: 160px; }
    .quota-line { display: flex; justify-content: space-between; gap: 12px; }
    .quota-bar { height: 5px; background: #30363d; margin-top: 7px; border-radius: 3px; overflow: hidden; }
    .quota-fill { height: 100%; background: var(--accent); }
    .quota-fill.low { background: var(--yellow); }
    .quota-fill.empty { background: var(--red); }
    .tag { display: inline-block; border: 1px solid #388bfd; color: var(--accent-dark); padding: 2px 7px; border-radius: 3px; font-size: 12px; }
    .actions { display: flex; flex-wrap: wrap; gap: 6px; min-width: 360px; }
    .actions button { height: 30px; padding: 0 9px; font-size: 12px; }
    .empty { color: var(--muted); text-align: center; padding: 34px 10px; }
    .message { min-height: 22px; color: var(--muted); margin-top: 10px; }
    .message.warning { color: var(--yellow); }
    .message.error { color: var(--red); }
    .footnote { color: var(--muted); font-size: 12px; margin-top: 12px; }
    .guide-heading { margin-bottom: 14px; }
    .guide-grid { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 1px; background: var(--line); border: 1px solid var(--line); }
    .guide-item { min-width: 0; padding: 14px 16px; background: #0d1117; }
    .guide-item h3 { margin: 0 0 7px; font-size: 14px; }
    .guide-item p, .guide-list { color: var(--muted); font-size: 12px; }
    .guide-item p + p { margin-top: 6px; }
    .guide-list { margin: 0; padding-left: 18px; }
    .guide-list li + li { margin-top: 5px; }
    .guide-code { display: inline-block; margin-top: 7px; padding: 3px 6px; border: 1px solid var(--line); border-radius: 3px; color: var(--accent-dark); background: var(--panel); font: 12px/1.4 ui-monospace, SFMono-Regular, Consolas, monospace; }

    .tdx-heading { display: flex; justify-content: space-between; align-items: flex-start; flex-wrap: wrap; gap: 12px; }
    .tdx-heading a { color: var(--accent-dark); font-size: 12px; }
    .tdx-controls { display: flex; flex-wrap: wrap; gap: 8px; margin: 14px 0; }
    .tdx-summary { display: grid; grid-template-columns: repeat(4, minmax(0, 1fr)); gap: 12px; margin-bottom: 14px; }
    .tdx-summary-value { margin-top: 4px; overflow-wrap: anywhere; }
    .tdx-table { min-width: 760px; font-size: 12px; }
    .tdx-table th, .tdx-table td { padding: 9px 10px; }
    .tdx-node-reason { max-width: 300px; overflow-wrap: anywhere; }
    .tdx-tests { display: grid; gap: 18px; margin-top: 20px; padding-top: 18px; border-top: 1px solid var(--line); }
    .tdx-tests > div { min-width: 0; }
    .tdx-tests h3 { font-size: 14px; margin: 0 0 10px; }
    .tdx-form { display: flex; gap: 10px; align-items: flex-end; flex-wrap: wrap; }
    .tdx-code-field { flex: 1; min-width: min(100%, 240px); }
    .tdx-kline-code { width: 170px; }
    .tdx-count-field { width: 110px; }
    .tdx-form select { height: 36px; border: 1px solid #3d444d; border-radius: 4px; padding: 0 10px; color: var(--ink); background: var(--canvas); font: inherit; }
    .tdx-results { margin-top: 12px; min-width: 0; }
    .tdx-result-note { color: var(--muted); font-size: 12px; margin-bottom: 8px; overflow-wrap: anywhere; }
    .tdx-result-note.warning { color: var(--yellow); }
    .tdx-result-note.error { color: var(--red); }
    .tdx-result-table-wrap { max-height: 380px; overflow: auto; border: 1px solid var(--line); }
    .tdx-result-table-wrap th { position: sticky; top: 0; z-index: 1; }
    .tdx-quote-table { min-width: 1350px; }
    .tdx-up { color: var(--red); }
    .tdx-down { color: var(--green); }
    .tdx-details { font-size: 12px; color: var(--muted); margin-top: 10px; }
    .tdx-details summary { cursor: pointer; }
    .tdx-details pre { max-height: 260px; overflow: auto; padding: 10px; border: 1px solid var(--line); background: var(--canvas); white-space: pre-wrap; overflow-wrap: anywhere; }

    .modal-backdrop {
      position: fixed;
      inset: 0;
      z-index: 20;
      display: grid;
      place-items: center;
      padding: 20px;
      background: rgba(1, 4, 9, .72);
      opacity: 0;
      pointer-events: none;
      visibility: hidden;
      transition: opacity .16s ease, visibility .16s ease;
    }
    .modal-backdrop.open {
      opacity: 1;
      pointer-events: auto;
      visibility: visible;
    }
    .modal {
      width: min(100%, 440px);
      background: var(--panel);
      border: 1px solid #444c56;
      border-radius: 8px;
      box-shadow: 0 18px 55px rgba(0, 0, 0, .45);
      transform: translateY(8px) scale(.98);
      transition: transform .16s ease;
    }
    .query-run-modal { width: min(100%, 920px); }
    .query-input {
      width: 100%;
      min-height: 92px;
      resize: vertical;
      border: 1px solid #3d444d;
      border-radius: 4px;
      padding: 10px;
      color: var(--ink);
      background: #0d1117;
      font: inherit;
      line-height: 1.5;
    }
    .query-history { display: grid; gap: 6px; margin-top: 14px; }
    .query-history-title { color: var(--muted); font-size: 12px; }
    .query-history-list { display: flex; flex-wrap: wrap; gap: 6px; max-height: 112px; overflow-y: auto; }
    .query-history-item { height: auto; max-width: 100%; padding: 5px 8px; text-align: left; white-space: normal; overflow-wrap: anywhere; }
    .query-result-wrap { max-height: 430px; overflow: auto; border: 1px solid var(--line); }
    .query-result-table { min-width: 560px; font-size: 12px; }
    .query-result-table th { position: sticky; top: 0; z-index: 1; }
    .modal-backdrop.open .modal { transform: translateY(0) scale(1); }
    .modal-header {
      display: flex;
      align-items: flex-start;
      gap: 12px;
      padding: 20px 20px 14px;
    }
    .modal-mark {
      display: grid;
      flex: 0 0 32px;
      place-items: center;
      width: 32px;
      height: 32px;
      border: 1px solid #388bfd;
      border-radius: 6px;
      color: var(--accent-dark);
      font-size: 16px;
      font-weight: 700;
    }
    .modal-mark.success { border-color: rgba(63, 185, 80, .7); color: var(--green); }
    .modal-mark.failure { border-color: rgba(248, 81, 73, .7); color: var(--red); }
    .modal-title { font-size: 16px; font-weight: 600; line-height: 1.35; }
    .modal-subtitle { color: var(--muted); font-size: 12px; margin-top: 3px; }
    .modal-body { padding: 0 20px 18px; }
    .modal-copy { color: var(--muted); margin-bottom: 12px; }
    .modal-details {
      display: grid;
      gap: 1px;
      overflow: hidden;
      border: 1px solid var(--line);
      border-radius: 6px;
      background: var(--line);
    }
    .modal-detail {
      display: flex;
      justify-content: space-between;
      gap: 16px;
      padding: 10px 12px;
      background: #0d1117;
    }
    .modal-detail-label { color: var(--muted); }
    .modal-detail-value { max-width: 62%; overflow: hidden; font-weight: 600; text-align: right; text-overflow: ellipsis; white-space: nowrap; }
    .modal-detail-value.warning { color: var(--yellow); }
    .modal-detail-value.error { color: var(--red); white-space: normal; overflow-wrap: anywhere; }
    .modal-loading {
      display: inline-flex;
      align-items: center;
      gap: 8px;
      color: var(--accent-dark);
    }
    .modal-spinner {
      width: 14px;
      height: 14px;
      border: 2px solid #30363d;
      border-top-color: var(--accent);
      border-radius: 50%;
      animation: modal-spin .8s linear infinite;
    }
    @keyframes modal-spin { to { transform: rotate(360deg); } }
    .modal-actions {
      display: flex;
      justify-content: flex-end;
      gap: 8px;
      padding: 14px 20px 20px;
      border-top: 1px solid var(--line);
    }
    .modal-actions button { min-width: 88px; }

    @media (max-width: 760px) {
      .shell { width: min(100% - 24px, 1440px); padding-top: 18px; }
      header { display: block; }
      .service-state { display: inline-block; margin-top: 14px; }
      .header-status { justify-items: start; }
      .current-account { text-align: left; }
      .current-query { text-align: left; }
      .form-grid { grid-template-columns: 1fr 1fr; min-width: 100%; }
      .form-grid label:nth-child(2) { grid-column: span 2; }
      .form-grid button { width: 100%; }
      .summary { grid-template-columns: 1fr 1fr; }
      .panel { padding: 12px; }
      .guide-grid { grid-template-columns: 1fr; gap: 16px; }
      .modal-detail-value { max-width: 58%; }
      .query-run-modal { width: 100%; }
      .tdx-summary { grid-template-columns: 1fr 1fr; }
      .tdx-form > label { flex: 1 1 120px; width: auto; min-width: 0; }
      .tdx-form .tdx-code-field { flex-basis: 100%; }
      .tdx-form button { flex: 1 1 100%; }
    }
  </style>
</head>
<body>
  <main class="shell">
    <header>
      <div>
        <h1>问财账号管理</h1>
        <p class="subtitle">所有账号都通过浏览器扫码添加，第一个账号会自动成为主账号。</p>
      </div>
      <div class="header-status">
        <div class="service-state" id="service-state">服务连接中...</div>
        <div class="current-account" id="current-account">当前默认账号：未设置</div>
        <div class="current-query" id="current-query">当前查询：无</div>
      </div>
    </header>

    <section class="panel toolbar">
      <form id="account-form" class="form-grid">
        <label>账号名称
          <input name="name" required maxlength="80" placeholder="例如：主账号 / 策略账号 A">
        </label>
        <label>备注
          <input name="notes" maxlength="500" placeholder="可选">
        </label>
        <label>每日额度
          <input name="quota_limit" type="number" min="1" value="50" required>
        </label>
        <button class="primary" type="submit">添加并登录</button>
      </form>
      <button id="refresh-button" type="button">刷新列表</button>
      <div class="message" id="message" role="status"></div>
    </section>

    <section class="summary" aria-label="账号汇总">
      <div class="metric"><div class="metric-label">账号总数</div><div class="metric-value" id="total-count">0</div></div>
      <div class="metric"><div class="metric-label">已登录</div><div class="metric-value" id="logged-count">0</div></div>
      <div class="metric"><div class="metric-label">今日已用</div><div class="metric-value" id="used-count">0</div></div>
      <div class="metric"><div class="metric-label">今日剩余</div><div class="metric-value" id="remaining-count">0</div></div>
    </section>

    <section class="panel">
      <div class="table-wrap">
        <table>
          <thead>
            <tr>
              <th>账号</th>
              <th>登录状态</th>
              <th>今日额度</th>
              <th>最近查询</th>
              <th>最近检查</th>
              <th>默认账号</th>
              <th>操作</th>
            </tr>
          </thead>
          <tbody id="account-rows">
            <tr><td class="empty" colspan="7">正在读取账号...</td></tr>
          </tbody>
        </table>
      </div>
      <p class="footnote">每个账号使用独立的浏览器 profile 和登录态。登录检查只验证登录态，不消耗次数；查询会消耗 1 次额度，历史只保存查询语句。</p>
    </section>

    <section class="panel" aria-labelledby="tdx-title">
      <div class="tdx-heading">
        <div>
          <h2 id="tdx-title">通达信行情</h2>
          <p class="subtitle">独立行情服务，无需问财账号。股票行情仅在点击测试后获取。</p>
        </div>
        <a href="/api/docs/tdx-api.md" target="_blank" rel="noopener">查看 TDX 接入文档 ↗</a>
      </div>
      <div class="tdx-controls">
        <button type="button" id="tdx-refresh-status">刷新状态</button>
        <button type="button" id="tdx-refresh-hosts">刷新地址</button>
        <button type="button" id="tdx-preflight-hosts">节点验活</button>
        <span class="status" id="tdx-state" role="status">正在读取状态...</span>
      </div>
      <div class="tdx-summary" aria-label="TDX 节点汇总">
        <div><div class="metric-label">当前节点</div><div class="tdx-summary-value" id="tdx-active-endpoint">未选择</div></div>
        <div><div class="metric-label">已验活 / 全部节点</div><div class="tdx-summary-value" id="tdx-live-count">—</div></div>
        <div><div class="metric-label">最近地址刷新</div><div class="tdx-summary-value" id="tdx-last-refresh">未记录</div></div>
        <div><div class="metric-label">最近节点验活</div><div class="tdx-summary-value" id="tdx-last-preflight">未记录</div></div>
      </div>
      <details class="tdx-details">
        <summary>查看节点明细</summary>
        <div class="table-wrap">
          <table class="tdx-table">
            <thead><tr><th>节点</th><th>状态</th><th>成功次数</th><th>失败次数</th><th>平均响应</th><th>最近失败原因</th></tr></thead>
            <tbody id="tdx-host-rows"><tr><td class="empty" colspan="6">正在读取节点...</td></tr></tbody>
          </table>
        </div>
      </details>
      <p class="message" id="tdx-status-message" role="status" aria-live="polite"></p>
      <details class="tdx-details" id="tdx-maintenance-details" hidden>
        <summary>查看最近维护详情</summary>
        <pre id="tdx-maintenance-result"></pre>
      </details>

      <div class="tdx-tests">
        <div>
          <h3>批量行情测试</h3>
          <form id="tdx-quotes-form" class="tdx-form">
            <label class="tdx-code-field">沪深 A 股代码（最多 50 只，用逗号或空格分隔）
              <input name="codes" required value="600519,000001" placeholder="600519,000001" autocomplete="off">
            </label>
            <button class="primary" type="submit">获取行情</button>
          </form>
          <div id="tdx-quotes-result" class="tdx-results" role="status" aria-live="polite"><p class="tdx-result-note">尚未获取行情。</p></div>
        </div>
        <div>
          <h3>K 线测试</h3>
          <form id="tdx-kline-form" class="tdx-form">
            <label class="tdx-kline-code">沪深 A 股代码
              <input name="code" required pattern="[0-9]{6}" maxlength="6" value="600519" placeholder="600519" inputmode="numeric" autocomplete="off">
            </label>
            <label>周期
              <select name="period"><option value="1d">日线</option><option value="1m">1 分钟</option><option value="5m">5 分钟</option></select>
            </label>
            <label class="tdx-count-field">条数
              <input name="count" type="number" min="1" max="10000" value="60" required>
            </label>
            <button class="primary" type="submit">获取 K 线</button>
          </form>
          <div id="tdx-kline-result" class="tdx-results" role="status" aria-live="polite"><p class="tdx-result-note">尚未获取 K 线。</p></div>
        </div>
      </div>
      <p class="footnote">价格和成交额单位为元，成交量为手，涨跌幅为百分数；K 线不复权，时间为北京时间。</p>
    </section>

    <section class="panel" aria-labelledby="guide-title">
      <div class="guide-heading">
        <h2 id="guide-title">操作文档</h2>
      </div>
      <div class="guide-grid">
        <div class="guide-item">
          <h3>启动服务</h3>
          <p>在项目根目录运行命令，或双击 Windows 启动脚本：</p>
          <code class="guide-code">iwencai-server</code>
          <p>服务地址：<code class="guide-code">http://127.0.0.1:8765/</code></p>
        </div>
        <div class="guide-item">
          <h3>首次登录</h3>
          <ol class="guide-list">
            <li>填写账号名称、备注和每日额度。</li>
            <li>点击“添加并登录”，在弹出的 Chrome 窗口扫码。</li>
            <li>登录成功后，账号会保存到列表并自动成为默认账号。</li>
          </ol>
        </div>
        <div class="guide-item">
          <h3>账号操作</h3>
          <ul class="guide-list">
            <li>“检查”只验证登录状态，不消耗额度。</li>
            <li>“登录”用于登录态失效后重新扫码。</li>
            <li>“设为默认”切换默认账号，“额度”修改当天剩余次数。</li>
            <li>“退出”和“删除”会清理当前账号的登录态。</li>
          </ul>
        </div>
        <div class="guide-item">
          <h3>执行查询</h3>
          <p>在账号行选择“执行查询”，输入自然语言选股条件。每次真正开始的查询扣除 1 次额度，自动翻页不额外扣次。</p>
          <p>默认账号额度用尽或登录失效时，服务会自动切换到其他已登录且有剩余额度的账号。</p>
        </div>
        <div class="guide-item">
          <h3>接口调用</h3>
          <p>本机其他项目可以直接调用查询接口：</p>
          <code class="guide-code">POST /api/query</code>
          <p>完整接入文档可通过 <code class="guide-code">GET /api/docs/local-api</code> 获取。</p>
        </div>
      </div>
    </section>
  </main>

  <div class="modal-backdrop" id="query-modal-backdrop" aria-hidden="true">
    <section class="modal" role="dialog" aria-modal="true" aria-labelledby="query-modal-title">
      <div class="modal-header">
        <div class="modal-mark" id="query-modal-mark" aria-hidden="true">?</div>
        <div>
          <div class="modal-title" id="query-modal-title">确认测试问财查询</div>
          <div class="modal-subtitle" id="query-modal-subtitle">将使用真实浏览器访问问财结果页</div>
        </div>
      </div>
      <div class="modal-body">
        <p class="modal-copy" id="query-modal-copy">这次测试用于确认当前账号的查询链路是否正常，测试结果不会被缓存。</p>
        <div class="modal-details" id="query-modal-details"></div>
      </div>
      <div class="modal-actions">
        <button type="button" id="query-modal-cancel">取消</button>
        <button class="primary" type="button" id="query-modal-confirm">开始测试</button>
      </div>
    </section>
  </div>

  <div class="modal-backdrop" id="run-query-modal-backdrop" aria-hidden="true">
    <section class="modal query-run-modal" role="dialog" aria-modal="true" aria-labelledby="run-query-modal-title">
      <div class="modal-header">
        <div class="modal-mark" id="run-query-modal-mark" aria-hidden="true">Q</div>
        <div>
          <div class="modal-title" id="run-query-modal-title">执行问财查询</div>
          <div class="modal-subtitle" id="run-query-modal-subtitle">输入自然语言查询语句，结果仅在本次窗口展示</div>
        </div>
      </div>
      <div class="modal-body" id="run-query-modal-body">
        <label>查询语句
          <textarea class="query-input" id="run-query-input" maxlength="500" placeholder="例如：市盈率小于20，市值大于100亿"></textarea>
        </label>
        <div class="query-history">
          <div class="query-history-title">历史查询语句（点击可填入）</div>
          <div class="query-history-list" id="query-history-list"><span class="secondary">暂无记录</span></div>
        </div>
      </div>
      <div class="modal-actions">
        <button type="button" id="run-query-modal-cancel">取消</button>
        <button class="primary" type="button" id="run-query-modal-confirm">执行查询</button>
      </div>
    </section>
  </div>

  <script>
    const rows = document.getElementById("account-rows");
    const message = document.getElementById("message");
    const serviceState = document.getElementById("service-state");
    const currentAccount = document.getElementById("current-account");
    const currentQuery = document.getElementById("current-query");
    const queryModalBackdrop = document.getElementById("query-modal-backdrop");
    const queryModalMark = document.getElementById("query-modal-mark");
    const queryModalTitle = document.getElementById("query-modal-title");
    const queryModalSubtitle = document.getElementById("query-modal-subtitle");
    const queryModalCopy = document.getElementById("query-modal-copy");
    const queryModalDetails = document.getElementById("query-modal-details");
    const queryModalCancel = document.getElementById("query-modal-cancel");
    const queryModalConfirm = document.getElementById("query-modal-confirm");
    const runQueryModalBackdrop = document.getElementById("run-query-modal-backdrop");
    const runQueryModalMark = document.getElementById("run-query-modal-mark");
    const runQueryModalTitle = document.getElementById("run-query-modal-title");
    const runQueryModalSubtitle = document.getElementById("run-query-modal-subtitle");
    const runQueryModalBody = document.getElementById("run-query-modal-body");
    let runQueryInput = document.getElementById("run-query-input");
    let queryHistoryList = document.getElementById("query-history-list");
    const runQueryModalCancel = document.getElementById("run-query-modal-cancel");
    const runQueryModalConfirm = document.getElementById("run-query-modal-confirm");
    let queryModalResolve = null;
    let queryModalAccountName = "";
    let queryModalBusy = false;
    let runQueryAccount = null;
    let runQueryBusy = false;
    let accounts = [];
    const tdxState = document.getElementById("tdx-state");
    const tdxStatusMessage = document.getElementById("tdx-status-message");
    const tdxStatusButton = document.getElementById("tdx-refresh-status");
    const tdxRefreshButton = document.getElementById("tdx-refresh-hosts");
    const tdxPreflightButton = document.getElementById("tdx-preflight-hosts");
    let tdxStatusBusy = false;
    let tdxMaintenanceBusy = false;
    let tdxRemoteMaintenance = false;
    let tdxStatusTimer = null;
    let tdxQuotesBusy = false;
    let tdxKlineBusy = false;

    function escapeHtml(value) {
      return String(value ?? "").replace(/[&<>'"]/g, (char) => ({
        "&": "&amp;", "<": "&lt;", ">": "&gt;", "'": "&#39;", '"': "&quot;"
      }[char]));
    }

    function formatTime(value) {
      if (!value) return "未记录";
      return new Intl.DateTimeFormat("zh-CN", {
        year: "numeric", month: "2-digit", day: "2-digit",
        hour: "2-digit", minute: "2-digit"
      }).format(new Date(value * 1000));
    }

    function statusClass(account) {
      if (account.auth_state === "已登录") return "ok";
      if (account.auth_state === "待检查") return "warn";
      return "bad";
    }

    function renderAccounts() {
      const total = accounts.length;
      const logged = accounts.filter((account) => account.auth_state === "已登录").length;
      const used = accounts.reduce((sum, account) => sum + account.quota.used, 0);
      const remaining = accounts.reduce((sum, account) => sum + account.quota.remaining, 0);
      document.getElementById("total-count").textContent = total;
      document.getElementById("logged-count").textContent = logged;
      document.getElementById("used-count").textContent = used;
      document.getElementById("remaining-count").textContent = remaining;
      const defaultAccount = accounts.find((account) => account.is_default);
      const lastUsedAccount = accounts
        .filter((account) => account.last_query_at)
        .sort((left, right) => right.last_query_at - left.last_query_at)[0];
      if (!defaultAccount) {
        currentAccount.textContent = "当前默认账号：未设置";
      } else if (lastUsedAccount && lastUsedAccount.id !== defaultAccount.id) {
        currentAccount.textContent =
          `当前默认账号：${defaultAccount.name}；最近实际使用：${lastUsedAccount.name}`;
      } else {
        currentAccount.textContent = `当前默认账号：${defaultAccount.name}`;
      }

      if (!accounts.length) {
        rows.innerHTML = '<tr><td class="empty" colspan="7">还没有账号</td></tr>';
        return;
      }

      rows.innerHTML = accounts.map((account) => {
        const quota = account.quota;
        const percent = quota.limit ? Math.min(100, Math.round(quota.used / quota.limit * 100)) : 0;
        const fillClass = quota.remaining === 0 ? "empty" : (percent >= 80 ? "low" : "");
        return `<tr>
          <td>
            <div class="account-name">${escapeHtml(account.name)}</div>
            <div class="account-notes">${escapeHtml(account.notes || "无备注")}</div>
            <div class="secondary">${escapeHtml(account.id)}</div>
          </td>
          <td><span class="status ${statusClass(account)}">${escapeHtml(account.auth_state)}</span></td>
          <td class="quota">
            <div class="quota-line"><span>${quota.used} / ${quota.limit}</span><span>${quota.remaining} 次</span></div>
            <div class="quota-bar"><div class="quota-fill ${fillClass}" style="width:${percent}%"></div></div>
          </td>
          <td>${formatTime(account.last_query_at)}</td>
          <td>${formatTime(account.last_auth_check_at)}</td>
          <td>${account.is_default ? '<span class="tag">当前默认</span>' : ""}</td>
          <td>
            <div class="actions">
              <button data-action="login" data-id="${escapeHtml(account.id)}">登录</button>
              <button data-action="check" data-id="${escapeHtml(account.id)}">登录检查</button>
              <button data-action="test-query" data-id="${escapeHtml(account.id)}">测试查询</button>
              <button data-action="run-query" data-id="${escapeHtml(account.id)}">执行查询</button>
              <button data-action="logout" data-id="${escapeHtml(account.id)}">退出</button>
              <button data-action="quota" data-id="${escapeHtml(account.id)}">设置剩余</button>
              ${account.is_default ? "" : `<button data-action="default" data-id="${escapeHtml(account.id)}">切换到此账号</button>`}
              <button class="danger" data-action="delete" data-id="${escapeHtml(account.id)}">删除</button>
            </div>
          </td>
        </tr>`;
      }).join("");
    }

    function showMessage(text, isError = false) {
      message.textContent = text;
      message.className = isError ? "message error" : "message";
    }

    function closeQueryModal(confirmed) {
      if (queryModalBusy) return;
      queryModalBackdrop.classList.remove("open");
      queryModalBackdrop.setAttribute("aria-hidden", "true");
      if (queryModalResolve) queryModalResolve(confirmed);
      queryModalResolve = null;
    }

    function showQueryLoading(account) {
      queryModalBusy = true;
      queryModalMark.className = "modal-mark";
      queryModalMark.textContent = "...";
      queryModalTitle.textContent = "正在测试问财查询";
      queryModalSubtitle.textContent = "请稍候，正在访问问财结果页";
      queryModalCopy.textContent = "查询进行中，请不要关闭服务窗口或重复点击操作。";
      queryModalDetails.innerHTML = `
        <div class="modal-detail">
          <span class="modal-detail-label">使用账号</span>
          <span class="modal-detail-value">${escapeHtml(account.name)}</span>
        </div>
        <div class="modal-detail">
          <span class="modal-detail-label">测试关键词</span>
          <span class="modal-detail-value">上证50</span>
        </div>
        <div class="modal-detail">
          <span class="modal-detail-label">当前状态</span>
          <span class="modal-detail-value">
            <span class="modal-loading"><span class="modal-spinner"></span>正在查询</span>
          </span>
        </div>`;
      queryModalCancel.hidden = true;
      queryModalConfirm.disabled = true;
      queryModalConfirm.textContent = "查询中...";
    }

    function openQueryModal() {
      queryModalBackdrop.classList.add("open");
      queryModalBackdrop.setAttribute("aria-hidden", "false");
      queryModalConfirm.focus();
    }

    function confirmTestQuery(account) {
      return new Promise((resolve) => {
        queryModalResolve = resolve;
        queryModalAccountName = account.name;
        queryModalMark.className = "modal-mark";
        queryModalMark.textContent = "?";
        queryModalTitle.textContent = "确认测试问财查询";
        queryModalSubtitle.textContent = "将使用真实浏览器访问问财结果页";
        queryModalCopy.textContent = "这次测试用于确认当前账号的查询链路是否正常，测试结果不会被缓存。";
        queryModalDetails.innerHTML = `
          <div class="modal-detail">
            <span class="modal-detail-label">测试关键词</span>
            <span class="modal-detail-value">上证50</span>
          </div>
          <div class="modal-detail">
            <span class="modal-detail-label">使用账号</span>
            <span class="modal-detail-value">${escapeHtml(account.name)}</span>
          </div>
          <div class="modal-detail">
            <span class="modal-detail-label">额度影响</span>
            <span class="modal-detail-value warning">消耗 1 次</span>
          </div>`;
        queryModalCancel.hidden = false;
        queryModalConfirm.disabled = false;
        queryModalConfirm.textContent = "开始测试";
        openQueryModal();
      });
    }

    function showQueryResult(result) {
      queryModalResolve = null;
      queryModalBusy = false;
      queryModalMark.className = "modal-mark success";
      queryModalMark.textContent = "✓";
      queryModalTitle.textContent = "查询测试完成";
      queryModalSubtitle.textContent = "问财查询链路运行正常";
      queryModalCopy.textContent = "已真实访问问财结果页，下面是本次测试的结果。";
      queryModalDetails.innerHTML = `
        <div class="modal-detail">
          <span class="modal-detail-label">使用账号</span>
          <span class="modal-detail-value">${escapeHtml(result.account_name)}</span>
        </div>
        <div class="modal-detail">
          <span class="modal-detail-label">返回结果</span>
          <span class="modal-detail-value">${result.count} 条</span>
        </div>
        <div class="modal-detail">
          <span class="modal-detail-label">抓取页数</span>
          <span class="modal-detail-value">${result.pages} 页</span>
        </div>
        <div class="modal-detail">
          <span class="modal-detail-label">剩余次数</span>
          <span class="modal-detail-value">${result.quota.remaining} 次</span>
        </div>`;
      queryModalCancel.hidden = true;
      queryModalConfirm.disabled = false;
      queryModalConfirm.textContent = "关闭";
      openQueryModal();
    }

    function showQueryFailure(account, errorMessage) {
      queryModalResolve = null;
      queryModalBusy = false;
      queryModalMark.className = "modal-mark failure";
      queryModalMark.textContent = "!";
      queryModalTitle.textContent = "查询测试失败";
      queryModalSubtitle.textContent = "问财查询链路没有正常完成";
      queryModalCopy.textContent = "本次测试已经发起，具体原因如下。请根据提示处理后再试。";
      queryModalDetails.innerHTML = `
        <div class="modal-detail">
          <span class="modal-detail-label">使用账号</span>
          <span class="modal-detail-value">${escapeHtml(account.name)}</span>
        </div>
        <div class="modal-detail">
          <span class="modal-detail-label">失败原因</span>
          <span class="modal-detail-value error">${escapeHtml(errorMessage)}</span>
        </div>`;
      queryModalCancel.hidden = true;
      queryModalConfirm.disabled = false;
      queryModalConfirm.textContent = "关闭";
      openQueryModal();
    }

    function closeRunQueryModal() {
      if (runQueryBusy) return;
      runQueryModalBackdrop.classList.remove("open");
      runQueryModalBackdrop.setAttribute("aria-hidden", "true");
      runQueryAccount = null;
    }

    async function loadQueryHistory(accountId) {
      try {
        const data = await request(`/api/accounts/${encodeURIComponent(accountId)}/query-history`);
        const history = data.history || [];
        queryHistoryList.innerHTML = history.length
          ? history.map((item) => `<button type="button" class="query-history-item" data-question="${escapeHtml(item.question)}" title="${escapeHtml(formatTime(item.created_at))}">${escapeHtml(item.question)}</button>`).join("")
          : '<span class="secondary">暂无记录</span>';
      } catch (error) {
        queryHistoryList.innerHTML = '<span class="secondary">历史记录暂时无法读取</span>';
      }
    }

    function openRunQueryModal(account) {
      runQueryAccount = account;
      runQueryBusy = false;
      runQueryModalMark.className = "modal-mark";
      runQueryModalMark.textContent = "Q";
      runQueryModalTitle.textContent = `执行问财查询：${account.name}`;
      runQueryModalSubtitle.textContent = "输入自然语言查询语句，结果仅在本次窗口展示";
      runQueryModalBody.innerHTML = `
        <label>查询语句
          <textarea class="query-input" id="run-query-input" maxlength="500" placeholder="例如：市盈率小于20，市值大于100亿"></textarea>
        </label>
        <div class="query-history">
          <div class="query-history-title">历史查询语句（点击可填入）</div>
          <div class="query-history-list" id="query-history-list"><span class="secondary">正在读取...</span></div>
        </div>`;
      runQueryInput = document.getElementById("run-query-input");
      queryHistoryList = document.getElementById("query-history-list");
      runQueryModalCancel.hidden = false;
      runQueryModalConfirm.disabled = false;
      runQueryModalConfirm.textContent = "执行查询";
      runQueryModalBackdrop.classList.add("open");
      runQueryModalBackdrop.setAttribute("aria-hidden", "false");
      runQueryInput.focus();
      loadQueryHistory(account.id);
    }

    function showRunQueryLoading(question) {
      runQueryBusy = true;
      runQueryModalMark.className = "modal-mark";
      runQueryModalMark.textContent = "...";
      runQueryModalTitle.textContent = "正在执行问财查询";
      runQueryModalSubtitle.textContent = "请稍候，正在访问问财结果页";
      runQueryModalBody.innerHTML = `<p class="modal-copy">${escapeHtml(question)}</p><div class="modal-loading"><span class="modal-spinner"></span>正在查询，请不要重复点击</div>`;
      runQueryModalCancel.hidden = true;
      runQueryModalConfirm.disabled = true;
      runQueryModalConfirm.textContent = "查询中...";
    }

    function showRunQueryResult(result) {
      runQueryBusy = false;
      runQueryModalMark.className = "modal-mark success";
      runQueryModalMark.textContent = "✓";
      runQueryModalTitle.textContent = "问财查询结果";
      runQueryModalSubtitle.textContent = `${result.account_name} · ${result.count} 条结果 · ${result.pages} 页`;
      const headers = result.headers && result.headers.length
        ? result.headers
        : (result.rows.length ? Object.keys(result.rows[0]) : []);
      const table = headers.length && result.rows.length
        ? `<div class="query-result-wrap"><table class="query-result-table"><thead><tr>${headers.map((header) => `<th>${escapeHtml(header)}</th>`).join("")}</tr></thead><tbody>${result.rows.map((row) => `<tr>${headers.map((header) => `<td>${escapeHtml(row[header])}</td>`).join("")}</tr>`).join("")}</tbody></table></div>`
        : '<div class="empty">没有返回结果</div>';
      runQueryModalBody.innerHTML = `<p class="modal-copy">查询语句：${escapeHtml(result.question)}</p>${table}`;
      runQueryModalCancel.hidden = true;
      runQueryModalConfirm.disabled = false;
      runQueryModalConfirm.textContent = "关闭";
      runQueryModalBackdrop.classList.add("open");
      runQueryModalBackdrop.setAttribute("aria-hidden", "false");
    }

    function showRunQueryFailure(errorMessage) {
      runQueryBusy = false;
      runQueryModalMark.className = "modal-mark failure";
      runQueryModalMark.textContent = "!";
      runQueryModalTitle.textContent = "问财查询失败";
      runQueryModalSubtitle.textContent = "本次查询未能完成";
      runQueryModalBody.innerHTML = `<div class="modal-detail-value error">${escapeHtml(errorMessage)}</div>`;
      runQueryModalCancel.hidden = true;
      runQueryModalConfirm.disabled = false;
      runQueryModalConfirm.textContent = "关闭";
      runQueryModalBackdrop.classList.add("open");
      runQueryModalBackdrop.setAttribute("aria-hidden", "false");
    }

    async function request(url, options = {}) {
      const response = await fetch(url, {
        headers: { "Content-Type": "application/json", ...(options.headers || {}) },
        ...options,
      });
      const data = await response.json().catch(() => ({}));
      if (!response.ok) throw new Error(data.detail || `请求失败（${response.status}）`);
      return data;
    }

    async function loadAccounts() {
      serviceState.textContent = "服务连接中...";
      try {
        const data = await request("/api/accounts");
        accounts = data.accounts || [];
        renderAccounts();
        serviceState.textContent = "服务已连接";
      } catch (error) {
        serviceState.textContent = "服务连接失败";
        showMessage(error.message, true);
        rows.innerHTML = '<tr><td class="empty" colspan="7">无法读取账号信息</td></tr>';
      }
    }

    async function loadQueryStatus() {
      try {
        const data = await request("/api/query/status");
        if (!data.active) {
          currentQuery.textContent = "当前查询：无";
          return;
        }
        currentQuery.textContent =
          `当前查询：${data.active_account_name}｜${data.question}（已运行 ${data.elapsed_seconds} 秒）`;
      } catch (error) {
        currentQuery.textContent = "当前查询：状态未知";
      }
    }

    function formatTdxNumber(value, digits = 2) {
      if (value === null || value === undefined) return "—";
      return Number(value).toLocaleString("zh-CN", { maximumFractionDigits: digits });
    }

    function formatTdxTime(value) {
      return value ? new Date(value).toLocaleString("zh-CN", { hour12: false, timeZone: "Asia/Shanghai" }) : "未记录";
    }

    function describeTdxMaintenance(result, operation) {
      if (result.status === "busy") return "节点维护仍在进行，请稍后刷新状态。";
      if (result.status === "stale") return "地址刷新失败，继续使用已有节点清单。";
      if (result.status === "disabled") return "远程地址刷新已关闭。";
      if (result.status === "failed") {
        return operation === "refresh"
          ? `地址刷新失败：${result.error || "未获取有效地址清单"}。`
          : "节点验活失败，本轮没有找到可用节点。";
      }
      if (operation === "preflight") {
        return `节点验活完成：${result.live_count} / ${result.candidate_count} 个候选节点可用${result.timed_out ? "，已达到本轮时间预算" : ""}。`;
      }
      return `地址刷新完成：已获取 ${result.endpoint_count} 个节点${result.failures.length ? "，部分地址源获取失败" : ""}。`;
    }

    async function loadTdxStatus() {
      if (tdxStatusBusy) return;
      window.clearTimeout(tdxStatusTimer);
      tdxStatusTimer = null;
      tdxStatusBusy = true;
      tdxStatusButton.disabled = true;
      tdxRefreshButton.disabled = true;
      tdxPreflightButton.disabled = true;
      tdxStatusButton.textContent = "读取中...";
      try {
        const data = await request("/api/tdx/status");
        const endpoints = data.endpoints;
        const liveCount = endpoints.filter((endpoint) => endpoint.available && endpoint.verified).length;
        tdxRemoteMaintenance = Boolean(data.maintenance.running);
        tdxState.textContent = tdxRemoteMaintenance ? "正在维护" : (liveCount ? "行情节点已就绪" : "等待可用节点");
        tdxState.className = `status ${tdxRemoteMaintenance || !liveCount ? "warn" : "ok"}`;
        document.getElementById("tdx-active-endpoint").textContent = data.active_endpoint || "未选择";
        document.getElementById("tdx-live-count").textContent = `${liveCount} / ${endpoints.length}`;
        document.getElementById("tdx-last-refresh").textContent = formatTdxTime(data.last_refresh?.finished_at);
        document.getElementById("tdx-last-preflight").textContent = formatTdxTime(data.last_preflight?.finished_at);
        document.getElementById("tdx-host-rows").innerHTML = endpoints.length ? endpoints.map((endpoint) => {
          const verified = endpoint.available && endpoint.verified;
          const stateLabel = verified ? "已验活" : (endpoint.available ? "待验活" : "冷却中");
          const responseTime = endpoint.average_response_seconds === null
            ? "—" : `${formatTdxNumber(endpoint.average_response_seconds * 1000, 0)} ms`;
          return `<tr>
            <td>${escapeHtml(endpoint.host)}:${escapeHtml(endpoint.port)}</td>
            <td><span class="status ${verified ? "ok" : (endpoint.available ? "warn" : "bad")}">${stateLabel}</span></td>
            <td>${escapeHtml(endpoint.success_count)}</td><td>${escapeHtml(endpoint.failure_count)}</td>
            <td>${escapeHtml(responseTime)}</td><td class="tdx-node-reason">${escapeHtml(endpoint.last_failure_reason || "—")}</td>
          </tr>`;
        }).join("") : '<tr><td class="empty" colspan="6">暂无节点，可尝试刷新地址。</td></tr>';
        const maintenanceResults = [data.last_refresh, data.last_preflight].filter(Boolean);
        const maintenanceMessages = [
          data.last_refresh ? describeTdxMaintenance(data.last_refresh, "refresh") : "",
          data.last_preflight ? describeTdxMaintenance(data.last_preflight, "preflight") : "",
        ].filter(Boolean);
        tdxStatusMessage.textContent = tdxRemoteMaintenance
          ? "正在后台更新或验活节点，完成后将自动更新状态。"
          : (data.maintenance.last_error || maintenanceMessages.join(" ") || "状态已更新。");
        tdxStatusMessage.classList.toggle("error", !tdxRemoteMaintenance && (Boolean(data.maintenance.last_error) || maintenanceResults.some((result) => result.status === "failed")));
        tdxStatusMessage.classList.toggle("warning", tdxRemoteMaintenance || maintenanceResults.some((result) => result.status === "stale" || result.status === "busy"));
        document.getElementById("tdx-maintenance-details").hidden = !data.last_refresh && !data.last_preflight;
        document.getElementById("tdx-maintenance-result").textContent = JSON.stringify({
          snapshot_path: data.snapshot_path,
          last_refresh: data.last_refresh,
          last_preflight: data.last_preflight,
        }, null, 2);
      } catch (error) {
        tdxState.textContent = "状态读取失败";
        tdxState.className = "status bad";
        tdxStatusMessage.textContent = error.message;
        tdxStatusMessage.classList.add("error");
        tdxStatusMessage.classList.remove("warning");
        document.getElementById("tdx-host-rows").innerHTML = '<tr><td class="empty" colspan="6">无法读取节点，请刷新状态重试。</td></tr>';
      } finally {
        tdxStatusBusy = false;
        tdxStatusButton.disabled = tdxMaintenanceBusy;
        tdxStatusButton.textContent = "刷新状态";
        tdxRefreshButton.disabled = tdxMaintenanceBusy || tdxRemoteMaintenance;
        tdxPreflightButton.disabled = tdxMaintenanceBusy || tdxRemoteMaintenance;
        if (tdxRemoteMaintenance) {
          // 只在维护期间追踪节点状态，不触发股票行情或 K 线刷新。
          tdxStatusTimer = window.setTimeout(loadTdxStatus, 2000);
        }
      }
    }

    async function runTdxMaintenance(action) {
      if (tdxStatusBusy || tdxMaintenanceBusy || tdxRemoteMaintenance) return;
      const button = action === "refresh" ? tdxRefreshButton : tdxPreflightButton;
      const originalText = button.textContent;
      tdxMaintenanceBusy = true;
      tdxRefreshButton.disabled = true;
      tdxPreflightButton.disabled = true;
      tdxStatusButton.disabled = true;
      button.textContent = action === "refresh" ? "刷新中..." : "验活中...";
      tdxStatusMessage.textContent = action === "refresh" ? "正在获取通达信节点地址..." : "正在通过真实取数验活节点...";
      tdxStatusMessage.classList.remove("error");
      tdxStatusMessage.classList.remove("warning");
      try {
        const result = await request(`/api/tdx/hosts/${action}`, { method: "POST", body: "{}" });
        await loadTdxStatus();
        tdxStatusMessage.textContent = describeTdxMaintenance(result, action);
        tdxStatusMessage.classList.toggle("error", result.status === "failed");
        tdxStatusMessage.classList.toggle("warning", result.status === "stale" || result.status === "busy");
        document.getElementById("tdx-maintenance-details").hidden = false;
        document.getElementById("tdx-maintenance-result").textContent = JSON.stringify(result, null, 2);
      } catch (error) {
        await loadTdxStatus();
        tdxStatusMessage.textContent = error.message;
        tdxStatusMessage.classList.add("error");
        tdxStatusMessage.classList.remove("warning");
      } finally {
        tdxMaintenanceBusy = false;
        tdxRefreshButton.disabled = tdxRemoteMaintenance;
        tdxPreflightButton.disabled = tdxRemoteMaintenance;
        tdxStatusButton.disabled = tdxStatusBusy;
        button.textContent = originalText;
      }
    }

    function renderTdxQuotes(result) {
      const quotes = Object.values(result.quotes);
      const quoteRows = quotes.map((quote) => `<tr>
        <td>${escapeHtml(quote.code)}</td><td>${escapeHtml(quote.market)}</td>
        <td>${escapeHtml(formatTdxNumber(quote.price))}</td><td>${escapeHtml(formatTdxNumber(quote.prev_close))}</td>
        <td class="${quote.change > 0 ? "tdx-up" : (quote.change < 0 ? "tdx-down" : "")}">${escapeHtml(formatTdxNumber(quote.change))}</td>
        <td class="${quote.change_pct > 0 ? "tdx-up" : (quote.change_pct < 0 ? "tdx-down" : "")}">${escapeHtml(formatTdxNumber(quote.change_pct))}${quote.change_pct === null ? "" : "%"}</td>
        <td>${escapeHtml(formatTdxNumber(quote.open))}</td><td>${escapeHtml(formatTdxNumber(quote.high))}</td><td>${escapeHtml(formatTdxNumber(quote.low))}</td>
        <td>${escapeHtml(formatTdxNumber(quote.volume))}</td><td>${escapeHtml(formatTdxNumber(quote.amount))}</td>
        <td>${escapeHtml(quote.endpoint)}</td><td>${escapeHtml(formatTdxTime(quote.fetched_at))}</td>
      </tr>`).join("");
      document.getElementById("tdx-quotes-result").innerHTML = `
        <p class="tdx-result-note">已获取 ${quotes.length} 只股票 · ${escapeHtml(formatTdxTime(result.fetched_at))}</p>
        ${result.missing_codes.length ? `<p class="tdx-result-note warning">未返回行情：${escapeHtml(result.missing_codes.join("、"))}</p>` : ""}
        ${quotes.length ? `<div class="tdx-result-table-wrap"><table class="tdx-table tdx-quote-table"><thead><tr><th>代码</th><th>市场</th><th>现价（元）</th><th>昨收（元）</th><th>涨跌（元）</th><th>涨跌幅</th><th>今开（元）</th><th>最高（元）</th><th>最低（元）</th><th>成交量（手）</th><th>成交额（元）</th><th>节点</th><th>获取时间</th></tr></thead><tbody>${quoteRows}</tbody></table></div>` : '<p class="tdx-result-note warning">本次没有可展示的行情。</p>'}
        ${result.errors.length ? `<details class="tdx-details"><summary>查看错误详情（${result.errors.length}）</summary><pre>${escapeHtml(JSON.stringify(result.errors, null, 2))}</pre></details>` : ""}`;
    }

    function renderTdxKline(result) {
      const bars = result.bars;
      document.getElementById("tdx-kline-result").innerHTML = `
        <p class="tdx-result-note">${escapeHtml(result.code)} · ${escapeHtml(result.period)} · 不复权 · ${bars.length} 条 · 节点 ${escapeHtml(result.endpoint || "未选择")} · ${escapeHtml(formatTdxTime(result.fetched_at))}</p>
        ${result.exhausted ? '<p class="tdx-result-note warning">数据源可用记录已取尽，返回数量可能少于请求条数。</p>' : ""}
        ${bars.length ? `<div class="tdx-result-table-wrap"><table class="tdx-table"><thead><tr><th>时间（北京时间）</th><th>开盘（元）</th><th>最高（元）</th><th>最低（元）</th><th>收盘（元）</th><th>成交量（手）</th><th>成交额（元）</th></tr></thead><tbody>${bars.map((bar) => `<tr><td>${escapeHtml(bar.datetime)}</td><td>${escapeHtml(formatTdxNumber(bar.open, 3))}</td><td>${escapeHtml(formatTdxNumber(bar.high, 3))}</td><td>${escapeHtml(formatTdxNumber(bar.low, 3))}</td><td>${escapeHtml(formatTdxNumber(bar.close, 3))}</td><td>${escapeHtml(formatTdxNumber(bar.volume))}</td><td>${escapeHtml(formatTdxNumber(bar.amount))}</td></tr>`).join("")}</tbody></table></div>` : '<p class="tdx-result-note warning">本次没有可展示的 K 线。</p>'}`;
    }

    tdxStatusButton.addEventListener("click", loadTdxStatus);
    tdxRefreshButton.addEventListener("click", () => runTdxMaintenance("refresh"));
    tdxPreflightButton.addEventListener("click", () => runTdxMaintenance("preflight"));
    document.getElementById("tdx-quotes-form").addEventListener("submit", async (event) => {
      event.preventDefault();
      if (tdxQuotesBusy) return;
      const form = event.currentTarget;
      const codes = [...new Set(new FormData(form).get("codes").trim().split(/[\s,，;；]+/).filter(Boolean))];
      const resultElement = document.getElementById("tdx-quotes-result");
      if (!codes.length || codes.length > 50 || codes.some((code) => !/^\d{6}$/.test(code))) {
        resultElement.innerHTML = '<p class="tdx-result-note error">请输入 1 至 50 个六位股票代码。</p>';
        return;
      }
      const button = form.querySelector('button[type="submit"]');
      tdxQuotesBusy = true;
      button.disabled = true;
      button.textContent = "获取中...";
      resultElement.innerHTML = '<p class="tdx-result-note">正在获取行情...</p>';
      try {
        renderTdxQuotes(await request("/api/tdx/quotes", { method: "POST", body: JSON.stringify({ codes }) }));
      } catch (error) {
        resultElement.innerHTML = `<p class="tdx-result-note error">${escapeHtml(error.message)}</p>`;
      } finally {
        tdxQuotesBusy = false;
        button.disabled = false;
        button.textContent = "获取行情";
      }
    });
    document.getElementById("tdx-kline-form").addEventListener("submit", async (event) => {
      event.preventDefault();
      if (tdxKlineBusy) return;
      const form = event.currentTarget;
      const data = new FormData(form);
      const params = new URLSearchParams({ code: data.get("code").trim(), period: data.get("period"), count: data.get("count") });
      const button = form.querySelector('button[type="submit"]');
      const resultElement = document.getElementById("tdx-kline-result");
      tdxKlineBusy = true;
      button.disabled = true;
      button.textContent = "获取中...";
      resultElement.innerHTML = '<p class="tdx-result-note">正在获取 K 线...</p>';
      try {
        renderTdxKline(await request(`/api/tdx/kline?${params}`));
      } catch (error) {
        resultElement.innerHTML = `<p class="tdx-result-note error">${escapeHtml(error.message)}</p>`;
      } finally {
        tdxKlineBusy = false;
        button.disabled = false;
        button.textContent = "获取 K 线";
      }
    });

    async function accountAction(action, id) {
      const account = accounts.find((item) => item.id === id);
      if (!account) return;
      const button = document.querySelector(`[data-action="${action}"][data-id="${CSS.escape(id)}"]`);
      const originalText = button ? button.textContent : "";
      if (button) { button.disabled = true; button.textContent = "处理中..."; }
      try {
        if (action === "login") {
          await request(`/api/accounts/${encodeURIComponent(id)}/login`, { method: "POST", body: "{}" });
          showMessage(`${account.name} 登录成功`);
        } else if (action === "check") {
          await request(`/api/accounts/${encodeURIComponent(id)}/check`, { method: "POST", body: "{}" });
          showMessage(`${account.name} 登录状态已更新`);
        } else if (action === "test-query") {
          if (!await confirmTestQuery(account)) return;
          const result = await request(
            `/api/accounts/${encodeURIComponent(id)}/test-query`,
            { method: "POST", body: "{}" },
          );
          showQueryResult(result);
        } else if (action === "run-query") {
          openRunQueryModal(account);
          return;
        } else if (action === "logout") {
          if (!confirm(`确定清理账号“${account.name}”的登录态吗？`)) return;
          await request(`/api/accounts/${encodeURIComponent(id)}/logout`, { method: "POST", body: "{}" });
          showMessage(`${account.name} 已退出登录`);
        } else if (action === "quota") {
          const raw = window.prompt(
            `请输入“${account.name}”今天的剩余次数（0-${account.quota.limit}）`,
            String(account.quota.remaining),
          );
          if (raw === null) return;
          const remaining = Number(raw.trim());
          if (!Number.isInteger(remaining) || remaining < 0 || remaining > account.quota.limit) {
            throw new Error(`剩余次数必须是 0-${account.quota.limit} 的整数`);
          }
          const updated = await request(`/api/accounts/${encodeURIComponent(id)}/quota`, {
            method: "PATCH",
            body: JSON.stringify({ remaining }),
          });
          const defaultMessage = updated.account_switched
            ? `，已自动切换到“${updated.default_account_name}”`
            : "";
          showMessage(`${account.name} 的今日剩余次数已设置为 ${remaining}${defaultMessage}`);
        } else if (action === "default") {
          await request(`/api/accounts/${encodeURIComponent(id)}/default`, { method: "POST", body: "{}" });
          showMessage(`${account.name} 已切换为当前默认账号`);
        } else if (action === "delete") {
          if (!confirm(`确定删除账号“${account.name}”及其登录态吗？`)) return;
          await request(`/api/accounts/${encodeURIComponent(id)}?delete_auth=true`, { method: "DELETE" });
          showMessage(`${account.name} 已删除`);
        }
        await loadAccounts();
      } catch (error) {
        if (action === "test-query") {
          showQueryFailure(account, error.message);
          await loadAccounts();
        } else {
          showMessage(error.message, true);
        }
      } finally {
        if (button) {
          button.disabled = false;
          button.textContent = originalText;
        }
      }
    }

    document.getElementById("account-form").addEventListener("submit", async (event) => {
      event.preventDefault();
      const formElement = event.currentTarget;
      const form = new FormData(formElement);
      const button = formElement.querySelector("button");
      button.disabled = true;
      try {
        const created = await request("/api/accounts", {
          method: "POST",
          body: JSON.stringify({
            name: form.get("name"),
            notes: form.get("notes"),
            quota_limit: Number(form.get("quota_limit")),
          }),
        });
        const account = created.account;
        formElement.reset();
        formElement.querySelector('[name="quota_limit"]').value = "50";
        await loadAccounts();
        showMessage(`账号已创建，正在打开“${account.name}”的登录窗口，请扫码登录...`);
        await request(`/api/accounts/${encodeURIComponent(account.id)}/login`, {
          method: "POST",
          body: "{}",
        });
        showMessage(`${account.name} 登录成功，账号已准备好使用`);
        await loadAccounts();
      } catch (error) {
        showMessage(error.message, true);
      } finally {
        button.disabled = false;
      }
    });

    document.getElementById("refresh-button").addEventListener("click", loadAccounts);
    queryModalCancel.addEventListener("click", () => closeQueryModal(false));
    queryModalConfirm.addEventListener("click", () => {
      if (!queryModalResolve) {
        closeQueryModal(false);
        return;
      }
      const resolve = queryModalResolve;
      queryModalResolve = null;
      showQueryLoading({ name: queryModalAccountName });
      resolve(true);
    });
    runQueryModalCancel.addEventListener("click", closeRunQueryModal);
    runQueryModalConfirm.addEventListener("click", async () => {
      if (runQueryBusy) return;
      if (runQueryModalConfirm.textContent === "关闭") {
        closeRunQueryModal();
        return;
      }
      if (!runQueryAccount) return;
      const question = runQueryInput.value.trim();
      if (!question) {
        runQueryInput.focus();
        return;
      }
      showRunQueryLoading(question);
      try {
        const result = await request("/api/query", {
          method: "POST",
          body: JSON.stringify({ account_id: runQueryAccount.id, question }),
        });
        showRunQueryResult(result);
        await loadAccounts();
      } catch (error) {
        showRunQueryFailure(error.message);
        await loadAccounts();
      }
    });
    runQueryModalBody.addEventListener("click", (event) => {
      const historyButton = event.target.closest("button[data-question]");
      if (historyButton && runQueryInput) {
        runQueryInput.value = historyButton.dataset.question || "";
        runQueryInput.focus();
      }
    });
    runQueryModalBackdrop.addEventListener("click", (event) => {
      if (event.target === runQueryModalBackdrop) closeRunQueryModal();
    });
    queryModalBackdrop.addEventListener("click", (event) => {
      if (event.target === queryModalBackdrop) closeQueryModal(false);
    });
    document.addEventListener("keydown", (event) => {
      if (event.key === "Escape" && queryModalBackdrop.classList.contains("open")) {
        closeQueryModal(false);
      }
      if (event.key === "Escape" && runQueryModalBackdrop.classList.contains("open")) {
        closeRunQueryModal();
      }
    });
    rows.addEventListener("click", (event) => {
      const button = event.target.closest("button[data-action]");
      if (button) accountAction(button.dataset.action, button.dataset.id);
    });
    loadAccounts();
    loadQueryStatus();
    loadTdxStatus();
    window.setInterval(loadQueryStatus, 2000);
  </script>
</body>
</html>'''
