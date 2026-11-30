const get = (id) => document.getElementById(id);
const createForm = get("create");
const resolveForm = get("resolve");
const dialog = get("detail");
const list = get("tickets");
const search = get("search");
const status = get("status");
const category = get("category");
const dateFormat = new Intl.DateTimeFormat("tr-TR", { dateStyle: "medium", timeStyle: "short" });
let tickets = [];
let loaded = false;
let selectedId;
let loadSequence = 0;

for (const option of createForm.elements.category.options) {
  if (option.value) category.add(new Option(option.text, option.value));
}

const ticketNumber = (id) => "BT-" + String(id).padStart(4, "0");
const normalize = (value) => value.toLocaleLowerCase("tr-TR");
const dateText = (value) => dateFormat.format(new Date(value));

function element(tag, value, className) {
  const node = document.createElement(tag);
  node.textContent = value;
  if (className) node.className = className;
  return node;
}

function notice(message) {
  get("notice").textContent = message;
  get("notice").hidden = !message;
}

function showError(id, message = "") {
  get(id).textContent = message;
  get(id).hidden = !message;
}

async function api(path, data) {
  let response;
  try {
    response = await fetch(path, data === undefined ? undefined : {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(data),
    });
  } catch {
    throw new Error("Sunucuya ulaşılamadı. Uygulamanın çalıştığını kontrol edin.");
  }
  const result = await response.json().catch(() => ({}));
  if (!response.ok) throw new Error(result.error || "İşlem tamamlanamadı.");
  return result;
}

async function loadTickets() {
  const sequence = ++loadSequence;
  try {
    const result = await api("/api/tickets");
    if (sequence !== loadSequence) return;
    tickets = result.tickets;
    loaded = true;
    render();
  } catch (error) {
    if (sequence !== loadSequence) return;
    loaded = false;
    for (const id of ["total", "open-count", "closed-count"]) get(id).textContent = "—";
    const retry = element("button", "Tekrar dene", "secondary");
    retry.addEventListener("click", loadTickets);
    list.replaceChildren(element("p", error.message, "error"), retry);
  }
}

function render() {
  if (!loaded) return;
  const closed = tickets.filter((ticket) => ticket.closed_at).length;
  get("total").textContent = tickets.length;
  get("open-count").textContent = tickets.length - closed;
  get("closed-count").textContent = closed;

  get("workload").hidden = !tickets.length;
  const active = tickets.filter((item) => !item.closed_at);
  get("stages").replaceChildren(...["Yeni", "İşlemde", "Beklemede"].map((stage) => {
    const count = active.filter((item) => item.stage === stage).length;
    const button = element("button", stage + " · " + count, "stage-button");
    button.setAttribute("aria-pressed", String(status.value === stage));
    button.onclick = () => {
      status.value = status.value === stage ? "" : stage;
      render();
    };
    return button;
  }));
  const query = normalize(search.value.trim());
  const visible = tickets.filter((ticket) => {
    const matchesText = [ticketNumber(ticket.id), ticket.computer, ticket.description, ticket.owner, ticket.resolution || ""]
      .some((value) => normalize(value).includes(query));
    const matchesStatus = !status.value || status.value === (ticket.closed_at ? "closed" : "open") || (!ticket.closed_at && status.value === ticket.stage);
    return matchesText && matchesStatus && (!category.value || category.value === ticket.category);
  });
  const order = get("sort").value;
  const rank = { "Yüksek": 0, "Normal": 1, "Düşük": 2 };
  if (order === "priority") visible.sort((a, b) => rank[a.priority] - rank[b.priority] || b.id - a.id);
  if (order === "oldest") visible.reverse();
  if (!visible.length) {
    const message = tickets.length ? "Filtrelere uyan talep yok." : "Henüz talep yok. İlk talebi formdan ekleyin.";
    list.replaceChildren(element("p", message, "empty"));
    return;
  }
  list.replaceChildren(...visible.map(ticketRow));
}

function ticketRow(ticket) {
  const article = element("article", "", "ticket");
  const content = document.createElement("div");
  const tags = element("div", "", "tags");
  tags.append(
    element("span", ticket.closed_at ? "Kapalı" : ticket.stage, ticket.closed_at ? "tag closed" : "tag"),
    element("span", ticket.category, "tag"),
    element("span", ticket.priority, ticket.priority === "Yüksek" ? "tag high" : "tag"),
    element("span", dateText(ticket.created_at), "tag"),
  );
  if (ticket.owner) tags.append(element("span", ticket.owner, "tag owner"));
  const title = ticketNumber(ticket.id) + " · " + ticket.computer;
  content.append(element("h3", title), tags, element("p", ticket.description, "summary"));
  const button = element("button", "Detay", "secondary");
  button.setAttribute("aria-label", title + " detayları");
  button.addEventListener("click", () => openTicket(ticket));
  article.append(content, button);
  return article;
}

function openTicket(ticket) {
  selectedId = ticket.id;
  get("guide-link").href = "/bilgi-bankasi?talep=" + ticket.id;
  const manage = get("manage");
  manage.reset();
  manage.hidden = Boolean(ticket.closed_at);
  manage.elements.owner.value = ticket.owner;
  manage.elements.stage.value = ticket.stage;
  manage.dataset.revision = ticket.revision;
  showError("manage-error");
  for (const details of dialog.querySelectorAll("details")) details.open = false;
  const related = tickets.filter((row) => row.id !== ticket.id && normalize(row.computer) === normalize(ticket.computer));
  get("related").replaceChildren(...related.map((row) => {
    const button = element("button", ticketNumber(row.id) + " · " + row.description, "related secondary");
    button.onclick = () => openTicket(row);
    return button;
  }));
  if (!related.length) get("related").textContent = "Bu cihaz için başka talep bulunmuyor.";
  showHistory(ticket);
  get("inventory-card").href = "/cihazlar?" + new URLSearchParams({serial: ticket.computer});
  get("detail-title").textContent = ticketNumber(ticket.id) + " · " + ticket.computer;
  get("detail-meta").textContent = [ticket.category, ticket.priority, dateText(ticket.created_at)].join(" · ");
  get("detail-description").textContent = ticket.description;
  get("resolved").hidden = !ticket.closed_at;
  get("detail-resolution").textContent = ticket.resolution || "";
  get("detail-closed").textContent = ticket.closed_at ? "Kapanış · " + dateText(ticket.closed_at) : "";
  resolveForm.hidden = Boolean(ticket.closed_at);
  resolveForm.reset();
  showError("resolve-error");
  if (!dialog.open) dialog.showModal();
  dialog.scrollTop = 0;
}

async function showHistory(ticket) {
  const target = get("events");
  target.textContent = "Yükleniyor…";
  try {
    const { events } = await api("/api/tickets/" + ticket.id + "/events");
    if (selectedId !== ticket.id) return;
    const history = [{ created_at: ticket.created_at, message: "Talep oluşturuldu." }, ...events];
    if (ticket.closed_at) history.push({ created_at: ticket.closed_at, message: "Talep kapatıldı. " + ticket.resolution });
    target.replaceChildren(...history.reverse().map((event) => {
      const entry = element("div", "", "event");
      entry.append(element("small", dateText(event.created_at)), element("p", event.message, "multiline"));
      return entry;
    }));
  } catch (error) {
    if (selectedId === ticket.id) target.textContent = error.message;
  }
}

get("manage").addEventListener("submit", (event) => {
  event.preventDefault();
  const form = event.currentTarget;
  const id = selectedId;
  submit(form, "manage-error", async (data) => {
    data.revision = Number(form.dataset.revision);
    await api("/api/tickets/" + id + "/update", data);
    dialog.close();
    notice(ticketNumber(id) + " güncellendi.");
    await loadTickets();
  });
});
get("refresh").onclick = loadTickets;
get("sort").onchange = render;
get("reset").onclick = () => {
  search.value = status.value = category.value = "";
  get("sort").value = "recent";
  render();
};

async function submit(form, errorId, save) {
  const button = form.querySelector("button[type=submit]");
  if (form.closest("dialog")) dialog.inert = true;
  button.disabled = true;
  showError(errorId);
  notice("");
  try {
    await save(Object.fromEntries(new FormData(form)));
  } catch (error) {
    showError(errorId, error.message);
  } finally {
    dialog.inert = false;
    button.disabled = false;
  }
}

createForm.addEventListener("submit", (event) => {
  event.preventDefault();
  submit(createForm, "create-error", async (data) => {
    const { id } = await api("/api/tickets", data);
    createForm.reset();
    search.value = "";
    status.value = "";
    category.value = "";
    notice(ticketNumber(id) + " kaydedildi.");
    await loadTickets();
  });
});

resolveForm.addEventListener("submit", (event) => {
  event.preventDefault();
  const id = selectedId;
  submit(resolveForm, "resolve-error", async (data) => {
    await api("/api/tickets/" + id + "/close", data);
    dialog.close();
    notice(ticketNumber(id) + " kapatıldı.");
    await loadTickets();
  });
});

get("dismiss").addEventListener("click", () => dialog.close());
dialog.addEventListener("cancel", (event) => {
  if (dialog.inert) event.preventDefault();
});
get("dismiss").addEventListener("click", (event) => {
  if (dialog.inert) event.stopImmediatePropagation();
}, { capture: true });
search.addEventListener("input", render);
status.addEventListener("change", render);
category.addEventListener("change", render);
loadTickets();
