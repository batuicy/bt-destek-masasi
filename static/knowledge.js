const $ = (id) => document.getElementById(id);
const form = $("form");
let articles = [];
let editing = null;
let source = null;
let categories = [];
const fold = (text) => text.toLocaleLowerCase("tr").normalize("NFD").replace(/\p{M}/gu, "").replaceAll("ı", "i");

function node(tag, text, style) {
  const item = document.createElement(tag);
  item.textContent = text;
  if (style) item.className = style;
  return item;
}

async function request(path, data) {
  const response = await fetch(path, data ? {
    method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(data),
  } : {});
  const result = await response.json();
  if (!response.ok) throw new Error(result.error);
  return result;
}

function render(openId) {
  const words = fold($("query").value).trim().split(/\s+/);
  const filtered = articles.filter((a) => {
    const text = fold([a.title, a.category, a.symptom, a.steps].join(" "));
    return (!$("filter").value || a.category === $("filter").value) && words.every((word) => text.includes(word));
  });
  $("library").replaceChildren(...filtered.map((a) => {
    const card = node("details", "", "guide");
    card.open = a.id === openId;
    const summary = node("summary", "");
    summary.append(node("span", a.category, "tag"), document.createTextNode(" " + a.title));
    const steps = node("ol", "");
    for (const line of a.steps.split(/\r?\n/).filter((line) => line.trim())) steps.append(node("li", line));
    const button = node("button", "Düzenle", "secondary");
    button.onclick = () => edit(a);
    const metadata = "Güncelleme · " + new Date(a.updated_at).toLocaleDateString("tr-TR") +
      (a.ticket_id ? " · Kaynak BT-" + String(a.ticket_id).padStart(4, "0") : "");
    card.append(summary, node("h3", "Belirti"), node("p", a.symptom, "multiline"), node("h3", "Çözüm adımları"), steps, node("p", metadata, "muted"), button);
    return card;
  }));
  if (!filtered.length) $("library").append(node("p", "Aramanıza uyan rehber bulunamadı.", "empty"));
}

function edit(article, ticket) {
  editing = article;
  source = ticket?.id ?? null;
  form.reset();
  $("error").textContent = "";
  $("caption").textContent = article ? "Rehberi düzenle" : "Yeni rehber";
  const fields = form.elements;
  fields.title.value = article?.title ?? ticket?.description.slice(0, 140) ?? "";
  fields.symptom.value = article?.symptom ?? ticket?.description ?? "";
  fields.steps.value = article?.steps ?? ticket?.resolution ?? "";
  fields.category.value = article?.category ?? ticket?.category ?? categories[0];
  $("editor").showModal();
}

async function refresh() {
  const result = await request("/api/articles");
  articles = result.articles;
  categories = result.categories;
}

async function start() {
  await refresh();
  for (const entry of categories) {
    $("filter").add(new Option(entry));
    form.elements.category.add(new Option(entry));
  }
  render();
  const from = new URLSearchParams(location.search).get("talep");
  if (!from) return;
  const existing = articles.find((a) => String(a.ticket_id) === from);
  if (existing) { render(existing.id); return; }
  const { tickets } = await request("/api/tickets");
  const ticket = tickets.find((row) => String(row.id) === from && row.closed_at);
  if (ticket) edit(null, ticket);
  else $("message").textContent = "Kapatılmış kaynak talep bulunamadı.";
}

form.onsubmit = async (event) => {
  event.preventDefault();
  $("save").disabled = true;
  $("error").textContent = "";
  try {
    const data = Object.fromEntries(new FormData(form));
    data.ticket_id = source;
    data.revision = editing?.revision;
    const saved = await request(editing ? "/api/articles/" + editing.id : "/api/articles", data);
    $("editor").close();
    $("query").value = $("filter").value = "";
    $("message").textContent = "Rehber kaydedildi.";
    await refresh();
    render(saved.id);
  } catch (error) {
    ($("editor").open ? $("error") : $("message")).textContent = error.message;
  } finally { $("save").disabled = false; }
};
$("query").oninput = () => render();
$("filter").onchange = () => render();
$("new").onclick = () => edit(null);
$("cancel").onclick = () => $("editor").close();
start().catch((error) => { $("message").textContent = "Bilgi bankası yüklenemedi. " + error.message; });
