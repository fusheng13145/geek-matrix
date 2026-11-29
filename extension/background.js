// 极客矩阵浏览器扩展：右键菜单一键导入当前页面链接
const DEFAULT_SERVER = "http://127.0.0.1:8000";

async function getConfig() {
  const { server, token } = await chrome.storage.local.get(["server", "token"]);
  return { server: (server || DEFAULT_SERVER).replace(/\/+$/, ""), token: token || "" };
}

async function importUrl(url, extraText = "") {
  const { server, token } = await getConfig();
  const headers = { "Content-Type": "application/json" };
  if (token) headers.Authorization = `Bearer ${token}`;
  const resp = await fetch(`${server}/api/parse/import`, {
    method: "POST",
    headers,
    body: JSON.stringify({ url: extraText ? `${extraText} ${url}` : url }),
  });
  const data = await resp.json().catch(() => ({}));
  if (!resp.ok) throw new Error(data.detail || `HTTP ${resp.status}`);
  const jobs = data.jobs || [];
  return jobs.length > 1 ? `已导入 ${jobs.length} 篇` : jobs[0]?.duplicate ? "已存在，返回原任务" : "导入成功";
}

chrome.runtime.onInstalled.addListener(() => {
  chrome.contextMenus.create({
    id: "gm-import-page",
    title: "导入极客矩阵（网页/视频/RSS）",
    contexts: ["page", "link", "selection"],
  });
});

chrome.contextMenus.onClicked.addListener(async (info, tab) => {
  try {
    const url = info.linkUrl || info.pageUrl || tab?.url || "";
    const text = info.selectionText || tab?.title || "";
    const msg = await importUrl(url, text);
    chrome.notifications.create({
      type: "basic",
      iconUrl: "icon.png",
      title: "极客矩阵",
      message: msg,
    });
  } catch (e) {
    chrome.notifications.create({
      type: "basic",
      iconUrl: "icon.png",
      title: "导入失败",
      message: String(e.message || e),
    });
  }
});
