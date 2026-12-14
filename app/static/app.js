const form = document.getElementById("form");
const input = document.getElementById("url");
const errorBox = document.getElementById("error");
const jobsBox = document.getElementById("jobs");

form.addEventListener("submit", async (event) => {
  event.preventDefault();
  const url = input.value.trim();
  if (!url) return;

  const response = await fetch("/download", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ url }),
  });

  if (!response.ok) {
    const err = await response.json().catch(() => ({}));
    errorBox.textContent = typeof err.detail === "string" ? err.detail : "Некорректный запрос";
    return;
  }

  errorBox.textContent = "";
  input.value = "";
  await refresh();
});

function el(tag, className, text) {
  const node = document.createElement(tag);
  if (className) node.className = className;
  if (text !== undefined) node.textContent = text;
  return node;
}

function renderJob(job) {
  const card = el("div", "job");
  const row = el("div", "row");
  row.append(el("div", "url", job.url), el("span", "badge " + job.status, job.status));
  card.append(row, el("div", "log", job.log[job.log.length - 1] || ""));
  return card;
}

async function refresh() {
  try {
    const response = await fetch("/jobs");
    const jobs = await response.json();
    if (jobs.length === 0) {
      jobsBox.replaceChildren(el("div", "empty", "Пока нет задач"));
    } else {
      jobsBox.replaceChildren(...jobs.map(renderJob));
    }
  } catch {
    // сервер недоступен: просто попробуем в следующий раз
  }
}

await refresh();
setInterval(refresh, 2000);
