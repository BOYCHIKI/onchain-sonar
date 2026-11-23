/* Catatan pribadi per wallet/token (alasan melacak, tag, status) + tombol ekspor. Disimpan lokal; dimuat sebelum app.js. */
Object.assign(I18N.id, {
  "nt.title": "Catatan", "nt.col": "Catatan", "nt.note": "Catatan (mengapa dilacak, apa yang diamati)", "nt.tags": "Tag (pisah koma)", "nt.status": "Status", "nt.save": "Simpan catatan", "nt.clear": "Hapus",
  "nt.saved": "Catatan disimpan", "nt.cleared": "Catatan dihapus", "nt.alltags": "Semua tag", "nt.csv": "Ekspor CSV", "nt.md": "Ekspor Markdown", "nt.local": "Disimpan lokal di PC-mu. Tidak dikirim ke AI maupun pihak lain.",
  "nt.s.": "—", "nt.s.watching": "Dipantau", "nt.s.promising": "Menjanjikan", "nt.s.follow": "Diikuti", "nt.s.ignore": "Abaikan",
});
Object.assign(I18N.en, {
  "nt.title": "Notes", "nt.col": "Notes", "nt.note": "Note (why you track it, what to watch)", "nt.tags": "Tags (comma separated)", "nt.status": "Status", "nt.save": "Save note", "nt.clear": "Clear",
  "nt.saved": "Note saved", "nt.cleared": "Note cleared", "nt.alltags": "All tags", "nt.csv": "Export CSV", "nt.md": "Export Markdown", "nt.local": "Stored locally on your PC. Never sent to the AI or anyone else.",
  "nt.s.": "—", "nt.s.watching": "Watching", "nt.s.promising": "Promising", "nt.s.follow": "Following", "nt.s.ignore": "Ignore",
});

const NOTE_STATUS = ["", "watching", "promising", "follow", "ignore"];
const NOTE_COL = { watching: "gC", promising: "gA", follow: "gA", ignore: "g0" };

/* chip ringkas untuk tabel: status + tag + potongan catatan */
function noteBadge(n) {
  if (!n) return `<span class="muted">—</span>`;
  const st = n.status ? `<span class="badge b-${NOTE_COL[n.status] || "g0"}">${esc(T("nt.s." + n.status))}</span> ` : "";
  const tg = n.tags.map(t => `<span class="badge b-rendah">#${esc(t)}</span>`).join(" ");
  const nt = n.note ? `<div class="muted" style="font-size:11.5px;max-width:260px;overflow:hidden;text-overflow:ellipsis;white-space:nowrap" title="${esc(n.note)}">${esc(n.note)}</div>` : "";
  return `${st}${tg}${nt}`;
}

/* kartu catatan: muat, edit, simpan, hapus */
async function notesCard(box, kind, subject) {
  let cur = null;
  try { cur = (await api(`/api/note?kind=${kind}&subject=${encodeURIComponent(subject)}`)).note; } catch { }
  box.innerHTML = `<div class="card"><h2>${T("nt.title")}</h2>
    <textarea class="nt-note" rows="4" maxlength="2000" placeholder="${esc(T("nt.note"))}">${esc(cur ? cur.note : "")}</textarea>
    <div class="row" style="margin-top:8px"><div style="flex:2 1 220px"><input class="nt-tags" placeholder="${esc(T("nt.tags"))}" value="${esc(cur ? cur.tags.join(", ") : "")}" autocomplete="off"></div>
      <div style="flex:1 1 150px"><select class="nt-status" title="${esc(T("nt.status"))}">${NOTE_STATUS.map(s => `<option value="${s}" ${cur && cur.status === s ? "selected" : ""}>${T("nt.s." + s)}</option>`).join("")}</select></div></div>
    <div class="row" style="margin-top:10px"><button class="btn sm" type="button" data-nt="save">${T("nt.save")}</button><button class="btn ghost sm" type="button" data-nt="clear">${T("nt.clear")}</button></div>
    <p class="muted" style="font-size:11.5px;margin:8px 0 0">${T("nt.local")}</p></div>`;
  const val = c => box.querySelector(c).value;
  box.querySelector('[data-nt="save"]').onclick = async () => {
    try { await api("/api/note", { method: "POST", body: { kind, subject, note: val(".nt-note"), tags: val(".nt-tags"), status: val(".nt-status") } }); toast(T("nt.saved")); }
    catch (e) { toast(e.message, true); }
  };
  box.querySelector('[data-nt="clear"]').onclick = async () => {
    try { await api(`/api/note?kind=${kind}&subject=${encodeURIComponent(subject)}`, { method: "DELETE" }); toast(T("nt.cleared")); notesCard(box, kind, subject); }
    catch (e) { toast(e.message, true); }
  };
}
