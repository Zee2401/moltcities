const goal = document.querySelector("#goal");
const branches = document.querySelector("#branches");
const events = document.querySelector("#events");
const memory = document.querySelector("#memory");
const review = document.querySelector(".review pre");
const health = document.querySelector("#health");

async function refreshHealth() {
  try {
    const res = await fetch("/health");
    const data = await res.json();
    health.textContent = data.status === "ok" ? "Ready" : "Degraded";
  } catch {
    health.textContent = "Offline";
  }
}

async function dispatch() {
  const prompt = goal.value.trim();
  if (!prompt) return;
  branches.replaceChildren();
  events.textContent = "";
  review.textContent = "";

  const res = await fetch("/dispatch", {
    method: "POST",
    headers: {"Content-Type":"application/json"},
    body: JSON.stringify({goal: prompt, thread_id: crypto.randomUUID()})
  });
  const data = await res.json();
  if (!res.ok) {
    events.textContent = JSON.stringify(data, null, 2);
    return;
  }

  for (const branch of data.branches) {
    const card = document.createElement("div");
    card.className = "card";
    card.innerHTML = `<div class="meta">${branch.branch_id} · ${branch.status}</div><h3>${branch.name}</h3><pre></pre>`;
    card.querySelector("pre").textContent = branch.output;
    branches.append(card);
  }
  review.textContent = data.review;
  memory.textContent = JSON.stringify(data.memory, null, 2);
  await refreshHealth();

  const stream = new EventSource("/ag-ui/stream");
  stream.onmessage = event => {
    events.textContent += event.data + "\n";
  };
}

document.querySelector("#dispatch").addEventListener("click", dispatch);
document.querySelector("#clear").addEventListener("click", () => {
  goal.value = "";
  branches.replaceChildren();
  events.textContent = "";
  review.textContent = "";
});
refreshHealth();
