const API_BASE = "http://localhost:8001";

let activeUrl = "";
let activeTitle = "";

function setStatus(msg, isError = false) {
  const el = document.getElementById("statusMsg");
  el.textContent = msg;
  el.className = isError ? "status err" : "status";
}

async function checkServer() {
  const el = document.getElementById("serverStatus");
  try {
    const res = await fetch(`${API_BASE}/api/overview?format_type=ALL`);
    if (!res.ok) throw new Error(`HTTP ${res.status}`);
    const data = await res.json();
    el.textContent = `Đã kết nối • ${data.all_channels?.length || 0} kênh đối thủ • ${data.unread_alerts || 0} cảnh báo mới`;
    el.style.color = "#34d399";
  } catch {
    el.textContent = "Chưa kết nối được http://localhost:8001 (hãy bật server)";
    el.style.color = "#fb7185";
  }
}

document.addEventListener("DOMContentLoaded", async () => {
  checkServer();
  const [tab] = await chrome.tabs.query({ active: true, currentWindow: true });
  activeUrl = tab?.url || "";
  activeTitle = (tab?.title || "").replace(/\s*-\s*YouTube$/i, "");
  document.getElementById("pageTitle").textContent = activeTitle || "Không rõ tiêu đề";
  document.getElementById("pageUrl").textContent = activeUrl;

  document.getElementById("openAppBtn").addEventListener("click", () => {
    chrome.tabs.create({ url: API_BASE });
  });

  document.getElementById("addChannelBtn").addEventListener("click", async () => {
    if (!activeUrl.includes("youtube.com")) {
      setStatus("Hãy mở trang kênh hoặc video YouTube trước!", true);
      return;
    }
    setStatus("Đang thêm kênh vào app local...");
    try {
      const res = await fetch(`${API_BASE}/api/channels`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ channel_input: activeUrl, max_videos: 40 }),
      });
      const data = await res.json();
      if (!res.ok) throw new Error(data.detail || "Không thêm được kênh.");
      setStatus(`Đã thêm kênh thành công!`);
    } catch (err) {
      setStatus(`Lỗi: ${err.message}`, true);
    }
  });

  document.getElementById("checkDupBtn").addEventListener("click", async () => {
    if (!activeTitle) {
      setStatus("Chưa có tiêu đề video để kiểm tra.", true);
      return;
    }
    setStatus("Đang đối chiếu với video cũ của bạn...");
    try {
      const res = await fetch(`${API_BASE}/api/ideas/check-duplicate?title=${encodeURIComponent(activeTitle)}`);
      const data = await res.json();
      const matches = data.matches || [];
      if (!matches.length) {
        setStatus("Không trùng với video cũ trên kênh của bạn!");
      } else {
        setStatus(`Trùng ${matches[0].similarity}% với: "${matches[0].title}"`, true);
      }
    } catch (err) {
      setStatus(`Lỗi: ${err.message}`, true);
    }
  });
});
