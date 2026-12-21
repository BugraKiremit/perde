// Başvuru formunda kayıt oluşturmadan ön kontrol yapar.
const form = document.getElementById("basvuru-formu");
const box = document.getElementById("kontrol-sonucu");
document.getElementById("on-kontrol").addEventListener("click", async () => {
  if (!form.reportValidity()) return;
  const d = new FormData(form);
  const body = {
    title: d.get("title"), category: d.get("category"), language: d.get("language"),
    synopsis: d.get("synopsis"), screener_url: d.get("screener_url"),
    duration_min: Number(d.get("duration_min")), production_year: Number(d.get("production_year")),
    has_subtitles: d.has("has_subtitles"), rights_confirmed: d.has("rights_confirmed"),
  };
  box.replaceChildren();
  const title = document.createElement("p");
  try {
    const res = await fetch("/api/eligibility-check", {
      method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body),
    });
    if (!res.ok) throw new Error(String(res.status));
    const data = await res.json();
    title.className = "flash " + (data.eligible ? "ok" : "bad");
    title.textContent = data.eligible ? "Film tüm kurallara uygun." : "Film şu kurallara takılıyor:";
    box.append(title);
    const list = document.createElement("ul");
    for (const r of data.rules.filter((x) => !x.passed)) {
      const li = document.createElement("li");
      li.textContent = `${r.code}: ${r.message} (${r.actual}, beklenen ${r.expected})`;
      list.append(li);
    }
    box.append(list);
  } catch {
    title.className = "flash bad";
    title.textContent = "Ön kontrol yapılamadı, tekrar deneyin.";
    box.append(title);
  }
});
