import shutil
import subprocess
import unittest

from iwencai_cli.web import ACCOUNT_MANAGER_HTML


@unittest.skipUnless(shutil.which("node"), "需要 Node.js 执行管理台状态回归测试")
class TdxWebTests(unittest.TestCase):
    def test_maintenance_status_recovers_retries_and_stops_without_fetching_quotes(self):
        source = "async function loadTdxStatus()" + ACCOUNT_MANAGER_HTML.split(
            "async function loadTdxStatus()", 1,
        )[1].split("async function runTdxMaintenance", 1)[0]
        script = r'''
const assert = require('node:assert/strict');
const vm = require('node:vm');
const source = require('node:fs').readFileSync(0, 'utf8');
const timers = new Map();
const requests = [];
const elements = new Map();
let nextTimer = 0;
let replies = [];
function node(id) {
  if (!elements.has(id)) elements.set(id, {classList: {add() {}, remove() {}, toggle() {}}});
  return elements.get(id);
}
const state = (running) => ({
  endpoints: [{host: 'test', port: 7709, available: true, verified: true,
    average_response_seconds: 1, success_count: 1, failure_count: 0}],
  maintenance: {running, last_error: null},
  last_refresh: null, last_preflight: null,
});
const context = vm.createContext({
  tdxStatusBusy: false, tdxMaintenanceBusy: false, tdxRemoteMaintenance: false,
  tdxStatusTimer: null,
  tdxState: node('state'), tdxStatusMessage: node('message'),
  tdxStatusButton: node('status-button'), tdxRefreshButton: node('refresh-button'),
  tdxPreflightButton: node('preflight-button'),
  document: {getElementById: node},
  window: {
    setTimeout(callback, delay) {
      assert.equal(delay, 2000);
      const id = ++nextTimer;
      timers.set(id, callback);
      return id;
    },
    clearTimeout(id) {timers.delete(id);},
  },
  request: async (url) => {
    requests.push(url);
    const reply = replies.shift();
    if (reply instanceof Error) throw reply;
    assert.ok(reply, 'unexpected status request');
    return reply;
  },
  escapeHtml: String, formatTdxNumber: String, formatTdxTime: String,
  describeTdxMaintenance: () => '',
});
vm.runInContext(source, context);
async function tick() {
  assert.equal(timers.size, 1);
  const [id, callback] = timers.entries().next().value;
  timers.delete(id);
  await callback();
}
(async () => {
  replies = [state('preflight'), new Error('temporary network error'), state(null)];
  await context.loadTdxStatus();
  assert.equal(node('state').textContent, '正在维护');
  assert.equal(node('refresh-button').disabled, true);
  await tick();
  assert.equal(node('state').textContent, '状态读取失败');
  await tick();
  assert.equal(node('state').textContent, '行情节点已就绪');
  assert.equal(node('refresh-button').disabled, false);
  assert.equal(timers.size, 0, 'polling must stop after maintenance');
  assert.deepEqual(requests, Array(3).fill('/api/tdx/status'));

  // 手动刷新替换旧定时器；手动维护收尾时也能继续追踪新的后台任务。
  context.tdxMaintenanceBusy = true;
  replies = [state('refresh'), state('preflight'), state(null)];
  await context.loadTdxStatus();
  context.tdxMaintenanceBusy = false;
  await context.loadTdxStatus();
  assert.equal(timers.size, 1);
  await tick();
  assert.equal(timers.size, 0);
  assert.ok(requests.every(url => url === '/api/tdx/status'));
})().catch(error => {console.error(error); process.exitCode = 1;});
'''
        result = subprocess.run(
            [shutil.which("node"), "-e", script], input=source, text=True,
            encoding="utf-8", capture_output=True, timeout=10,
        )
        self.assertEqual(result.returncode, 0, result.stderr)


if __name__ == "__main__":
    unittest.main()
