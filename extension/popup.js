const DEFAULT_SERVER = "http://127.0.0.1:8000";

document.getElementById("server").value = "";
chrome.storage.local.get(["server", "token"], ({ server, token }) => {
  document.getElementById("server").value = server || DEFAULT_SERVER;
  document.getElementById("token").value = token || "";
});

document.getElementById("save").addEventListener("click", async () => {
  const server = document.getElementById("server").value.trim().replace(/\/+$/, "") || DEFAULT_SERVER;
  const token = document.getElementById("token").value.trim();
  await chrome.storage.local.set({ server, token });

  const status = document.getElementById("status");
  status.textContent = "导入中…";
  status.className = "";
  try {
    const [tab] = await chrome.tabs.query({ active: true, currentWindow: true });
    const headers = { "Content-Type": "application/json" };
    if (token) headers.Authorization = `Bearer ${token}`;
    const resp = await fetch(`${server}/api/parse/import`, {
      method: "POST",
      headers,
      body: JSON.stringify({ url: tab.url }),
    });
    const data = await resp.json().catch(() => ({}));
    if (!resp.ok) throw new Error(data.detail || `HTTP ${resp.status}`);
    const jobs = data.jobs || [];
    status.textContent = jobs.length > 1 ? `✓ 已导入 ${jobs.length} 篇文章` : "✓ 导入成功，去工作台查看解析进度";
    status.className = "ok";
  } catch (e) {
    status.textContent = `✕ ${e.message || e}`;
    status.className = "err";
  }
});
