/* AI thesis (OpenAI milikmu, opt-in). Panel dipakai di Terminal dan Intel. Yang dikirim hanya fakta agregat; tombol Pratinjau menampilkan isinya PERSIS. */
Object.assign(I18N.id, {
  "ai.title": "AI thesis", "ai.gen": "Buat thesis", "ai.preview": "Pratinjau data yang dikirim", "ai.refresh": "Buat ulang", "ai.working": "Menyusun…",
  "ai.keyset": "Kunci OpenAI sudah tersimpan, tetapi AI thesis belum diaktifkan.", "ai.enablenow": "Aktifkan sekarang", "ai.off": "AI thesis belum aktif. Aktifkan dan isi API key OpenAI di", "ai.offlink": "Pengaturan → AI", "ai.limit": "Batas panggilan AI hari ini tercapai. Coba lagi besok atau naikkan batas di Pengaturan.",
  "ai.summary": "Ringkasan", "ai.obs": "Pengamatan", "ai.risks": "Risiko", "ai.watch": "Yang perlu dipantau", "ai.gaps": "Celah data", "ai.conf": "Keyakinan",
  "ai.conf.low": "rendah", "ai.conf.medium": "sedang", "ai.conf.high": "tinggi", "ai.meta": "{0} · {1} · pemakaian hari ini {2}/{3}", "ai.cached": "dari cache",
  "ai.disc": "Dibuat AI dari fakta yang dikumpulkan Sonar; bisa keliru. Bukan saran finansial dan bukan ajakan beli/jual.", "ai.previewnote": "Inilah PERSIS yang dikirim ke OpenAI. Tidak ada alamat wallet, label pribadi, nama token, atau kunci.",
  "ai.idle": "Tekan “Buat thesis” untuk meminta ringkasan pengamatan dari data di halaman ini. Setiap panggilan memakai kuota OpenAI milikmu.",
  "ai.compare": "Bandingkan GPT vs Claude", "ai.cmpcost": "2 panggilan AI", "ai.cmpkeys": "Mode bandingkan butuh kedua kunci (OpenAI dan Anthropic). Isi di", "ai.agree": "Kedua model menilai keyakinan: {0}.", "ai.differ": "Keyakinan berbeda: GPT {0}, Claude {1}. Periksa data yang mereka tekankan.", "ai.cmpone": "Hanya satu model yang berhasil menjawab.",
  "set.ai": "AI thesis (OpenAI / Claude)", "set.aisub": "Opsional, mati secara default. Kunci disimpan lokal dan hanya dipakai untuk memanggil OpenAI. Hanya fakta agregat yang dikirim (lihat tombol Pratinjau di panel AI).",
  "set.aion": "Aktifkan AI thesis", "set.aikey": "API key OpenAI", "set.aimodel": "Model", "set.ailim": "Batas panggilan per hari", "set.aitest": "Tes koneksi",
  "set.aiprov": "Penyedia AI", "set.claudekey": "API key Anthropic (Claude)", "set.claudemodel": "Model Claude", "set.aiok": "Terhubung. {0} model tersedia.", "set.aimodelbad": "Model “{0}” tidak ada di akunmu. Contoh yang tersedia: {1}", "set.aisave": "Simpan pengaturan dulu, lalu tes.",
});
Object.assign(I18N.en, {
  "ai.title": "AI thesis", "ai.gen": "Generate thesis", "ai.preview": "Preview data sent", "ai.refresh": "Regenerate", "ai.working": "Working…",
  "ai.keyset": "Your OpenAI key is saved, but AI thesis is not switched on.", "ai.enablenow": "Enable now", "ai.off": "AI thesis is not enabled. Turn it on and add your OpenAI API key in", "ai.offlink": "Settings → AI", "ai.limit": "Today's AI call limit has been reached. Try again tomorrow or raise the limit in Settings.",
  "ai.summary": "Summary", "ai.obs": "Observations", "ai.risks": "Risks", "ai.watch": "What to watch", "ai.gaps": "Data gaps", "ai.conf": "Confidence",
  "ai.conf.low": "low", "ai.conf.medium": "medium", "ai.conf.high": "high", "ai.meta": "{0} · {1} · today's usage {2}/{3}", "ai.cached": "from cache",
  "ai.disc": "AI-generated from facts collected by Sonar; it can be wrong. Not financial advice and not a call to buy or sell.", "ai.previewnote": "This is EXACTLY what is sent to OpenAI. No wallet addresses, personal labels, token names or keys.",
  "ai.idle": "Press “Generate thesis” to get a summary of observations from the data on this page. Each call uses your own OpenAI quota.",
  "ai.compare": "Compare GPT vs Claude", "ai.cmpcost": "2 AI calls", "ai.cmpkeys": "Compare mode needs both keys (OpenAI and Anthropic). Add them in", "ai.agree": "Both models rate confidence: {0}.", "ai.differ": "Confidence differs: GPT {0}, Claude {1}. Check which data each one stresses.", "ai.cmpone": "Only one model answered.",
  "set.ai": "AI thesis (OpenAI / Claude)", "set.aisub": "Optional, off by default. The key is stored locally and only used to call OpenAI. Only aggregate facts are sent (see the Preview button in the AI panel).",
  "set.aion": "Enable AI thesis", "set.aikey": "OpenAI API key", "set.aimodel": "Model", "set.ailim": "Calls per day limit", "set.aitest": "Test connection",
  "set.aiprov": "AI provider", "set.claudekey": "Anthropic (Claude) API key", "set.claudemodel": "Claude model", "set.aiok": "Connected. {0} models available.", "set.aimodelbad": "Model “{0}” is not available on your account. Available examples: {1}", "set.aisave": "Save settings first, then test.",
});

function thesisPanel(box, reqBody) {
  const base = () => ({ ...reqBody(), lang: LANG });
  box.innerHTML = `<div class="ai"><div class="ai-bar"><button class="btn" type="button" data-ai="gen">${T("ai.gen")}</button><button class="btn ghost" type="button" data-ai="prev">${T("ai.preview")}</button><button class="btn ghost" type="button" data-ai="cmp">${T("ai.compare")}</button><span class="muted" style="font-size:11.5px">${T("ai.cmpcost")}</span></div>
    <div class="ai-out muted">${T("ai.idle")}</div><p class="muted ai-disc">${T("ai.disc")}</p></div>`;
  const out = box.querySelector(".ai-out"), gen = box.querySelector('[data-ai="gen"]'), prev = box.querySelector('[data-ai="prev"]'), cmp = box.querySelector('[data-ai="cmp"]');
  const list = (title, xs) => xs && xs.length ? `<div class="ai-sec"><h3>${title}</h3><ul>${xs.map(x => `<li>${esc(x)}</li>`).join("")}</ul></div>` : "";
  const body = t => `<div class="ai-sum">${esc(t.summary)}</div>${list(T("ai.obs"), t.observations)}${list(T("ai.risks"), t.risks)}${list(T("ai.watch"), t.watch)}${list(T("ai.gaps"), t.data_gaps)}
    <div class="muted ai-meta"><span class="badge b-${t.confidence === "high" ? "gA" : t.confidence === "medium" ? "gC" : "g0"}">${T("ai.conf")}: ${T("ai.conf." + t.confidence)}</span></div>`;
  const fail = async e => {
    const m = e.message;
    out.className = "ai-out";
    if (m === "ai_off") {                                      // kunci sudah ada tapi belum diaktifkan? tawarkan satu klik
      let keySet = false; try { keySet = !!(await api("/api/config")).ai.configured; } catch { }
      if (keySet) {
        out.innerHTML = `<div class="empty">${T("ai.keyset")} <button class="btn sm" type="button" data-ai="on">${T("ai.enablenow")}</button></div>`;
        out.querySelector('[data-ai="on"]').onclick = async () => { try { await api("/api/config", { method: "POST", body: { ai: { enabled: true } } }); run(false); } catch (x) { fail(x); } };
        return;
      }
    }
    out.innerHTML = m === "ai_compare_keys" ? `<div class="empty">${T("ai.cmpkeys")} <a href="#/pengaturan">${T("ai.offlink")}</a></div>` : m === "ai_off" ? `<div class="empty">${T("ai.off")} <a href="#/pengaturan">${T("ai.offlink")}</a></div>` : m === "ai_limit" ? `<div class="empty">${T("ai.limit")}</div>` : `<div class="empty neg">${esc(m)}</div>`;
  };
  async function run(refresh) {
    gen.disabled = true; out.className = "ai-out muted"; out.textContent = T("ai.working");
    try {
      const r = await api("/api/ai/thesis", { method: "POST", body: { ...base(), refresh: !!refresh } }), t = r.thesis;
      out.className = "ai-out";
      out.innerHTML = `<div class="ai-sum">${esc(t.summary)}</div>${list(T("ai.obs"), t.observations)}${list(T("ai.risks"), t.risks)}${list(T("ai.watch"), t.watch)}${list(T("ai.gaps"), t.data_gaps)}
        <div class="muted ai-meta"><span class="badge b-${t.confidence === "high" ? "gA" : t.confidence === "medium" ? "gC" : "g0"}">${T("ai.conf")}: ${T("ai.conf." + t.confidence)}</span> ${esc(T("ai.meta", r.model, r.cached ? T("ai.cached") : ago(r.generated_at), r.used, r.limit))}
        <button class="btn ghost sm" type="button" data-ai="re">${T("ai.refresh")}</button></div>`;
      out.querySelector('[data-ai="re"]').onclick = () => run(true);
      gen.textContent = T("ai.refresh");
    } catch (e) { fail(e); }
    gen.disabled = false;
  }
  async function runCompare(refresh) {
    gen.disabled = cmp.disabled = true; out.className = "ai-out muted"; out.textContent = T("ai.working");
    try {
      const r = await api("/api/ai/thesis", { method: "POST", body: { ...base(), compare: true, refresh: !!refresh } });
      out.className = "ai-out";
      const err = c => c === "ai_limit" ? T("ai.limit") : String(c || "");
      const cols = [["openai", "GPT"], ["anthropic", "Claude"]].map(([p, name]) => { const x = r.results[p]; return `<div class="ai-col"><div class="ai-ch"><b>${name}</b><span class="muted mono">${x ? esc(x.model) : ""}${x && x.cached ? " · " + T("ai.cached") : ""}</span></div>${x ? body(x.thesis) : `<div class="empty neg">${esc(err(r.errors[p]))}</div>`}</div>`; }).join("");
      const g = r.results.openai, c = r.results.anthropic;
      const verdict = g && c ? (g.thesis.confidence === c.thesis.confidence ? T("ai.agree", T("ai.conf." + g.thesis.confidence)) : T("ai.differ", T("ai.conf." + g.thesis.confidence), T("ai.conf." + c.thesis.confidence))) : T("ai.cmpone");
      out.innerHTML = `<div class="ai-cmp">${cols}</div><p class="muted ai-meta" style="margin:10px 0 0">${esc(verdict)} <button class="btn ghost sm" type="button" data-ai="cre">${T("ai.refresh")}</button></p>`;
      out.querySelector('[data-ai="cre"]').onclick = () => runCompare(true);
    } catch (e) { fail(e); }
    gen.disabled = cmp.disabled = false;
  }
  cmp.onclick = () => runCompare(false);
  gen.onclick = () => run(gen.textContent === T("ai.refresh"));
  if (new URLSearchParams(location.search).get("gen") === "1") gen.click();       // tautan dalam: langsung buat thesis (hasil cache 30 menit bila ada)
  prev.onclick = async () => {
    try {
      const r = await api("/api/ai/thesis", { method: "POST", body: { ...base(), preview: true } });
      out.className = "ai-out";
      out.innerHTML = `<p class="muted" style="margin:0 0 6px">${T("ai.previewnote")} (${r.chars} chars · ${esc(r.model)})</p><pre class="ai-pre">${esc(r.messages.map(m => `[${m.role}]\n${m.content}`).join("\n\n"))}</pre>`;
    } catch (e) { fail(e); }
  };
}
