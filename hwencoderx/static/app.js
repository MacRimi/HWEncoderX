const $ = (id) => document.getElementById(id);
const uiLanguage = () => document.documentElement?.lang || "es";
const translate = text => globalThis.hxTranslate?.(text) ?? text;
// The DOM has localized labels. Compare the source markup to avoid replacing
// focused controls on each poll when their labels have been translated.
const renderedMarkup = new WeakMap();
function updateMarkup(element, markup) {
  if (renderedMarkup.get(element) === markup) return;
  element.innerHTML = markup;
  renderedMarkup.set(element, markup);
}
const esc = (s) =>
  String(s ?? "").replace(
    /[&<>"']/g,
    (c) =>
      ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[
        c
      ],
  );
const icon = (n) => `<svg aria-hidden="true"><use href="#${n}"/></svg>`;
const size = (b) =>
  b >= 1024 ** 3
    ? `${(b / 1024 ** 3).toFixed(2)} GB`
    : `${(b / 1024 ** 2).toFixed(1)} MB`;
const labels = {
  queued: "En cola",
  running: "En proceso",
  completed: "Completado",
  failed: "Error",
  cancelled: "Cancelado",
  interrupted: "Interrumpido",
  skipped: "Omitido",
};
const names = {
  activity: "Actividad",
  files: "Archivos",
  library: "Procesados",
  gpu: "Aceleración GPU",
  profile: "Perfil de conversión",
  settings: "Ajustes",
};
let state = null,
  filter = "active",
  files = [],
  currentView = "activity",
  filesLoading = false,
  filesLoadAttempted = false,
  filesInventorySignature = null,
  filesCacheChecked = false,
  filesError = "",
  filesUpdatedAt = "",
  selectedFilePath = "",
  fileDetailRevision = 0,
  fileDialogAction = "",
  formLoaded = false,
  toastTimer,
  polling = false;
let editingRule = null, profileDirty = false, routingRevision = 0, routingSaving = false;
const fileRequests = new Set();
function toast(message, error = false) {
  $("toast").textContent = message;
  $("toast").classList.toggle("error", error);
  $("toast").hidden = false;
  clearTimeout(toastTimer);
  toastTimer = setTimeout(
    () => ($("toast").hidden = true),
    error ? 10000 : 4500,
  );
}
async function api(path, method = "GET", body, { raw = false, signal } = {}) {
  const o = { method, headers: {"X-HWEncoderX-Language": uiLanguage()}, signal };
  if (body !== undefined) {
    o.headers["Content-Type"] = "application/json";
    o.body = JSON.stringify(body);
  }
  const r = await fetch("/api" + path, o);
  if (r.status === 401 && path !== "/login") {
    if (state) resetSession();
    if (!$("login-dialog").open) $("login-dialog").showModal();
    throw Error("Inicia sesión para continuar.");
  }
  if (raw && r.ok) return r;
  const data = await r.json();
  if (!r.ok)
    throw Error(
      typeof data.detail === "string"
        ? data.detail
        : "Revisa los campos del formulario",
    );
  return data;
}
async function busy(button, task) {
  if (button.disabled) return;
  button.disabled = true;
  try {
    await task();
  } catch (e) {
    toast(e.message, true);
  } finally {
    button.disabled = false;
  }
}
function show(view, remember = true) {
  currentView = view;
  if (remember && globalThis.location && location.hash !== "#" + view) history.pushState(null, "", "#" + view);
  document
    .querySelectorAll(".view")
    .forEach((el) => (el.hidden = el.id !== `view-${view}`));
  document.querySelectorAll("[data-view]").forEach((el) => {
    el.classList.toggle("active", el.dataset.view === view);
    if (el.dataset.view === view) el.setAttribute("aria-current", "page");
    else el.removeAttribute("aria-current");
  });
  $("breadcrumb").textContent = names[view];
  if (view === "files" && state && !$("login-dialog").open) {
    if (filesNeedRefresh()) loadFiles();
    else if (!filesLoading) {
      syncFileJobs();
      renderFiles();
      if (filesUpdatedAt && !filesError) renderFilesSummary();
    }
  }
  if (view === "activity" && state) renderJobs();
  if (view === "library" && state) loadLibrary();
  if (view === "gpu" && state) renderPerformance(state);
}
function showAddress() {
  const view = location.hash.slice(1);
  show(Object.hasOwn(names, view) ? view : "activity", false);
}
function empty(title, detail, action = "") {
  return `<div class="empty-state"><div class="empty-icon">${icon("film")}</div><h3>${esc(title)}</h3><p>${esc(detail)}</p>${action}</div>`;
}

function outputLabel(settings, info = {}) {
  if (info.output?.hdr10plus && info.output?.hdr === "Dolby Vision") return "Dolby Vision + HDR10+";
  if (info.output?.hdr10plus) return "HDR10+";
  return (
    info.output?.hdr || (settings.operation === "copy" || settings.operation === "recompress" ? info.hdr || "Rango original" : null) ||
    { sdr: "SDR", preserve: "Rango original", hdr10: "HDR10" }[
      settings.color || "sdr"
    ]
  );
}
// Physical cards as the server schedules them: one entry per card.
const gpuSlots = () => state?.gpu_slots || [];
const gpuSlot = id => gpuSlots().find(slot => slot.gpu_id === id);
const gpuDisabled = id => state?.disabled_gpus ? state.disabled_gpus.includes(id) : gpuSlot(id)?.state === "disabled";
const gpuAddress = id => id.startsWith("pci:") ? "PCI " + id.slice(4).replace(/^0000:/, "") : id.replace(/^drm:/, "");
function gpuLabel(id, recorded) {
  const name = recorded || gpuSlot(id)?.name || id;
  return gpuSlots().filter(slot => slot.name === name).length > 1 ? `${name} · ${gpuAddress(id)}` : name;
}
const profileGpus = p => p.gpus?.length ? p.gpus : p.gpu && p.gpu !== "auto" ? [p.gpu] : [];
const allowsGpu = (p, id) => !profileGpus(p).length || profileGpus(p).includes(id);
function enabledEngines(engines) {
  const enabled = engines.filter(e => !gpuDisabled(physicalId(e)));
  return enabled.length ? enabled : engines;
}
let chosenGpus = new Set();
const formGpus = () => $("gpu_mode").value === "choose" ? [...chosenGpus] : [];
function preferredPool() {
  if (!state) return [];
  const backend = $("backend").value || state.settings.backend || "auto";
  return enabledEngines(state.gpu.backends.filter(e =>
    (backend === "auto" || e.id === backend) && allowsGpu({gpus: formGpus()}, physicalId(e))));
}
function renderGpuChoices() {
  const cards = gpuSlots(), choosing = $("gpu_mode").value === "choose";
  const ids = [...new Set([...cards.map(slot => slot.gpu_id), ...chosenGpus])];
  $("profile-gpus").hidden = operationMode() === "copy" || ids.length < 2 && !choosing;
  $("gpu-choices").hidden = !choosing;
  updateMarkup($("gpu-choices"), ids.map(id => {
    const note = !gpuSlot(id) || gpuSlot(id).state === "unavailable" ? "No disponible" : gpuDisabled(id) ? "Reservada" : "";
    return `<label><input type="checkbox" data-gpu-choice value="${esc(id)}" /><span>${esc(gpuLabel(id))}</span>${note ? `<small>${note}</small>` : ""}</label>`;
  }).join(""));
  for (const box of document.querySelectorAll("[data-gpu-choice]")) box.checked = chosenGpus.has(box.value);
  $("gpu-mode-help").textContent = !choosing
    ? "Cada vídeo usa la primera GPU libre y compatible."
    : !chosenGpus.size
      ? "Marca al menos una GPU."
      : [...chosenGpus].every(gpuDisabled)
        ? "Las GPU marcadas están reservadas. Los vídeos esperarán hasta que habilites una."
        : "Los vídeos de este perfil solo usan las GPU marcadas.";
}
function renderProcessingOptions(g, settings) {
  const backendSelect = $("backend");
  const backend = formLoaded ? backendSelect.value || settings.backend || "auto" : settings.backend || "auto";
  const motors = [...new Set((g.backends || []).map(e=>e.id))];
  const names = {nvenc:"NVIDIA · NVENC", qsv:"Intel · Quick Sync", vaapi:"VAAPI"};
  const backendChoices = [["auto","Automático"], ...motors.map(m=>[m,names[m]||m.toUpperCase()])];
  if (!backendChoices.some(([value])=>value===backend))
    backendChoices.push([backend,(names[backend]||backend)+" · No disponible"]);
  const backendOptions = backendChoices.map(([value,label])=>`<option value="${esc(value)}">${esc(label)}</option>`).join("");
  updateMarkup(backendSelect, backendOptions);
  if (backendSelect.value!==backend) backendSelect.value=backend;
  $("backend-settings").hidden=motors.length<2 && backend==="auto";

  const cards = gpuSlots().length, parallel = $("max_parallel"), limit = settings.max_parallel || 0;
  const limits = Array.from({length:cards},(_,i)=>i+1);
  if (limit > cards) limits.push(limit);
  updateMarkup(parallel, '<option value="0">Automático · Uno por GPU</option>' +
    limits.map(n=>`<option value="${n}">${n===1?"1 vídeo":`${n} vídeos`}</option>`).join(""));
  if (!parallel.disabled) parallel.value=String(limit);
  $("parallel-settings").hidden=cards<2;
  renderGpuChoices();
}
function checkFor(engines, key) {
  const checks = engines.map((e) => e.checks?.[key]).filter(Boolean);
  const good = checks.find((c) => c.state === "supported");
  if (good) return good;
  if (
    key.startsWith("encode_") &&
    engines.some((e) => e.codecs.includes(key.slice(7)))
  )
    return { state: "supported", reason: "Prueba de codificación superada." };
  if (key === "hdr_static" && engines.some((e) => e.hdr_static_metadata))
    return { state: "supported", reason: "Conservación HDR comprobada." };
  if (key === "hdr_static" && engines.some((e) => e.hdr_repack_verified))
    return { state: "supported", reason: "Conservación comprobada mediante restauración de los metadatos HDR en MKV." };
  return (
    checks.find((c) => c.state === "unavailable") ||
    checks[0] || {
      state: "not_tested",
      reason: "No se ha validado esta función en la configuración actual.",
    }
  );
}
function canPreserveHDR(pool = preferredPool()) {
  return (
    ($("codec").value || state?.settings.codec) === "hevc" &&
    pool.some(
      (e) => e.pixel_formats?.hevc?.includes("p010le") && (e.hdr_static_metadata || e.hdr_repack_verified && $("container").value !== "mp4"),
    )
  );
}
const limitModes = ["bitrate_percent", "bitrate_target", "size_target"];
function profileLimit(s) {
  return s.operation === "copy" ? "none" : limitModes.includes(s.quality_mode) ? s.quality_mode : s.limit_mode || "none";
}
function qualityChoice(s) {
  return limitModes.includes(s.quality_mode) ? "balanced" : s.quality_mode || "balanced";
}
function limitLabel(s) {
  return {bitrate_percent:`Reducir bitrate ${s.bitrate_reduction ?? 30}%`, bitrate_target:`Objetivo ${s.target_mbps ?? 10} Mbps`, size_target:`Objetivo ${s.target_gb ?? 10} GB`}[profileLimit(s)] || "";
}
function supportsLimit(engine, codec, depth = "auto") {
  if (!engine.bitrate_formats) return !engine.checks;
  const formats = engine.bitrate_formats[codec] || [];
  return depth === "10" ? formats.includes("p010le") : depth === "8" ? formats.includes("nv12") : formats.length > 0;
}
function supportsCappedQuality(engine, codec, depth = "auto") {
  const formats = engine.capped_quality_formats?.[codec] || [];
  return depth === "10" ? formats.includes("p010le") : depth === "8" ? formats.includes("nv12") : formats.length > 0;
}
function profileEngines(pool, settings) {
  if (settings.operation === "copy") return [];
  pool = pool.filter(e => allowsGpu(settings, physicalId(e)));
  if (settings.operation === "recompress") return pool.filter(e=>e.codecs.some(c=>(settings.input_codecs||e.codecs).includes(c) && (profileLimit(settings)==="none" || supportsLimit(e,c) && (settings.quality_mode!=="manual" || supportsCappedQuality(e,c)))));
  return pool.filter(
    (e) =>
      e.codecs.includes(settings.codec) &&
      (profileLimit(settings) === "none" || supportsLimit(e, settings.codec, settings.bit_depth) && (settings.quality_mode !== "manual" || supportsCappedQuality(e,settings.codec,settings.bit_depth))) &&
      (settings.bit_depth !== "10" ||
        e.pixel_formats?.[settings.codec]?.includes("p010le")) &&
      (settings.resolution === "original" || !["quality", "restore"].includes(settings.scale_mode) || e.scale_modes?.includes(settings.scale_mode)) &&
      ((settings.color || "sdr") === "sdr" ||
        (settings.codec === "hevc" &&
          e.pixel_formats?.hevc?.includes("p010le") &&
          (e.hdr_static_metadata || e.hdr_repack_verified && settings.container !== "mp4"))),
  );
}
// Recompression keeps the source codec, so the cards must be able to encode it.
// A reserved or missing card is a wait, so only the cards that are present decide.
function syncInputCodecs() {
  const backend = $("backend").value || "auto", chosen = formGpus();
  const present = id => state.gpu.backends.some(e => physicalId(e) === id);
  const pool = state.gpu.backends.filter(e => (backend === "auto" || e.id === backend) && allowsGpu({gpus: chosen}, physicalId(e)));
  const recompress = operationMode() === "recompress", encoders = ["hevc", "h264", "av1"];
  const checked = state.gpu.ready && !state.gpu.checking && state.gpu.backends.length > 0 && chosen.every(present);
  let unsupported = false;
  for (const box of document.querySelectorAll('[data-rule="input_codecs"]')) {
    const supported = !recompress || encoders.includes(box.value) && (!checked || pool.some(e => e.codecs.includes(box.value)));
    // The saved choice stays in the box and applies again when the codec can be used.
    box.disabled = !supported;
    box.parentElement.title = supported ? "" : "No compatible";
    unsupported ||= !supported;
  }
  $("recompress-codecs-help").hidden = !unsupported;
}
function syncCapabilities() {
  if (!state) return;
  syncQuality();
  syncOperation();
  const pool = preferredPool(),
    codec = $("codec").value || state.settings.codec;
  const bitrateOptions = pool.some(e => operationMode()==="recompress"
    ? (inputRuleValues().input_codecs || e.codecs).some(c => e.codecs.includes(c) && supportsLimit(e,c))
    : e.codecs.includes(codec) && supportsLimit(e,codec,$("bit_depth").value));
  for (const option of $("limit_mode").options || [])
    if (limitModes.includes(option.value)) option.disabled = !bitrateOptions;
  const cappedQuality = pool.some(e => operationMode()==="recompress"
    ? inputRuleValues().input_codecs.some(c => e.codecs.includes(c) && supportsCappedQuality(e,c))
    : e.codecs.includes(codec) && supportsCappedQuality(e,codec,$("bit_depth").value));
  const manualAvailable = $("limit_mode").value === "none" || cappedQuality;
  for (const option of $("quality_mode").options || []) {
    if (option.value === "manual") option.disabled = !manualAvailable;
    if (option.value === "disabled") option.disabled = !($("perceptual").checked && !$("perceptual").disabled) && !bitrateOptions;
  }
  $("limit-mode-help").textContent = $("perceptual").checked && !$("perceptual").disabled
    ? "El modo perceptual determina la reducción según su objetivo de calidad."
    : !bitrateOptions
    ? "La selección de GPU, códec y profundidad no dispone de un control VBR validado para ajustar el bitrate."
    : "Se descarta la salida si aumenta el bitrate de vídeo o el tamaño total. El objetivo de compresión es orientativo." + (!manualAvailable ? " Para esta selección, usa calidad automática o desactiva el control de calidad." : "");
  syncInputCodecs();
  if (operationMode() !== "convert") return;
  const codecNames = {
    hevc: "HEVC / H.265 · Equilibrio recomendado",
    h264: "H.264 / AVC · Compatibilidad",
    av1: "AV1 · Mayor compresión",
  };
  for (const option of $("codec").options || []) {
    option.disabled = !pool.some((e) => e.codecs.includes(option.value));
    option.textContent =
      codecNames[option.value] +
      (option.disabled
        ? state.gpu.checked_at
          ? " · No compatible con esta selección"
          : " · Comprobando GPU…"
        : "");
    option.title = option.disabled
      ? checkFor(pool, "encode_" + option.value).reason
      : "Codificación comprobada en una GPU de la selección";
  }
  const tenBit = pool.some((e) => e.pixel_formats?.[codec]?.includes("p010le"));
  for (const option of $("bit_depth").options || [])
    if (option.value === "10") {
      option.disabled = !tenBit;
      option.title = tenBit
        ? "Prueba de 10 bits superada"
        : "No hay una ruta de 10 bits comprobada para este códec y selección de GPU";
    }
  $("output-capability-note").textContent = !pool.length
    ? "No hay una GPU operativa en esta selección."
    : !pool.some((e) => e.codecs.includes(codec))
      ? "Códec no compatible con la selección de GPU y motor."
      : canPreserveHDR(pool)
        ? "Opciones basadas en las GPU seleccionadas. Automático asignará cada archivo a una ruta compatible."
        : codec !== "hevc"
          ? "La conservación HDR de esta versión requiere seleccionar HEVC/H.265."
          : "Conservación HDR desactivada para esta selección: " +
            checkFor(pool, "hdr_static").reason;
  syncColor();
  syncScaling();
  syncAdvanced();
}
function syncScaling() {
  const selector = $("scale_mode"), resized = $("resolution").value !== "original";
  const pool = preferredPool().filter((e) => e.codecs.includes($("codec").value || state.settings.codec));
  selector.disabled = !resized;
  for (const option of selector.options || [])
    option.disabled = ["quality", "restore"].includes(option.value) && !pool.some((e) => e.scale_modes?.includes(option.value));
  $("scale-help").textContent = !resized
    ? "Solo se aplica cuando se reduce la resolución."
    : "Automática selecciona Lanczos, HQ u otra ruta probada en la GPU asignada. Restauración añade un enfoque moderado.";
}
function validateProfileChoice() {
  syncCapabilities();
  if (operationMode() === "copy") return;
  if ($("gpu_mode").value === "choose" && !chosenGpus.size) throw Error("Marca al menos una GPU o elige Automático.");
  for (const id of operationMode() === "recompress" ? ["quality_mode", "limit_mode"] : ["codec", "bit_depth", "color", "scale_mode", "quality_mode", "limit_mode"]) {
    const option = [...($(id).options || [])].find(
      (o) => o.value === $(id).value,
    );
    if (option?.disabled && !$(id).disabled)
      throw Error(
        "Opción no compatible o no validada con la GPU y motor seleccionados. " +
          $("output-capability-note").textContent,
      );
  }
}
function syncColor() {
  const resized = ($("resolution").value || "original") !== "original";
  const canToneMap = preferredPool().some((e) => e.hdr_enabled);
  for (const option of $("color").options || [])
    option.disabled = option.value !== "sdr" && (resized || !canPreserveHDR());
  for (const option of $("color").options || [])
    if (option.value === "sdr") {
      option.textContent = canToneMap
        ? "Convertir HDR / Dolby Vision a SDR · BT.709"
        : "SDR · Solo fuentes SDR con esta selección";
      option.title = canToneMap
        ? "Ruta de tone mapping HDR habilitada"
        : checkFor(preferredPool(), "tone_mapping").reason;
    }
  if (resized) $("color").value = "sdr";
  $("color-help").textContent = {
    preserve:
      "Conserva SDR, HDR10, HLG y, con MKV y una GPU validada, Dolby Vision 8.1 y HDR10+. Para HDR utiliza HEVC de 10 bits y filtros neutros.",
    sdr: "Convierte HDR a SDR con tone mapping en GPU. Dolby Vision 5/8 requiere una ruta validada; DV 7 sigue bloqueado.",
    hdr10:
      "Conserva la base HDR10 y elimina explícitamente DV 8.1 compatible y HDR10+ dinámico. Mantiene 10 bits, BT.2020 y PQ. No crea HDR a partir de SDR.",
  }[$("color").value || "sdr"];
  if (resized)
    $("color-help").textContent =
      "Resolución modificada: en esta versión la salida será SDR. Selecciona Original para habilitar la conservación HDR.";
  if (!resized && !canPreserveHDR() && $("color").value !== "sdr")
    $("color-help").textContent +=
      " La selección actual no ha superado la conservación HDR. No se cambiará a SDR automáticamente.";
  if (!canToneMap && $("color").value === "sdr")
    $("color-help").textContent +=
      " HDR → SDR no está habilitado en esta selección. " +
      checkFor(preferredPool(), "tone_mapping").reason;
  $("tone_mapping").disabled = $("color").value !== "sdr" || !canToneMap;
}

// Old running jobs only report the muxer's time. Estimate from the video frame
// count when a sparse copied stream is visibly holding that timestamp back.
function videoDisplayState(snapshot) {
  const live = snapshot.performance?.live;
  if (!live?.length) return snapshot;
  const adjusted = new Map();
  const jobs = snapshot.jobs.map((job) => {
    if (job.state !== "running") return job;
    const sample = live.find((p) => p.job_id === job.id),
      sourceFps = finiteMetric(job.info?.fps),
      sourceDuration = finiteMetric(job.info?.duration),
      duration =
        sourceDuration > 0
          ? Math.min(
              sourceDuration,
              job.settings?.sample_seconds || sourceDuration,
            )
          : null;
    if (
      !sample ||
      finiteMetric(sample.video_seconds) !== null ||
      !(sourceFps > 0) ||
      !(duration > 0) ||
      !(sample.frames > 0) ||
      !(sample.fps > 0)
    )
      return job;
    const estimatedProgress = Math.min(
      99.5,
      (sample.frames / sourceFps / duration) * 100,
    );
    const estimatedSpeed = sample.fps / sourceFps;
    // Avoid replacing normally advancing mux timestamps and allow for encoder delay.
    if (
      !(
        estimatedProgress > job.progress + 0.1 &&
        (finiteMetric(sample.speed) === null ||
          estimatedSpeed > sample.speed * 1.25)
      )
    )
      return job;
    adjusted.set(job.id, {
      ...sample,
      speed: estimatedSpeed,
      speed_estimated: true,
    });
    return { ...job, progress: estimatedProgress, progress_estimated: true };
  });
  if (!adjusted.size) return snapshot;
  return {
    ...snapshot,
    jobs,
    performance: {
      ...snapshot.performance,
      live: live.map((sample) => adjusted.get(sample.job_id) || sample),
    },
  };
}
function jobStage(job) {
  const analysis = job.analysis, detail = job.detail || "";
  if (analysis) {
    const labels = {perceptual:"Análisis perceptual",input:"Análisis previo",limit:"Comprobando objetivo de compresión",source_verification:"Verificación del original",output_verification:"Verificación de la salida"};
    const value = Number.isFinite(analysis.percent) ? Math.min(100, Math.max(0, analysis.percent)) : null;
    const read = value !== null && analysis.total_bytes > 0 ? `${size(analysis.bytes_read)} de ${size(analysis.total_bytes)}` : "";
    return {label: labels[analysis.phase] || "Análisis del archivo", value, read};
  }
  // Older running jobs, and auxiliary stages without a measurable total.
  if (job.state === "running") {
    if (/^(Preparando extracción ISO|Extrayendo título)/.test(detail)) return {label:"Extracción ISO", value:null};
    if (detail.startsWith("Estimando el tamaño")) return {label:"Estimación del tamaño", value:null};
    if (detail.startsWith("Analizando tamaño real")) return {label:"Análisis previo", value:null};
    if (/^(Analizando vídeo|Validando presupuesto|Preparando GPU|Preparando proceso|Buscando GPU|Buscando otra GPU|HDR10\+ detectado)/.test(detail)) return {label:"Preparando vídeo",value:null};
    if (/^(Extrayendo metadatos|Restaurando y verificando metadatos)/.test(detail)) return {label:"Metadatos HDR",value:null};
    if (/^(Verificando|Comprobando el (?:límite|objetivo)|Midiendo bitrate|Generando fotogramas)/.test(detail)) return {label:"Verificación del resultado",value:null};
    if (job.settings?.operation === "copy" || job.resolved?.video_processing === "copy") return {label:"Copia de pistas",value:Math.max(0,Math.min(100,Number(job.progress)||0))};
  }
  return {label:job.progress_estimated ? "Progreso del vídeo (estimado)" : "Progreso del archivo",value:Math.max(0,Math.min(100,Number(job.progress)||0))};
}
function jobProgress(job) {
  const stage = jobStage(job);
  const percentage = stage.value === null ? "En curso" : stage.value.toLocaleString(uiLanguage(), {minimumFractionDigits:1, maximumFractionDigits:1})+"%";
  const label = `${stage.label}${stage.read ? " · " + stage.read : ""}`;
  const meter = stage.value === null
    ? `<div class="progress indeterminate" role="progressbar" aria-label="${esc(stage.label)}"></div>`
    : `<div class="progress"><progress max="100" value="${stage.value}" aria-label="${esc(stage.label)} · ${esc(job.source)}"></progress></div>`;
  return `<div class="job-progress-heading"><span>${esc(label)}</span><strong>${percentage}</strong></div>${meter}`;
}
let lastJobs = "";
const jobPages = {};
const jobTabStates = {active:["running","queued"], completed:["completed"], failed:["failed","cancelled","interrupted"], skipped:["skipped"]};
let jobsLoading = false;
let jobsFetching = false;
let jobsError = "";
let jobsRequest = 0;
function jobTabCount(tab, counts = state?.job_counts) {
  const states = jobTabStates[tab];
  return counts ? states.reduce((total, key) => total + (counts[key] || 0), 0)
    : (state?.jobs || []).filter(j => states.includes(j.state)).length;
}
const newInstall = () => !Object.values(state.job_counts || {}).some(Boolean) && !state.jobs.length;
function renderJobPagination() {
  const page = jobPages[filter];
  $("jobs-pagination").hidden = !page || page.pages <= 1;
  if (!page) return;
  const first = (page.page - 1) * page.page_size + 1;
  const last = first + page.items.length - 1;
  $("jobs-range").textContent = jobsLoading ? "Cargando…" : `${first}–${last} de ${page.total}`;
  $("jobs-previous").disabled = jobsLoading || page.page <= 1;
  $("jobs-next").disabled = jobsLoading || page.page >= page.pages;
}
async function loadJobsPage(page = 1, quiet = false) {
  const tab = filter;
  const request = ++jobsRequest;
  jobsFetching = true;
  jobsLoading = !quiet;
  jobsError = "";
  if (!quiet) renderJobs();
  try {
    const response = await api(`/jobs/page?tab=${encodeURIComponent(tab)}&page=${page}`);
    if (request === jobsRequest) jobPages[tab] = response;
  } catch (e) {
    if (request === jobsRequest) {
      jobsError = e.message;
      if (!quiet) toast(e.message, true);
    }
  } finally {
    if (request === jobsRequest) {
      jobsFetching = false;
      jobsLoading = false;
      renderJobs();
    }
  }
}
function renderQueue() {
  const queue = state.queue || {}, counts = state.job_counts || {};
  const queued = counts.queued || 0, retry = (counts.failed || 0) + (counts.interrupted || 0);
  $("queue-pause").textContent = queue.paused ? "Reanudar cola" : "Pausar cola";
  $("queue-pause").hidden = filter !== "active" || (newInstall() && !queue.paused);
  $("queue-cancel").textContent = `Cancelar en cola (${queued})`;
  $("queue-cancel").hidden = filter !== "active" || !queued;
  $("queue-retry").textContent = `Reintentar fallidos (${retry})`;
  $("queue-retry").hidden = filter !== "failed" || !retry;
  $("queue-restore").textContent = `Volver a poner en cola (${counts.cancelled || 0})`;
  $("queue-restore").hidden = filter !== "failed" || !counts.cancelled;
  $("queue-notice").hidden = !queue.paused && !queue.waiting;
  $("queue-notice-title").textContent = queue.paused ? "Cola en pausa." : counts.running ? "Hay vídeos en espera." : "La cola está esperando.";
  $("queue-notice-text").textContent = queue.paused ? "Los vídeos en curso terminan. No se empieza ninguno más." : queue.waiting || "";
}
function jobGpu(j) {
  return j.gpu_id ? gpuLabel(j.gpu_id, j.gpu_name) : j.gpu_name || "";
}
function jobDescription(j, gpu = true) {
  if (j.settings?._iso?.action === "extract") {
    return [j.info.codec?.toUpperCase(), j.info.hdr, size(j.input_size), "Extracción a MKV"].filter(Boolean).join(" · ");
  }
  if (j.settings?._iso && !j.settings._rule_id && !j.settings._iso.metadata) {
    return [j.info.codec?.toUpperCase(), size(j.input_size), "ISO · Selección de perfil al extraer"].filter(Boolean).join(" · ");
  }
  const codec = j.info.output?.codec || (j.settings.operation && j.settings.operation !== "convert" ? j.info.codec : j.settings.codec) || "vídeo";
  return `${j.info.codec?.toUpperCase() || "Analizar al iniciar"} · ${j.info.hdr || "Vídeo"} · ${size(j.input_size)} / ${codec.toUpperCase()} · ${(j.settings.container || "mkv").toUpperCase()} · ${outputLabel(j.settings, j.info)}${j.settings._rule_name ? " · Regla: " + j.settings._rule_name : ""}${gpu && j.gpu_name ? " · " + jobGpu(j) + " / " + (j.backend || "").toUpperCase() : ""}`;
}
function jobSource(j) {
  const disc = j.settings?._iso;
  if (!disc) return j.source;
  const m = disc.metadata;
  if (m?.episode != null) return `${m.title} · ${episodeNumber(m)}${m.episode_title ? " · " + m.episode_title : ""}`;
  if (m?.provider === "TMDB" && m.media_type === "movie") return m.title;
  return `${j.source} · Título ${String(disc.playlist).padStart(5, "0")}`;
}
function completedJobRow(j) {
  const sample = j.kind === "sample";
  const content = `<span class="completed-artwork">${artworkMarkup(j.artwork)}</span>
      <span class="file-info">
        <span class="file-title"><b data-i18n-ignore title="${esc(jobSource(j))}">${esc(jobSource(j))}</b></span>
        <small>${esc(jobDescription(j))}</small>
        <small>${esc(j.detail || "Conversión verificada")}</small>
      </span>
      <span class="completed-result"><span class="job-badge completed file-processed">${icon("check")}${sample ? "Muestra" : "Completado"}</span><small>${size(j.output_size)}</small></span>`;
  return sample
    ? `<div class="file-row completed-job completed-sample"><div class="file-overview">${content}</div></div>`
    : `<button type="button" class="file-row completed-job" data-open-library="${esc(j.id)}" aria-haspopup="dialog" aria-label="Ver resultado de ${esc(jobSource(j))}"><span class="file-overview">${content}</span></button>`;
}
function eventJobRow(j) {
  const timestamp = j.finished || j.created;
  const date = timestamp ? new Date(timestamp * 1000).toLocaleString(uiLanguage(), {dateStyle:"short",timeStyle:"short"}) : "";
  const detail = j.detail || labels[j.state];
  const firstLine = detail.split(/\r?\n/, 1)[0];
  const summary = firstLine.length > 200 ? firstLine.slice(0,200) + "…" : firstLine;
  const hasDetail = detail !== summary;
  const detailId = `job-event-detail-${j.id}`;
  return `<article class="job job-event"><div class="job-title">
    <span class="icon-box">${icon("film")}</span>
    <div class="job-info"><div class="job-name" data-i18n-ignore>${esc(jobSource(j))}</div><p class="job-event-detail">${esc(summary)}</p></div>
    <div class="job-event-status"><span class="job-badge ${esc(j.state)}">${esc(labels[j.state])}</span>${date ? `<small>${esc(date)}</small>` : ""}${hasDetail ? `<button type="button" class="text-button job-event-toggle" data-job-detail="${esc(detailId)}" aria-controls="${esc(detailId)}" aria-expanded="false">Ver detalle</button>` : ""}</div>
  </div>${hasDetail ? `<pre id="${esc(detailId)}" class="job-event-log" hidden>${esc(detail)}</pre>` : ""}</article>`;
}
function activeJobRow(j) {
  return `<article class="job job-active ${j.state === "running" ? "running" : ""}"><div class="job-title">
    <span class="icon-box">${icon("film")}</span>
    <div class="job-info"><div class="job-name" data-i18n-ignore>${esc(jobSource(j))}</div><div class="job-meta">${esc(jobDescription(j, false))}</div>${j.gpu_id ? `<div class="job-gpu">${icon("chip")}<b>${esc(jobGpu(j))}</b><span>${esc((j.backend || "").toUpperCase())}</span></div>` : ""}<div class="job-active-detail">${esc(j.detail || "Esperando su turno")}</div></div>
    <div class="job-active-actions"><span class="job-badge ${esc(j.state)}">${esc(labels[j.state])}</span><button class="text-button" data-action="cancel" data-id="${esc(j.id)}">Cancelar</button></div>
  </div>${j.state === "running" ? jobProgress(j) : ""}</article>`;
}
function renderJobs() {
  if (!state) return;
  renderQueue();
  renderJobPagination();
  const page = jobPages[filter];
  // Show the currently available active jobs while the first page loads.
  const selected = page?.items || (filter === "active" ? state.jobs.filter(j => jobTabStates.active.includes(j.state)).slice(0,10) : []);
  const data = JSON.stringify([selected, filter, jobsLoading, jobsError, jobTabCount(filter), state.settings.metadata, newInstall(), gpuSlots().map(slot => slot.name)]);
  if (data === lastJobs) return;
  lastJobs = data;
  if (!selected.length && (jobsError || (!page && jobTabCount(filter) > 0))) {
    $("jobs").innerHTML = jobsError
      ? empty("No se pudo cargar el listado", jobsError, '<button class="text-button" data-reload-jobs>Reintentar</button>')
      : empty("Cargando trabajos…", "Consultando el listado.");
    return;
  }
  if (!selected.length && filter === "active" && newInstall()) {
    $("jobs").innerHTML = empty("Empieza con un vídeo",
      "Elige un archivo, compara un fragmento y ajusta el perfil antes de escanear toda la carpeta.",
      `<button class="button primary" type="button" data-open-files>${icon("folder")}Elegir un vídeo</button>`);
    return;
  }
  if (!selected.length) {
    $("jobs").innerHTML = empty(
      filter === "active"
        ? "No hay trabajos activos"
        : filter === "completed"
          ? "No hay conversiones completadas"
          : filter === "skipped"
            ? "Sin trabajos omitidos"
            : "Sin incidencias",
      filter === "active"
        ? "Escanea la carpeta de entrada o selecciona vídeos en Archivos de entrada."
        : filter === "completed"
          ? "Los resultados verificados se mostrarán aquí."
          : filter === "skipped"
            ? "Los trabajos excluidos por las reglas se mostrarán aquí."
            : "Los errores, cancelaciones e interrupciones aparecerán aquí.",
      filter === "active"
        ? '<button class="text-button" data-open-files>Ver archivos de entrada</button>'
        : "",
    );
    return;
  }
  const row = filter === "completed" ? completedJobRow : filter === "active" ? activeJobRow : eventJobRow;
  $("jobs").innerHTML = selected.map(row).join("");
  if (jobsError) $("jobs").innerHTML += `<div class="job-page-error">${esc(jobsError)} <button class="text-button" data-reload-jobs>Reintentar carga</button></div>`;
}

const advancedDefaults = {
  denoise: false,
  denoise_strength: "light",
  sharpen: "off",
  deinterlace: false,
  deinterlace_mode: "auto",
  brightness: 0,
  contrast: 1,
  saturation: 1,
  gamma: 1,
  tone_mapping: "bt.2390",
};
const imageFields = ["brightness", "contrast", "saturation", "gamma"];
const advancedSelects = [
  "denoise_strength",
  "sharpen",
  "deinterlace_mode",
  "tone_mapping",
];
function advancedValues() {
  if (operationMode() === "convert" && ["preserve","hdr10"].includes($("color").value))
    return {...advancedDefaults};
  return {
    denoise: $("denoise").checked,
    deinterlace: $("deinterlace").checked,
    ...Object.fromEntries(advancedSelects.map((k) => [k, $(k).value])),
    ...Object.fromEntries(imageFields.map((k) => [k, Number($(k).value)])),
  };
}
function filterDescriptions(values) {
  const s = { ...advancedDefaults, ...values },
    labels = [];
  if (s.denoise)
    labels.push(
      "Ruido " +
        ({ light: "suave", medium: "medio", strong: "alto" }[
          s.denoise_strength
        ] || "suave"),
    );
  if (s.sharpen !== "off")
    labels.push("Enfoque " + (s.sharpen === "light" ? "suave" : "medio"));
  if (s.deinterlace)
    labels.push(
      s.deinterlace_mode === "all"
        ? "Entrelazado forzado"
        : "Entrelazado automático",
    );
  for (const key of imageFields)
    if (Number(s[key]) !== advancedDefaults[key])
      labels.push(
        {
          brightness: "Brillo",
          contrast: "Contraste",
          saturation: "Saturación",
          gamma: "Medios tonos",
        }[key],
      );
  if (s.tone_mapping !== "bt.2390")
    labels.push(
      "HDR: " +
        ({ mobius: "Mobius", reinhard: "Reinhard" }[s.tone_mapping] ||
          s.tone_mapping),
    );
  return labels;
}
function syncAdvanced() {
  const values = advancedValues(),
    labels = filterDescriptions(values);
  for (const key of imageFields)
    $(key + "-value").value = Number(values[key]).toFixed(2);
  const preserve = operationMode() !== "convert" || ["preserve","hdr10"].includes($("color").value);
  $("denoise_strength").disabled = preserve || !values.denoise;
  $("deinterlace_mode").disabled = preserve || !values.deinterlace;
  for (const key of ["denoise","deinterlace","sharpen",...imageFields]) $(key).disabled = preserve;
  $("filter-count").textContent = labels.length
    ? `${labels.length} AJUSTE${labels.length === 1 ? "" : "S"}`
    : "SIN FILTROS";
  $("filter-summary").textContent = labels.length
    ? labels.join(" · ")
    : "Imagen original · sin correcciones";
}
let selectedGpuId = null;
const physicalId = (e) =>
  e.gpu_id ||
  (e.pci_bus
    ? "pci:" + e.pci_bus
    : e.device?.startsWith("cuda:")
      ? e.device
      : "drm:" + e.device);
const engineBars = (engines) =>
  Object.entries(engines || {})
    .filter(([, value]) => value != null)
    .map(
      ([label, value]) =>
        `<div class="engine-meter"><div><span>${esc(label)}</span><b>${Number(value).toFixed(1)}%</b></div><progress max="100" value="${Math.max(0, Math.min(100, Number(value)))}" aria-label="${esc(label)}"></progress></div>`,
    )
    .join("");
const gpuStatusNames = {
  supported: "Compatible",
  failed: "Prueba fallida",
  unavailable: "No disponible ahora",
  not_tested: "Sin validar",
  disabled: "Desactivado",
  not_implemented: "No implementado",
};
// State of a card in words. The file name stays apart because it is not translated.
function slotStatus(slot) {
  const job = slot.job_id && state.jobs.find(j => j.id === slot.job_id);
  const source = job ? jobSource(job) : "";
  if (gpuDisabled(slot.gpu_id)) return {key:"reserved", text:"Reservada", source,
    note:slot.job_id ? "Termina el vídeo en curso." : "No recibe trabajos nuevos."};
  if (slot.state === "busy") return {key:"working", text:slot.job_id ? "Convirtiendo" : "Ocupada", source, note:slot.reason || ""};
  if (slot.state === "unavailable") return {key:"failed", text:"No disponible", source, note:slot.reason || ""};
  if (slot.state === "checking") return {key:"checking", text:"Comprobando…", source, note:slot.reason || ""};
  return {key:"ready", text:"Libre", source, note:slot.reason || ""};
}
function slotDetail(status) {
  return `${status.source ? `<small class="gpu-slot-source" data-i18n-ignore title="${esc(status.source)}">${esc(status.source)}</small>` : ""}${status.note ? `<small>${esc(status.note)}</small>` : ""}`;
}
// Videos that can run together with the enabled cards and the chosen limit.
function parallelCapacity(cards) {
  const limit = state.settings.max_parallel || cards;
  return Math.min(limit, cards);
}
function usableEngines(s) {
  return s.gpu.backends.filter(e =>
    !gpuDisabled(physicalId(e)) && gpuSlot(physicalId(e))?.state !== "unavailable" &&
    (s.settings.backend === "auto" || s.settings.backend === e.id) &&
    routingProfiles(s).some(p => profileEngines([e], p).length));
}
function gpuUsage() {
  const slots = gpuSlots(), enabled = slots.filter(slot => !gpuDisabled(slot.gpu_id));
  if (!slots.length) return "";
  if (!enabled.length) return "Todas las GPU están reservadas. La cola espera hasta que habilites una.";
  const capacity = parallelCapacity(new Set(usableEngines(state).map(physicalId)).size);
  return capacity > 1 ? `Se convierten hasta ${capacity} vídeos a la vez.` : capacity ? "Se convierte un vídeo a la vez." : "";
}
function gpuMemorySize(mib) {
  return mib >= 1024 ? `${metricText(mib / 1024, 2)} GiB` : `${metricText(mib, 1)} MiB`;
}
function gpuMemoryUsage(used) {
  return finiteMetric(used) === null ? "" : `Uso global: ${gpuMemorySize(used)}`;
}
function renderGPU(g, s) {
  const slots = gpuSlots(), devices = g.hardware?.devices || [],
    processes = g.processes || [];
  const activeProfiles = routingProfiles(state);
  const allEligible = g.backends.filter(
    (b) =>
      (s.backend === "auto" || b.id === s.backend) &&
      activeProfiles.some((p) => allowsGpu(p, physicalId(b))),
  );
  if (!slots.some((slot) => slot.gpu_id === selectedGpuId))
    selectedGpuId = allEligible[0]
      ? physicalId(allEligible[0])
      : slots[0]?.gpu_id || null;
  const gpu = devices.find((d) => physicalId(d) === selectedGpuId);
  const engines = g.backends.filter((b) => physicalId(b) === selectedGpuId);
  const eligible = allEligible.filter((b) => physicalId(b) === selectedGpuId);
  const hasRules = savedRouting().rules.some(r => r.enabled);
  const available = eligible.filter(e => activeProfiles.some(p => profileEngines([e], p).length));
  const selected = available[0]?.id;
  const gpuJobs = state.jobs.filter(
    (j) => j.state === "running" && j.gpu_id === selectedGpuId,
  );
  const cards = slots.map(slot => {
    const id = slot.gpu_id, chosen = id === selectedGpuId, status = slotStatus(slot), label = gpuLabel(id);
    const identity = `<span class="gpu-selector-icon">${icon("chip")}</span>
        <span class="gpu-selector-identity"><b>${esc(label)}</b><span class="gpu-selector-status ${status.key}"><i aria-hidden="true"></i>${status.text}</span>${slotDetail(status)}</span>`;
    const selector = slots.length === 1
      ? `<div class="gpu-selector-button">${identity}</div>`
      : `<button type="button" class="gpu-selector-button" data-gpu-id="${esc(id)}" aria-pressed="${chosen}">${identity}</button>`;
    return `<article class="gpu-card ${chosen ? "selected" : ""}">
      ${selector}
      <label class="switch" title="${gpuDisabled(id) ? "Usar esta GPU" : "Reservar esta GPU"}"><input type="checkbox" role="switch" data-gpu-enabled="${esc(id)}" aria-label="Usar ${esc(label)}" ${gpuDisabled(id) ? "" : "checked"} /><span></span></label>
    </article>`;
  }).join("");
  updateMarkup($("gpu-selector"), cards);
  $("gpu-parallel-note").textContent = gpuUsage();
  const reserved = selectedGpuId !== null && gpuDisabled(selectedGpuId);
  const excludedByProfile = engines.length > 0 && !eligible.length;
  $("gpu-status").textContent = gpuJobs.length
    ? "Convirtiendo"
    : reserved
      ? "Reservada"
    : activeProfiles.length && activeProfiles.every(p => p.operation === "copy") && engines.length
      ? "GPU operativa · copia directa"
    : available.length
      ? "Disponible para el perfil"
      : excludedByProfile
        ? "Fuera del perfil"
        : engines.length
          ? "Perfil no compatible"
          : "GPU no disponible";
  $("gpu-status").classList.toggle(
    "ready",
    Boolean(gpuJobs.length || !reserved && (available.length || activeProfiles.length && activeProfiles.every(p => p.operation === "copy") && engines.length)),
  );
  $("gpu-model").textContent = gpu
    ? `${gpu.vendor} · ${gpuLabel(selectedGpuId, gpu.name)}`
    : gpuSlot(selectedGpuId)?.name || "Esperando una GPU compatible";
  $("gpu-capabilities-device").textContent = $("gpu-model").textContent;
  const engineNames = {
    qsv: "Intel Quick Sync",
    vaapi: "VAAPI",
    nvenc: "NVIDIA NVENC",
  };
  $("gpu-identity-meta").textContent = engines.length
    ? `Codificación por hardware verificada · ${engines.map((engine) => engineNames[engine.id] || engine.id.toUpperCase()).join(" / ")}`
    : "Sin codificador de vídeo verificado";
  $("gpu-device-details").textContent = gpu
    ? [
        gpu.device,
        gpu.driver
          ? "Controlador " +
            gpu.driver +
            (gpu.driver_version ? " " + gpu.driver_version : "")
          : null,
        gpu.pci_bus ? "PCI " + gpu.pci_bus : null,
      ]
        .filter(Boolean)
        .join(" · ")
    : "—";
  $("encoder-label").textContent = selected
    ? { qsv: "Intel QSV", vaapi: "VAAPI", nvenc: "NVIDIA NVENC" }[selected]
    : activeProfiles.length && activeProfiles.every(p => p.operation === "copy") ? "Copia directa" : "Fuera del perfil";
  $("output-codec").textContent = hasRules ? "Según la regla asignada a cada archivo" :
    `${s.operation === "copy" || s.operation === "recompress" ? "Códec original" : s.codec.toUpperCase()} · ${(s.container || "mkv").toUpperCase()} · ${outputLabel(s)}`;
  $("gpu-frequency-cell").hidden = gpu?.frequency_mhz == null;
  $("gpu-frequency").textContent =
    gpu?.frequency_mhz != null ? `${gpu.frequency_mhz} MHz` : "";
  $("gpu-frequency-note").textContent =
    gpu?.max_frequency_mhz != null
      ? `Máxima configurada: ${gpu.max_frequency_mhz} MHz`
      : "Lectura del controlador";
  const temp = gpu?.temperature_c ?? gpu?.package_temperature_c;
  $("gpu-temperature-cell").hidden = temp == null;
  $("gpu-temperature-label").textContent =
    gpu?.temperature_c != null ? "Temperatura GPU" : "Temperatura paquete CPU";
  $("gpu-temperature").textContent = temp != null ? `${temp} °C` : "";
  $("gpu-temperature-note").textContent =
    gpu?.temperature_c != null
      ? "Sensor de la tarjeta"
      : "CPU e iGPU integradas · sensor del paquete";
  const shared = gpu?.memory_type === "Compartida con el sistema";
  const amd = gpu?.vendor === "AMD";
  $("gpu-memory-label").textContent = amd ? "Memoria de vídeo (VRAM)" : "Memoria de vídeo";
  $("gpu-memory-cell").hidden = !shared && gpu?.memory_total_mib == null;
  $("gpu-memory").textContent = shared
    ? "Compartida"
    : gpu?.memory_total_mib != null
      ? gpuMemorySize(gpu.memory_total_mib)
      : "";
  $("gpu-memory-note").textContent = shared
    ? "RAM del sistema · sin cuota fija"
    : gpuMemoryUsage(gpu?.memory_used_mib) || "Memoria total expuesta";
  $("gpu-gtt-cell").hidden = !(gpu?.gtt_total_mib > 0);
  $("gpu-gtt").textContent = gpu?.gtt_total_mib > 0 ? gpuMemorySize(gpu.gtt_total_mib) : "";
  $("gpu-gtt-note").textContent = gpuMemoryUsage(gpu?.gtt_used_mib);
  $("gpu-utilization-cell").hidden = gpu?.utilization_percent == null;
  $("gpu-utilization").textContent =
    gpu?.utilization_percent == null ? "" : `${gpu.utilization_percent}%`;
  for (const [id, value] of [
    ["gpu-power", gpu?.power_watts],
    ["gpu-package-power", gpu?.package_power_watts],
  ]) {
    $(id + "-cell").hidden = value == null;
    $(id).textContent = value == null ? "" : `${Number(value).toFixed(2)} W`;
  }
  $("gpu-ffmpeg").textContent =
    g.ffmpeg_version || "Versión pendiente de comprobar";
  $("gpu-tone").textContent =
    engines.length && !engines.some((e) => e.hdr_enabled !== false)
      ? "Tone mapping HDR → SDR no habilitado en esta GPU. La conservación HDR utiliza otra ruta."
      : engines.some((e) => e.cuda_tonemap_depths?.length)
        ? "CUDA disponible · tone mapping sin transferir fotogramas a RAM"
        : engines.some((e) => e.opencl_tonemap_depths?.length)
          ? "OpenCL disponible · superficies VAAPI y QSV en GPU"
          : engines.some((e) => e.drm_vulkan_depths?.length)
            ? "VAAPI / Vulkan · superficies compartidas mediante DRM PRIME"
            : g.libplacebo
        ? "libplacebo disponible · GPU Vulkan comprobada por trabajo"
        : "libplacebo no disponible";
  $("gpu-probe-time").textContent = g.checked_at
    ? "Prueba: " +
      new Date(g.checked_at * 1000).toLocaleTimeString(uiLanguage(), {
        hour: "2-digit",
        minute: "2-digit",
      })
    : "Prueba pendiente";
  $("gpu-detail").textContent = g.ready
    ? "Pruebas realizadas por dispositivo y códec. Se valida la GPU asignada antes de cada trabajo."
    : g.error;
  const profileCards = [...new Set(activeProfiles.flatMap(profileGpus))];
  $("gpu-profile-warning").hidden = reserved || activeProfiles.every(p => p.operation === "copy") || !g.ready || Boolean(available.length);
  $("gpu-profile-warning").classList.toggle(
    "profile-excluded",
    excludedByProfile,
  );
  $("gpu-profile-warning").textContent = excludedByProfile
    ? profileCards.length && !profileCards.includes(selectedGpuId)
      ? `Los perfiles activos solo usan ${profileCards.map(id => gpuLabel(id)).join(", ")}. Puedes añadir esta GPU en Perfil de conversión.`
      : `El perfil actual utiliza el motor ${engineNames[s.backend] || s.backend.toUpperCase()}. Puedes cambiarlo en Perfil de conversión.`
    : !engines.length
      ? "No hay un codificador de vídeo verificado en esta GPU. Vuelve a comprobar los dispositivos."
      : !eligible.some((engine) => engine.codecs.includes(s.codec))
        ? `La GPU no tiene codificación ${s.codec.toUpperCase()} comprobada. Revisa el códec de salida del perfil.`
        : s.bit_depth === "10" &&
            !eligible.some(
              (engine) =>
                engine.codecs.includes(s.codec) &&
                engine.pixel_formats?.[s.codec]?.includes("p010le"),
            )
          ? "La codificación de 10 bits del perfil no está verificada en esta GPU."
          : (s.color || "sdr") !== "sdr"
            ? "La conservación del rango dinámico y los metadatos HDR no está verificada con esta GPU y perfil."
            : "La combinación de ajustes del perfil aún no está verificada en esta GPU.";
  if (hasRules && !available.length && !excludedByProfile && engines.length) $("gpu-profile-warning").textContent = "Esta GPU no tiene una ruta de vídeo validada para las reglas de conversión activas.";
  const caps = Object.entries({ h264: "H.264", hevc: "HEVC", av1: "AV1" })
    .map(
      ([key, label]) =>
        `<div class="gpu-codec ${engines.some((e) => e.codecs.includes(key)) ? "" : "unavailable"}"><b>${label}</b><small>${engines.some((e) => e.codecs.includes(key)) ? "Probado" : "No disponible"}</small></div>`,
    )
    .join("");
  updateMarkup($("gpu-capabilities"), caps);
  const diagnostics = (
    g.diagnostics?.length ? g.diagnostics : g.backends
  ).filter((e) => physicalId(e) === selectedGpuId);
  $("gpu-features").innerHTML = [
    ["depth10_hevc", "HEVC de 10 bits"],
    ["hdr_static", "Conservar HDR10 estático"],
    ["tone_mapping", "HDR10 → SDR en GPU"],
    ["dv_preserve", "Conservar Dolby Vision 8.1 + HDR10+"],
    ["bitrate_control", "Control de bitrate variable"],
    ...(diagnostics.some((e) => e.checks?.nvenc_motion) ? [["nvenc_motion", "Calidad de movimiento NVENC"]] : []),
  ]
    .map(([key, label]) => {
      const check = checkFor(diagnostics, key);
      return `<div class="gpu-feature-row"><span>${esc(label)}</span><strong class="feature-${esc(check.state)}">${esc(gpuStatusNames[check.state] || "Sin validar")}</strong><small>${esc(check.reason)}${check.scope ? " · " + esc(check.scope) : ""}</small></div>`;
    })
    .join("");
  const own = processes.filter((p) => p.gpu_id === selectedGpuId),
    ownEngines = {};
  for (const proc of own)
    for (const [label, value] of Object.entries(proc.engines || {}))
      ownEngines[label] = Math.min(100, (ownEngines[label] || 0) + value);
  const globalEngines = gpu?.engines || {},
    useGlobal = Object.keys(globalEngines).length > 0;
  const hasOwnWork = gpuJobs.length > 0 && own.length > 0;
  const bars = hasOwnWork
    ? engineBars(useGlobal ? globalEngines : ownEngines)
    : "";
  $("gpu-engines").innerHTML = bars;
  $("gpu-live-metrics").hidden = !hasOwnWork || !bars;
  $("gpu-idle-note").hidden = gpuJobs.length > 0;
  $("gpu-idle-note").textContent = gpu
    ? "Sin conversiones activas en este dispositivo."
    : "Esperando una GPU compatible.";
  $("gpu-sampling-note").textContent = useGlobal
    ? gpu.engines_scope
    : "Actividad de HWEncoderX · contadores DRM";
  $("gpu-active-work").hidden = gpuJobs.length === 0;
  $("gpu-process-title").textContent =
    `Procesos activos de HWEncoderX (${gpuJobs.length})`;
  const processCards = gpuJobs
    .map((job) => {
      const proc = own.find((p) => p.job_id === job.id);
      return `<article class="gpu-process"><div class="gpu-process-top"><span class="process-tag">ffmpeg · ${esc((job.backend || "").toUpperCase())}</span><b>${Number(job.progress).toFixed(1)}%</b></div><p data-i18n-ignore>${esc(job.source)}</p><div class="gpu-process-meta">${proc ? `<span>PID ${Number(proc.pid)} · contenedor</span>` : "<span>Preparando proceso…</span>"}${proc?.gpu_memory_mib != null ? `<span>DRM residente ${Number(proc.gpu_memory_mib).toFixed(1)} MiB</span>` : ""}${proc?.ram_mib != null ? `<span>RAM proceso ${Number(proc.ram_mib).toFixed(1)} MiB</span>` : ""}</div>${engineBars(proc?.engines)}</article>`;
    })
    .join("");
  $("gpu-processes").innerHTML = processCards;
  renderProcessingOptions(g, s);
}

function renderState() {
  const jobs = state.jobs,
    completed = jobs.filter((j) => j.state === "completed");
  const counts =
    state.job_counts ||
    jobs.reduce((result, job) => {
      result[job.state] = (result[job.state] || 0) + 1;
      return result;
    }, {});
  const runningCount = counts.running || 0,
    queuedCount = counts.queued || 0;
  $("stat-running").textContent = runningCount;
  $("stat-running-note").textContent = runningCount
    ? "Transcodificando vídeo"
    : "Sin conversiones activas";
  $("stat-queued").textContent = queuedCount;
  $("stat-completed").textContent = state.library_summary?.count ?? completed.filter((j) => j.kind !== "sample").length;
  const saved =
    state.library_summary?.reduction_bytes ??
    completed
      .filter((j) => j.kind !== "sample")
      .reduce((sum, j) => sum + j.input_size - j.output_size, 0);
  $("stat-saved-label").textContent =
    saved < 0 ? "Incremento neto" : "Reducción neta";
  $("stat-saved").innerHTML =
    `${(Math.abs(saved) / 1024 ** 3).toFixed(2)} <em>GB</em>`;
  $("queue-count").textContent = runningCount + queuedCount;
  $("active-count").textContent = runningCount + queuedCount;
  $("completed-count").textContent = counts.completed || 0;
  $("jobs-total").textContent = Object.values(counts).reduce(
    (sum, count) => sum + count,
    0,
  );
  $("skipped-count").textContent = counts.skipped || 0;
  $("error-count").textContent =
    (counts.failed || 0) + (counts.cancelled || 0) + (counts.interrupted || 0);
  const s = state.settings;
  const routing = savedRouting();
  const ruleCount = routing.rules.filter(rule => rule.enabled).length;
  $("rule-count").textContent = ruleCount;
  const fallback = routing.fallback === "default" ? "Resto: perfil predeterminado" : "Resto: omitir archivo";
  $("queue-routing-summary").textContent = ruleCount
    ? `Primera coincidencia por archivo · ${fallback}`
    : routing.fallback === "skip" ? "Sin reglas activas · Resto: omitir archivo"
    : `Perfil predeterminado · ${s.operation === "copy" ? "Copia directa" : s.operation === "recompress" ? "Recompresión" : `${s.codec.toUpperCase()} · ${outputLabel(s)}`}`;
  renderScanStatus(s.automatic, state.scan);
  $("input-path").textContent = state.paths.input;
  $("files-path").textContent = state.paths.input;
  $("settings-input").textContent = state.paths.input;
  $("settings-output").textContent = state.paths.output;
  const g = state.gpu;
  $("gpu-required").hidden = !g.checked_at || g.ready;
  $("scan").classList.toggle("primary", !newInstall());
  $("scan").classList.toggle("secondary", newInstall());
  renderGPU(g, s);
  renderCalibration(state);
  renderPerformance(state);
  renderProviderStatus();
  renderAdmins();
  $("footer-version").textContent = "v" + state.version;
  if (!formLoaded) {
    ["backend", "metadata_mode"].forEach(k => ($(k).value = s[k]));
    $("metadata").checked = s.metadata;
    updateMetadataHelp();
    $("ai-base").value = state.ai?.base || "https://api.openai.com/v1";
    $("ai-model").value = state.ai?.model || "";
    if ($("ai-model").value) showAIModels([]);
    $("telegram-chat").value = state.telegram?.chat_id || "";
    $("telegram-enabled").checked = Boolean(state.telegram?.enabled);
    for (const event of ["completed", "incidents", "review"]) {
      $("telegram-" + event).checked = state.telegram?.[event] ?? true;
    }
    loadProfileForm(s);
    formLoaded = true;
  }
  renderRouting();
  syncCapabilities();
  renderJobs();
  if (currentView === "files") {
    if (filesNeedRefresh() && !filesLoading && !$("login-dialog").open) loadFiles();
    else if (!filesLoading && syncFileJobs()) {
      renderFiles();
      if (filesUpdatedAt && !filesError) renderFilesSummary();
    }
  }
  const jobsPage = jobPages[filter];
  const jobsTotal = jobTabCount(filter, counts);
  if (currentView === "activity" && !jobsFetching && (!jobsError || filter === "active") &&
      (!jobsPage || jobsPage.total !== jobsTotal || (filter === "active" && jobsTotal > 0)))
    loadJobsPage(jobsPage?.page || 1, true);
  if (!$("view-library").hidden) loadLibrary();
}
async function refresh() {
  if (polling) return;
  polling = true;
  const revision = routingRevision;
  try {
    const updated = videoDisplayState(await api("/state", "GET", undefined, { signal: AbortSignal.timeout(15000) }));
    if (revision !== routingRevision && state?.routing) updated.routing = state.routing;
    state = updated;
    $("connection").hidden = true;
    renderState();
  } catch (e) {
    if (!state && !$("login-dialog").open) {
      $("files-status").textContent = "Sin conexión con el servidor. Pulsa Actualizar para volver a intentarlo.";
    }
    $("connection").textContent = "Sin conexión";
    $("connection").hidden = false;
  } finally {
    polling = false;
  }
}
const filesCacheKey = "hwencoderx.files.inventory.v1";
function inventoryPolicy(profile) {
  // The inventory is affected by selection rules and skip-compliant checks,
  // not encoder quality, metadata preferences, or other job settings.
  // The cards only matter to recompression, which needs them to encode the source codec.
  const sorted = values => Array.isArray(values) ? [...values].sort() : null;
  const operation = profile.operation || "convert";
  const sizeMode = profile.input_size_mode || "any", bitrateMode = profile.input_bitrate_mode || "any";
  const selection = {
    operation, extensions:sorted(profile.input_extensions), codecs:sorted(profile.input_codecs),
    ranges:sorted(profile.input_ranges), sizeMode, size:sizeMode==="any"?null:profile.input_size_gb,
    bitrateMode, bitrate:bitrateMode==="any"?null:profile.input_bitrate_mbps
  };
  if (operation==="recompress")
    selection.hardware = [state?.gpu?.checked_at ?? null, Boolean(state?.gpu?.checking), state?.settings?.backend || "auto", sorted(profileGpus(profile))];
  if (operation==="copy" || operation==="convert" && profile.skip_compliant) {
    Object.assign(selection, {
      container:profile.container || "mkv",
      audioMode:profile.audio_mode || "all", audioLanguages:profile.audio_mode==="languages"?sorted(profile.audio_languages):null,
      subtitleMode:profile.subtitle_mode || "all", subtitleLanguages:profile.subtitle_mode==="languages"?sorted(profile.subtitle_languages):null
    });
  }
  if (operation==="convert" && profile.skip_compliant) {
    Object.assign(selection, {
      skipCompliant:true, codec:profile.codec, color:profile.color, resolution:profile.resolution, bitDepth:profile.bit_depth,
      denoise:Boolean(profile.denoise), deinterlace:Boolean(profile.deinterlace), sharpen:profile.sharpen,
      brightness:profile.brightness, contrast:profile.contrast, saturation:profile.saturation, gamma:profile.gamma,
      compressionLimit:profileLimit(profile)!=="none"
    });
    if (profile.resolution==="auto" || profile.perceptual) Object.assign(selection, {
      perceptual:Boolean(profile.perceptual && ["balanced","quality","compression","disabled"].includes(qualityChoice(profile)) && profileLimit(profile)!=="size_target"),
      viewingDisplay:profile.viewing_display, screenResolution:profile.screen_resolution,
      screenInches:profile.screen_inches, viewingDistance:profile.viewing_distance
    });
  }
  return selection;
}
function inventorySignature() {
  const routing = savedRouting();
  const rules = routing.rules.filter(rule=>rule.enabled).map(rule=>[rule.id,rule.name,inventoryPolicy(rule.settings)]);
  return JSON.stringify([state?.paths?.input,routing.fallback,rules,routing.fallback==="default"?inventoryPolicy(state?.settings||{}):null]);
}
function restoreFilesCache() {
  if (filesCacheChecked || !state) return;
  filesCacheChecked = true;
  try {
    const saved = JSON.parse(sessionStorage.getItem(filesCacheKey) || "null");
    if (!saved || saved.signature !== inventorySignature() || !Array.isArray(saved.files)) return;
    files = saved.files;
    filesUpdatedAt = saved.updatedAt || "";
    filesInventorySignature = saved.signature;
    filesLoadAttempted = true;
    syncFileJobs();
    if (currentView === "files") {
      renderFiles();
      renderFilesSummary();
    }
  } catch {
    // The list remains usable when browser storage is unavailable or full.
  }
}
function persistFilesCache() {
  try {
    sessionStorage.setItem(filesCacheKey,JSON.stringify({signature:filesInventorySignature,updatedAt:filesUpdatedAt,files}));
  } catch {
    // In-memory navigation caching remains available.
  }
}
function filesNeedRefresh() {
  restoreFilesCache();
  return !filesLoadAttempted || filesInventorySignature !== inventorySignature();
}
function setFilesLoading(loading) {
  filesLoading = loading;
  const button = $("refresh-files");
  button.disabled = loading;
  button.setAttribute("aria-busy", String(loading));
  $("refresh-files-label").textContent = loading ? "Actualizando…" : "Actualizar";
  $("refresh-files-icon").hidden = loading;
  $("refresh-files-spinner").hidden = !loading;
  $("files-list").setAttribute("aria-busy", String(loading));
}
async function loadFiles() {
  if (filesLoading) return;
  if (!state) {
    $("files-status").textContent = "Conectando con el servidor…";
    return refresh();
  }
  filesCacheChecked = true;
  filesLoadAttempted = true;
  filesInventorySignature = inventorySignature();
  filesError = "";
  const previous = files.length > 0;
  const next = [];
  let total = null, processed = 0, lastPaint = 0;
  const progress = $("files-progress"), count = $("files-scan-count");
  setFilesLoading(true);
  $("files-status").textContent = "Buscando vídeos en la carpeta de entrada…";
  progress.hidden = false;
  progress.removeAttribute("value");
  count.hidden = true;
  if (!previous) renderFiles();
  function receive(event) {
    total = event.total;
    processed = event.processed;
    if (event.file) next.push(event.file);
    progress.max = Math.max(total, 1);
    progress.value = processed;
    count.hidden = false;
    count.textContent = `${processed} / ${total}`;
    $("files-status").textContent = "Analizando archivos y comprobando las reglas…";
    if (!previous && event.file && (next.length === 1 || Date.now() - lastPaint >= 160 || processed === total)) {
      files = [...next];
      renderFiles();
      lastPaint = Date.now();
    }
  }
  const controller = new AbortController();
  let idleTimer;
  function resetIdleTimer() {
    clearTimeout(idleTimer);
    idleTimer = setTimeout(() => controller.abort(), 45000);
  }
  try {
    resetIdleTimer();
    const response = await api("/files/stream", "GET", undefined, { raw: true, signal: controller.signal });
    const reader = response.body?.getReader();
    if (reader) {
      const decoder = new TextDecoder();
      let buffer = "";
      try {
        while (true) {
          const {value, done} = await reader.read();
          if (value?.length) resetIdleTimer();
          buffer += decoder.decode(value, {stream: !done});
          const lines = buffer.split("\n");
          buffer = lines.pop();
          for (const line of lines) if (line.trim()) receive(JSON.parse(line));
          if (done) break;
        }
        if (buffer.trim()) receive(JSON.parse(buffer));
      } finally { reader.releaseLock(); }
    } else {
      for (const line of (await response.text()).split("\n")) if (line.trim()) receive(JSON.parse(line));
    }
    if (total === null || processed !== total) throw Error("El análisis de la carpeta no se completó");
    files = next;
    syncFileJobs();
    filesUpdatedAt = new Date().toLocaleTimeString(uiLanguage(), {hour:"2-digit", minute:"2-digit"});
    persistFilesCache();
    renderFilesSummary();
  } catch (e) {
    filesError = controller.signal.aborted
      ? "El servidor dejó de enviar datos durante 45 segundos. Pulsa Actualizar para reintentar."
      : e instanceof TypeError ? "Se perdió la conexión con el servidor. Pulsa Actualizar para reintentar." : e.message;
    $("files-status").textContent = files.length ? "No se pudo actualizar. " + filesError : "Actualización interrumpida";
  } finally {
    clearTimeout(idleTimer);
    setFilesLoading(false);
    progress.hidden = true;
    count.hidden = true;
    renderFiles();
  }
}
function inputBitrateText(file) {
  if (file.iso) return "Imagen ISO · Blu-ray / UHD";
  if (!file.video_bitrate) return file.stable ? "Bitrate no disponible" : "Bitrate pendiente";
  const rate = (file.video_bitrate/1e6).toLocaleString(uiLanguage(), {minimumFractionDigits:2,maximumFractionDigits:2});
  return `<span title="${file.video_bitrate_source === "measured" ? "Medido a partir de los paquetes de vídeo" : "Bitrate medio declarado por el archivo"}">${rate} Mbps vídeo</span>`;
}
const fileActive = f => ["queued", "running"].includes(f.job?.state);
const fileIncident = f => ["failed", "cancelled", "interrupted"].includes(f.job?.state);
const fileSkipped = f => f.job?.state === "skipped";
const fileCanProcess = f => f.stable && !fileActive(f) && !fileRequests.has(f.path) && (!f.excluded || f.manual_repeat);
const fileCanPreview = f => f.stable && (!f.excluded || f.manual_repeat || ["Omitido: ya cumple el perfil de salida", "Omitido: el archivo ya conserva las pistas elegidas", "Omitido: Recomprimir vídeo no está disponible para este códec con la GPU seleccionada. Usa Convertir vídeo."].includes(f.reason));
function renderFilesSummary() {
  const processed = files.filter(f => f.completed_count > 0).length;
  const available = files.filter(f => fileCanProcess(f) && !fileSkipped(f)).length;
  $("files-status").textContent = `${files.length} ${files.length === 1 ? "archivo" : "archivos"} · ${processed} ${processed === 1 ? "procesado" : "procesados"} · ${available} ${available === 1 ? "disponible" : "disponibles"} · Actualizado a las ${filesUpdatedAt}`;
}
function syncFileJobs() {
  const history = new Map();
  for (const job of state?.jobs || []) {
    if (job.kind === "sample") continue;
    const fingerprint = job.source_fingerprint || job.fingerprint;
    if (!fingerprint) continue;
    if (!history.has(fingerprint)) history.set(fingerprint, []);
    history.get(fingerprint).push(job);
  }
  let changed = false;
  const compare = (a,b) => a.created-b.created || a.id.localeCompare(b.id);
  for (const file of files) {
    const jobs = history.get(file.source_fingerprint);
    if (!jobs?.length) continue;
    jobs.sort(compare);
    for (const job of jobs) {
      if (job.state === "completed" && (!file.result || compare(job, file.result) > 0)) {
        file.result = job;
        file.completed_count = (file.completed_count || 0) + 1;
        changed = true;
      }
    }
    const job = [...jobs].reverse().find(j => ["queued","running"].includes(j.state)) || jobs.at(-1);
    if (file.job && file.job.id !== job.id && compare(file.job, job) > 0 && !["queued","running"].includes(job.state)) continue;
    const previous = file.job;
    if (!previous || previous.id !== job.id || previous.state !== job.state || Math.floor(previous.progress || 0) !== Math.floor(job.progress || 0)) changed = true;
    file.job = job;
    if (file.reason === "Omitido: ya cumple el perfil de salida") {
      const repeat = !fileActive(file) && (fileIncident(file) || Boolean(file.result));
      if (file.manual_repeat !== repeat) changed = true;
      file.manual_repeat = repeat;
    }
  }
  return changed;
}
function fileStatus(f) {
  if (fileActive(f)) return {key:f.job.state, text:f.job.state === "running" ? `Procesando · ${Math.floor(f.job.progress || 0)}%` : "En cola"};
  if (fileIncident(f)) return {key:f.job.state, text:labels[f.job.state]};
  if (fileSkipped(f)) return {key:"skipped", text:"Omitido"};
  if (f.completed_count > 0) return {key:"completed", text:"Procesado"};
  if (!f.stable) return {key:"recent", text:"Reciente"};
  if (f.excluded && !f.manual_repeat) return {key:"skipped", text:"Omitido"};
  return {key:"pending", text:"Pendiente"};
}
function fileStatusMarkup(f) {
  const status = fileStatus(f);
  const completed = `<span class="job-badge completed file-processed">${icon("check")}Procesado</span>`;
  if (status.key === "completed") return completed;
  return `${f.completed_count > 0 ? completed : ""}<span class="job-badge ${esc(status.key)}">${esc(status.text)}</span>`;
}
const fileAction = f => f.iso && !f.iso_convert ? "Analizar ISO" : fileSkipped(f) ? "Intentar de nuevo" : "Procesar";
function fileRow(f) {
  const available = fileCanProcess(f);
  const reason = f.reason ? (f.manual_repeat ? "Reprocesamiento manual disponible" : f.reason)
    : fileSkipped(f) ? (f.job.detail || "").split(/\r?\n/, 1)[0] : "";
  return `<div class="file-row" data-file-detail="${esc(f.path)}">
    <button class="file-overview" type="button" aria-haspopup="dialog" aria-label="Ver detalles de ${esc(f.path)} · ${esc(fileStatus(f).text)}">
      ${icon("film")}<span class="file-info">
        <span class="file-title"><b data-i18n-ignore>${esc(f.path)}</b>${fileStatusMarkup(f)}</span>
        <small>${size(f.size)} · ${inputBitrateText(f)}${f.rule_name ? " · Regla: " + esc(f.rule_name) : ""}</small>
        ${reason ? `<small>${esc(reason)}</small>` : ""}
      </span>
    </button>
    <button type="button" class="button secondary" data-enqueue="${esc(f.path)}" ${available ? "" : "disabled"}${!f.iso && f.completed_count > 0 ? ' title="Crea una nueva versión con el perfil vigente"' : ""}>${fileAction(f)}</button>
  </div>`;
}
function fileTrackText(tracks, audio = false) {
  if (!tracks.length) return "Sin pistas";
  return tracks.map(track => {
    const language = trackLanguages.find(([code]) => code === track.language)?.[1] || track.language || "Sin idioma";
    const flags = [track.default ? "predeterminado" : "", track.forced ? "forzado" : ""].filter(Boolean);
    return [language, track.codec?.toUpperCase(), audio && track.channels ? `${track.channels} canales` : "", ...flags].filter(Boolean).map(translate).join(" · ");
  }).join("; ");
}
function renderFileDetail(f) {
  $("file-detail-path").textContent = f.path;
  $("file-detail-status").innerHTML = fileStatusMarkup(f);
  const d = f.details || {};
  const facts = [["Tamaño original", size(f.size)],
    ["Bitrate de vídeo", f.video_bitrate ? `${(f.video_bitrate/1e6).toLocaleString(uiLanguage(), {minimumFractionDigits:2,maximumFractionDigits:2})} Mbps` : "No disponible"]];
  if (d.codec) {
    const hdr = d.hdr10plus ? (d.hdr === "Dolby Vision" ? "Dolby Vision + HDR10+" : "HDR10+") : d.hdr;
    const video = [d.codec.toUpperCase(), d.width && d.height ? `${d.width} × ${d.height}` : "",
      hdr, d.bit_depth ? `${d.bit_depth} bits` : "", d.fps ? `${Number(d.fps.toFixed(3))} FPS` : ""].filter(Boolean).join(" · ");
    facts.push(["Vídeo", video]);
  }
  if (d.duration > 0) facts.push(["Duración", previewClock(d.duration)]);
  if (d.audio) facts.push(["Audio", fileTrackText(d.audio,true)]);
  if (d.subtitle) facts.push(["Subtítulos", fileTrackText(d.subtitle)]);
  if (f.rule_name) facts.push(["Regla actual", f.rule_name]);
  if (f.rule_name || !f.excluded) facts.push(["Operación", ({convert:"Convertir vídeo", recompress:"Recomprimir vídeo", copy:"Conservar vídeo"})[f.operation] || "Convertir vídeo"]);
  if (f.result) {
    facts.push(["Última salida", `${size(f.result.output_size)} · ${f.completed_count} ${f.completed_count === 1 ? "resultado" : "resultados"}`]);
    if (f.result.output_size > 0 && f.size > f.result.output_size)
      facts.push(["Ahorro", `${size(f.size-f.result.output_size)} · ${((f.size-f.result.output_size)*100/f.size).toFixed(1)} %`]);
    if (f.result.finished) facts.push(["Última conversión", new Date(f.result.finished*1000).toLocaleString(uiLanguage())]);
  }
  if (f.reason) facts.push(["Condición", f.manual_repeat ? "Reprocesamiento manual disponible · Ya cumple el perfil" : f.reason]);
  if ((fileIncident(f) || fileSkipped(f)) && f.job?.detail) facts.push(["Último intento", f.job.detail]);
  $("file-detail-facts").innerHTML = facts.map(([key,value]) => `<dt>${esc(key)}</dt><dd>${esc(value)}</dd>`).join("");
  $("file-detail-process").textContent = fileAction(f);
  $("file-detail-process").disabled = !fileCanProcess(f) || Boolean(fileDialogAction);
  $("file-detail-result").hidden = !f.result;
  $("file-detail-result").disabled = Boolean(fileDialogAction);
  $("file-detail-result").textContent = fileDialogAction === "result" ? "Abriendo…" : "Ver resultado";
  $("file-detail-preview").disabled = !fileCanPreview(f) || Boolean(fileDialogAction);
  $("file-detail-preview").textContent = fileDialogAction === "preview" ? "Preparando…" : "Probar ajustes";
}
function isDialogBackdrop(dialog, event) {
  if (event.target !== dialog) return false;
  const bounds = dialog.getBoundingClientRect();
  return event.clientX < bounds.left || event.clientX > bounds.right ||
    event.clientY < bounds.top || event.clientY > bounds.bottom;
}
for (const dialog of document.querySelectorAll("dialog:not(#login-dialog)")) {
  let pressedBackdrop = false;
  dialog.addEventListener("pointerdown", (event) => {
    pressedBackdrop = event.button === 0 && isDialogBackdrop(dialog, event);
  });
  dialog.addEventListener("pointercancel", () => { pressedBackdrop = false; });
  dialog.addEventListener("click", (event) => {
    const dismiss = pressedBackdrop && isDialogBackdrop(dialog, event);
    pressedBackdrop = false;
    if (dismiss && dialog.open) dialog.close();
  });
  dialog.addEventListener("close", () => {
    pressedBackdrop = false;
    for (const video of dialog.querySelectorAll("video")) video.pause();
  });
}
function presentModal(dialogId, headingId, sourceDialog = null) {
  const dialog = $(dialogId);
  if (!dialog.open) {
    dialog.showModal();
    $(headingId).focus({preventScroll:true});
    dialog.scrollTop = 0;
  }
  if (sourceDialog?.open && sourceDialog !== dialog) {
    sourceDialog.close();
    $(headingId).focus({preventScroll:true});
    dialog.scrollTop = 0;
  }
}
function openFileDetail(path, sourceDialog = null) {
  const file = files.find(f => f.path === path);
  if (!file) return;
  if (file.iso) return openIso(file, sourceDialog);
  fileDetailRevision++;
  selectedFilePath = path;
  renderFileDetail(file);
  presentModal("file-detail-dialog", "file-detail-title", sourceDialog);
}
let isoSelection = null;
let isoRevision = 0;
function isoTrackSummary(tracks) {
  const languages = new Map();
  for (const track of tracks) {
    const name = trackLanguages.find(([code]) => code === track.language)?.[1] ||
      ({dan:"Danés", fin:"Finés", nor:"Noruego", swe:"Sueco", und:"Sin idioma"})[track.language] || track.language;
    languages.set(name, (languages.get(name) || 0) + 1);
  }
  const names = [...languages].map(([name, count]) => count === 1 ? translate(name) : `${translate(name)} ×${count}`);
  const codecs = new Set(tracks.map(track => track.codec === "hdmv_pgs_subtitle" ? "PGS" : track.codec.toUpperCase()));
  return [names.join(", "), [...codecs].join(" / ")].join(" · ");
}
function isoTitleMarkup(title, preferred) {
  const video = [title.width && title.height ? `${title.width} × ${title.height}` : "",
    title.codec.toUpperCase(), previewClock(title.duration), `${title.chapters.length} capítulos`,
    `≈ ${size(title.size)}`].filter(Boolean).join(" · ");
  return `<label class="iso-title-row">
    <input type="checkbox" value="${title.playlist}" ${preferred ? "checked" : ""} />
    <span><b>Título ${String(title.playlist).padStart(5, "0")}</b>
      <span class="iso-video">${esc(video)}</span>
      ${title.convertible === false ? `<small>${esc(title.reason || "Códec desactivado para ISO")}</small>` : ""}
      ${title.audio.length ? `<small>Audio (${title.audio.length}) · ${esc(isoTrackSummary(title.audio))}</small>` : ""}
      ${title.subtitle.length ? `<small>Subtítulos (${title.subtitle.length}) · ${esc(isoTrackSummary(title.subtitle))}</small>` : ""}
    </span>
  </label>`;
}
function syncIsoSelection() {
  if (!isoSelection) return;
  const selected = [...$("iso-titles").querySelectorAll("input:checked")];
  const count = selected.length;
  const unusable = selected.map(box => isoSelection.titles.find(t => t.playlist === Number(box.value))).filter(title => title?.convertible === false);
  const blocked = unusable.length > 0;
  $("iso-status").textContent = `${count} de ${isoSelection.titles.length} títulos seleccionados`;
  if (unusable.some(title => !title.reason || title.reason === "Omitido: códec desactivado para ISO")) $("iso-status").textContent += " · Revisa los códecs de entrada del perfil";
  $("iso-convert").disabled = !count || blocked || !state?.gpu?.ready || !isoSelection.canConvert;
}
async function openIso(file, sourceDialog = null) {
  const revision = ++isoRevision;
  isoSelection = null;
  $("iso-path").textContent = file.path;
  $("iso-status").textContent = "Leyendo las listas de reproducción…";
  $("iso-choices").hidden = true;
  presentModal("iso-dialog", "iso-title", sourceDialog);
  try {
    if (!file.stable) throw Error("Espera a que termine de escribirse la ISO.");
    const disc = await api(`/iso?path=${encodeURIComponent(file.path)}`);
    if (revision !== isoRevision || !$("iso-dialog").open) return;
    isoSelection = {...disc, canConvert:file.iso_convert};
    $("iso-convert").title = file.iso_convert ? "" : "Activa ISO en el perfil de conversión";
    const suggested = disc.titles.filter(t => t.suggested);
    $("iso-titles").innerHTML = disc.titles.map(t => isoTitleMarkup(t, t.suggested)).join("");
    $("iso-main").hidden = $("iso-all").hidden = disc.titles.length === 1;
    $("iso-main").textContent = suggested.length > 1 ? "Títulos sugeridos" : "Título principal";
    $("iso-all").textContent = `Mostrar los ${disc.titles.length} títulos`;
    $("iso-all").disabled = false;
    $("iso-titles").querySelectorAll("label").forEach((row, i) => { row.hidden = !disc.titles[i].suggested; });
    $("iso-choices").hidden = false;
    syncIsoSelection();
  } catch (e) {
    if (revision === isoRevision) $("iso-status").textContent = e.message;
  }
}
function selectIsoTitles(all) {
  if (!isoSelection) return;
  const rows = $("iso-titles").querySelectorAll("label");
  rows.forEach((row, i) => {
    const suggested = isoSelection.titles[i].suggested;
    row.hidden = !all && !suggested;
    if (!all) row.querySelector("input").checked = suggested;
  });
  $("iso-all").disabled = all;
  syncIsoSelection();
}
async function queueIso(action) {
  const disc = isoSelection;
  if (!disc || fileRequests.has(disc.path)) return;
  const playlists = [...$("iso-titles").querySelectorAll("input:checked")].map(box => Number(box.value));
  if (!playlists.length) return;
  fileRequests.add(disc.path);
  $("iso-choices").hidden = true;
  $("iso-status").textContent = "Añadiendo títulos a la cola…";
  try {
    const result = await api("/iso", "POST", {path:disc.path, fingerprint:disc.fingerprint, playlists, action});
    if (isoSelection === disc) $("iso-dialog").close();
    toast(result.ids.length === 1 ? "Título añadido a la cola" : `${result.ids.length} títulos añadidos a la cola`);
    await refresh();
  } catch (e) {
    if (isoSelection === disc) {
      $("iso-choices").hidden = false;
      $("iso-status").textContent = e.message;
    }
  } finally {
    fileRequests.delete(disc.path);
    renderFiles();
  }
}
$("iso-titles").onchange = syncIsoSelection;
$("iso-main").onclick = () => selectIsoTitles(false);
$("iso-all").onclick = () => selectIsoTitles(true);
$("iso-convert").onclick = () => queueIso("convert");
$("close-iso").onclick = () => $("iso-dialog").close();
$("iso-dialog").addEventListener("close", () => { isoRevision++; isoSelection = null; });
function renderOpenFileDetail() {
  if (!$("file-detail-dialog").open) return;
  const file = files.find(f => f.path === selectedFilePath);
  if (file) renderFileDetail(file);
  else $("file-detail-dialog").close();
}
async function processFile(path) {
  const file = files.find(f => f.path === path);
  if (!file || !fileCanProcess(file)) return;
  if (file.iso && !file.iso_convert) return openIso(file);
  const repeated = file.completed_count > 0;
  fileRequests.add(path);
  renderFiles();
  try {
    if (file.iso) {
      const result = await api("/iso", "POST", {path, fingerprint:file.source_fingerprint, action:"convert"});
      file.job = {id:result.ids[0],state:"queued",progress:0,created:Date.now()/1000};
      toast(result.ids.length === 1 ? "Título añadido a la cola" : `${result.ids.length} títulos añadidos a la cola`);
      await refresh();
      return;
    }
    const result = await api("/jobs", "POST", {path, sample:false});
    if (result.id) {
      file.job = {id:result.id,state:"queued",progress:0,created:Date.now()/1000};
      toast(repeated ? "Archivo añadido a la cola con el perfil actual" : "Archivo añadido a la cola");
    } else toast("El archivo ya está registrado en el historial");
    await refresh();
  } catch (e) { toast(e.message, true); }
  finally {
    fileRequests.delete(path);
    renderFiles();
    if (filesUpdatedAt && !filesError && !filesLoading) renderFilesSummary();
  }
}
function renderFiles() {
  const q = $("file-search").value.toLowerCase(), filter = $("file-filter").value || "all";
  const selection = files.filter(f => f.path.toLowerCase().includes(q) && (
    filter === "all" ||
    filter === "pending" && !f.completed_count && fileCanProcess(f) && !fileIncident(f) && !fileSkipped(f) ||
    filter === "processed" && f.completed_count > 0 ||
    filter === "active" && fileActive(f) ||
    filter === "errors" && fileIncident(f) ||
    filter === "excluded" && (fileSkipped(f) || f.excluded && !f.manual_repeat)
  ));
  $("files-list").innerHTML = selection.length
    ? selection.map(fileRow).join("")
    : filesLoading
      ? empty("Analizando archivos", "Los vídeos aparecerán a medida que se comprueben.")
      : filesError && !files.length
        ? empty("No se pudo cargar la carpeta", filesError)
        : empty(
            q || filter !== "all" ? "Sin coincidencias" : "No hay vídeos en la carpeta de entrada",
            q || filter !== "all" ? "Prueba con otro nombre o estado." : "Añade vídeos a la carpeta del servidor y pulsa Actualizar.",
          );
  renderOpenFileDetail();
}
document
  .querySelectorAll("[data-view]")
  .forEach((b) => (b.onclick = () => show(b.dataset.view)));
$("refresh-files").onclick = () => loadFiles();
$("file-search").oninput = renderFiles;
$("file-filter").onchange = renderFiles;
document.querySelectorAll("[data-filter]").forEach(
  (b) =>
    (b.onclick = () => {
      filter = b.dataset.filter;
      document
        .querySelectorAll("[data-filter]")
        .forEach((t) => t.classList.toggle("active", t === b));
      loadJobsPage(1);
    }),
);
$("jobs-previous").onclick = () => {
  const page = jobPages[filter];
  if (page && page.page > 1 && !jobsLoading) loadJobsPage(page.page - 1);
};
$("jobs-next").onclick = () => {
  const page = jobPages[filter];
  if (page && page.page < page.pages && !jobsLoading) loadJobsPage(page.page + 1);
};
$("queue-pause").onclick = () => busy($("queue-pause"), async () => {
  await api(state.queue?.paused ? "/queue/resume" : "/queue/pause", "POST");
  await refresh();
});
$("queue-cancel").onclick = () => busy($("queue-cancel"), async () => {
  const queued = state.job_counts?.queued || 0;
  if (!window.confirm(translate(queued === 1
    ? "¿Cancelar el vídeo que está en cola? Los que se están convirtiendo continúan. Podrás volver a ponerlo en cola desde Incidencias."
    : `¿Cancelar los ${queued} vídeos que están en cola? Los que se están convirtiendo continúan. Podrás volver a ponerlos en cola desde Incidencias.`))) return;
  const {cancelled} = await api("/queue/cancel", "POST");
  toast(cancelled === 1 ? "1 vídeo retirado de la cola" : `${cancelled} vídeos retirados de la cola`);
  await refresh();
});
$("queue-retry").onclick = () => busy($("queue-retry"), async () => {
  const {retried} = await api("/queue/retry", "POST");
  toast(!retried ? "Ningún vídeo se puede reintentar" : retried === 1 ? "1 vídeo vuelve a la cola" : `${retried} vídeos vuelven a la cola`);
  await refresh();
});
$("queue-restore").onclick = () => busy($("queue-restore"), async () => {
  const {restored} = await api("/queue/restore", "POST");
  toast(!restored ? "Ningún vídeo cancelado puede volver a la cola" : restored === 1 ? "1 vídeo vuelve a la cola" : `${restored} vídeos vuelven a la cola`);
  await refresh();
});
// The first inventory event carries the number of files, before any is analysed.
async function countInputFiles() {
  const controller = new AbortController();
  try {
    const response = await api("/files/stream", "GET", undefined, {raw: true, signal: controller.signal});
    const reader = response.body.getReader(), decoder = new TextDecoder();
    let text = "";
    while (!text.includes("\n")) {
      const {value, done} = await reader.read();
      if (done) break;
      text += decoder.decode(value, {stream: true});
    }
    return JSON.parse(text.split("\n", 1)[0]).total;
  } finally { controller.abort(); }
}
function renderScanProfiles() {
  const routing = savedRouting(), rules = routing.rules.filter(rule => rule.enabled);
  const row = (name, settings) => {
    const summary = ruleSummary(settings);
    return `<li>${name}<small>${esc(summary.conditions)}</small><span>${esc(summary.action)}</span></li>`;
  };
  const list = rules.map(rule => row(`<b data-i18n-ignore>${esc(rule.name)}</b>`, rule.settings));
  if (routing.fallback === "default") list.push(row("<b>Perfil predeterminado</b>", state.settings));
  $("scan-profiles").innerHTML = list.join("");
  $("scan-profile-title").hidden = !list.length;
  $("scan-fallback").textContent = !list.length ? "No hay reglas activas. No se añadirá ningún vídeo."
    : routing.fallback === "skip" ? "Los vídeos que no coincidan con ninguna regla se omiten." : "";
  return list.length > 0;
}
let scanRequest = 0;
$("scan").onclick = async () => {
  if (!state) return;
  const request = ++scanRequest, total = $("scan-total"), start = $("scan-start");
  const usable = renderScanProfiles();
  $("scan-path").textContent = state.paths.input;
  total.textContent = "Contando los archivos…";
  start.disabled = true;
  presentModal("scan-dialog", "scan-title");
  let count = null;
  try { count = await countInputFiles(); } catch { /* The scan reports the reason. */ }
  if (request !== scanRequest) return;
  total.textContent = count === null ? "No se pudo contar los archivos de la carpeta."
    : count === 1 ? "Se examinará 1 archivo." : `Se examinarán ${count} archivos.`;
  start.disabled = !usable || count === 0;
};
$("close-scan").onclick = $("scan-cancel").onclick = () => $("scan-dialog").close();
$("scan-dialog").addEventListener("close", () => { scanRequest++; });
$("scan-start").onclick = () => {
  $("scan-dialog").close();
  return busy($("scan"), async () => {
    const r = await api("/scan", "POST");
    filesLoadAttempted = false;
    filesCacheChecked = true;
    try { sessionStorage.removeItem(filesCacheKey); } catch {}
    toast(
      `${r.added} añadidos · ${r.skipped || 0} excluidos · ${r.errors.length} incidencias`,
    );
    await refresh();
  });
};
let gpuCheckInFlight = false;
let gpuCheckTimer = null;
let gpuCheckGeneration = 0;
function renderGPUCheck(check) {
  const steps = check.steps || [],
    running = steps.find((step) => step.state === "running"),
    total = check.total,
    completed = check.completed || 0,
    progress = $("gpu-check-progress");
  const status =
    check.state === "completed"
      ? check.ready
        ? `Comprobación finalizada · ${check.device_count} GPU operativa${check.device_count === 1 ? "" : "s"}`
        : "Comprobación finalizada · Sin GPU operativa"
      : check.state === "failed"
        ? "Comprobación interrumpida"
        : check.state === "idle"
          ? "Todavía no hay resultados"
          : check.state === "starting"
            ? "Preparando comprobación…"
            : "Comprobación en curso";
  $("gpu-check-status").textContent = status;
  $("gpu-check-count").textContent = total
    ? `${completed} / ${total} pasos`
    : "";
  if (total) {
    progress.max = total;
    progress.value = completed;
  } else if (check.state === "running" || check.state === "starting")
    progress.removeAttribute("value");
  else {
    progress.max = 1;
    progress.value = 0;
  }
  progress.hidden =
    check.state === "idle" || (check.state === "failed" && !total);
  $("gpu-check-current").textContent =
    check.error ||
    (running
      ? [running.device, running.backend, running.label]
          .filter(Boolean)
          .join(" · ")
      : check.state === "completed"
        ? "Las funciones verificadas se han actualizado en el perfil de conversión."
        : "");
  const groups = new Map();
  for (const step of steps) {
    const group = [step.device, step.backend, step.gpu_id]
      .filter(Boolean)
      .join(" · ");
    if (!groups.has(group)) groups.set(group, []);
    groups.get(group).push(step);
  }
  const markup = [...groups]
    .map(
      ([group, entries]) =>
        `<section class="gpu-check-group"><h3>${esc(group)}</h3>${entries.map((step) => `<div class="gpu-check-row"><span>${esc(step.label)}</span><strong class="feature-${esc(step.state)}">${esc(step.state === "running" ? "Comprobando…" : gpuStatusNames[step.state] || "Sin validar")}</strong>${step.reason ? `<small>${esc(step.reason)}</small>` : ""}</div>`).join("")}</section>`,
    )
    .join("");
  updateMarkup($("gpu-check-results"), markup);
}
function showGPUCheck() {
  if (!$("gpu-check-dialog").open) $("gpu-check-dialog").showModal();
}
function stopGPUCheckPolling() {
  clearInterval(gpuCheckTimer);
  gpuCheckGeneration++;
}
function finishGPUCheck() {
  stopGPUCheckPolling();
  gpuCheckInFlight = false;
  $("recheck-label").textContent = "Comprobar GPU";
}
function watchGPUCheck(previousId, onComplete) {
  stopGPUCheckPolling();
  const generation = gpuCheckGeneration;
  let pending = false;
  gpuCheckTimer = setInterval(async () => {
    if (pending) return;
    pending = true;
    try {
      const check = await api("/gpu/check");
      if (generation !== gpuCheckGeneration || check.id === previousId) return;
      renderGPUCheck(check);
      if (check.state === "completed" || check.state === "failed") {
        stopGPUCheckPolling();
        if (onComplete) onComplete();
      }
    } catch {
      /* The request will report a failure if the server is unreachable. */
    } finally {
      pending = false;
    }
  }, 650);
}
async function openGPUCheck(start) {
  showGPUCheck();
  if (gpuCheckInFlight) return;
  renderGPUCheck({ state: "starting" });
  gpuCheckInFlight = true;
  let watching = false;
  try {
    const previous = await api("/gpu/check");
    if (previous.state === "running") {
      $("recheck-label").textContent = "Comprobando GPU…";
      renderGPUCheck(previous);
      watchGPUCheck(null, () => {
        finishGPUCheck();
        refresh();
      });
      watching = true;
      return;
    }
    if (!start) {
      renderGPUCheck(previous);
      return;
    }
    $("recheck-label").textContent = "Comprobando GPU…";
    watchGPUCheck(previous.id, null);
    await api("/gpu/recheck", "POST");
    stopGPUCheckPolling();
    renderGPUCheck(await api("/gpu/check"));
    await refresh();
  } catch (e) {
    stopGPUCheckPolling();
    renderGPUCheck({ state: "failed", error: e.message });
  } finally {
    if (!watching) finishGPUCheck();
  }
}
$("recheck").onclick = () => openGPUCheck(true);
$("gpu-probe-time").onclick = () => openGPUCheck(false);
$("close-gpu-check").onclick = () => $("gpu-check-dialog").close();
let calibrationSubmitting = false;
function renderCalibration(snapshot) {
  const report = snapshot.calibration || {state:"idle",devices:[],results:[]};
  const cards = snapshot.gpu?.backends || [];
  const available = new Set(cards.map(physicalId).filter(id => !gpuDisabled(id)));
  const rows = report.devices?.length ? report.devices : cards.map(e=>({
    gpu_id:physicalId(e),name:e.name||physicalId(e),backend:e.id,anchors:e.quality_calibration||[],at:e.calibrated_at
  }));
  const devices = new Map();
  for (const row of rows) {
    if (!devices.has(row.gpu_id)) devices.set(row.gpu_id, []);
    devices.get(row.gpu_id).push(row);
  }
  const running=report.state==="running";
  const blocked=running || calibrationSubmitting || !snapshot.gpu?.ready || snapshot.perceptual_available===false ||
    Boolean(snapshot.job_counts?.running || snapshot.jobs?.some(j=>j.state==="running"));
  const all=$("calibrate-gpu");
  all.hidden=available.size<2;
  all.disabled=blocked;
  all.textContent="Calibrar todas";
  $("cancel-calibration").hidden=!running;
  $("calibration-status").textContent=report.current || (available.size?"":"No hay GPU disponible.");
  const progress=$("calibration-progress");
  progress.hidden=!running;
  if (report.total) { progress.max=report.total;progress.value=report.completed||0; }
  else if (running) progress.removeAttribute?.("value");
  const deviceMarkup=[...devices].map(([id,engines])=>
    `<article class="calibration-device">
      <header><strong>${esc(gpuLabel(id, engines[0].name))}</strong><button type="button" class="button secondary" data-calibrate-device="${esc(id)}" aria-label="Calibrar ${esc(gpuLabel(id, engines[0].name))}" ${blocked||!available.has(id)?"disabled":""}>Calibrar</button></header>
      ${engines.map(d=>`<div class="calibration-engine"><span>${esc(d.backend.toUpperCase())}</span><small>${d.at?`Calibrada · ${new Date(d.at*1000).toLocaleString(uiLanguage())} · ${(d.anchors||[]).length} referencias`:"Perfil base disponible"}</small></div>`).join("")}
    </article>`).join("");
  updateMarkup($("calibration-devices"), deviceMarkup);
  const results=report.results?.length?report.results:rows.flatMap(d=>(d.anchors||[]).map(a=>({
    ...a,device:d.name,backend:d.backend,label:[a.source_range,a.resolution?.toUpperCase(),a.codec?.toUpperCase()].filter(Boolean).join(" · ")
  })));
  $("calibration-details").hidden=!results.length;
  const groupedResults = new Map();
  for (const result of results) {
    const name = result.device+" · "+result.backend.toUpperCase();
    if (!groupedResults.has(name)) groupedResults.set(name, []);
    groupedResults.get(name).push(result);
  }
  const resultMarkup=[...groupedResults].map(([name,items])=>
    `<section class="calibration-result-group"><strong>${esc(name)}</strong>${items.map(r=>{
      const values=Object.entries(r.values||{}).map(([m,v])=>({quality:"Calidad",balanced:"Estándar",compression:"Compresión"})[m]+" "+v).join(" · ");
      const estimated=Object.entries(r.estimated_values||{}).map(([m,v])=>({quality:"Calidad",balanced:"Estándar",compression:"Compresión"})[m]+" "+v);
      const savings=(r.trials||[]).find(t=>t.value===r.values?.balanced);
      return `<div class="calibration-result"><b>${esc(r.label)}</b><small>${esc(values||r.error||"Sin ajuste medido que alcance el objetivo")}${savings?` · ${savings.saving>=0?"ahorro":"aumento"} ${esc(comparisonNumber(Math.abs(savings.saving),1))}% · pérdida VMAF ${esc(comparisonNumber(savings.loss,2))}`:""}${estimated.length?` · ${esc(estimated.join(", "))}: estimación conservadora`:""}</small></div>`;
    }).join("")}</section>`).join("");
  updateMarkup($("calibration-results"), resultMarkup);
}
async function startGPUCalibration(button,gpu) {
  if (calibrationSubmitting) return;
  await busy(button,async()=>{
    calibrationSubmitting=true;
    renderCalibration(state);
    try {
      await api("/gpu/calibrate","POST",{gpu});
      await refresh();
    } finally {
      calibrationSubmitting=false;
    }
  });
  if (state) renderCalibration(state);
}
$("calibrate-gpu").onclick=()=>startGPUCalibration($("calibrate-gpu"),"auto");
$("calibration-devices").onclick=e=>{
  const button=e.target.closest("[data-calibrate-device]");
  if (button) startGPUCalibration(button,button.dataset.calibrateDevice);
};
$("cancel-calibration").onclick=()=>busy($("cancel-calibration"),async()=>{
  await api("/gpu/calibration/cancel","POST");
  await refresh();
});

function renderScanStatus(automatic, scan = {}) {
  const toggle = $("auto-toggle");
  if (!toggle.disabled) toggle.checked = automatic;
  $("auto-status").textContent = scan.running ? "Escaneando…" : automatic ? "Vigilancia activa" : "Escaneo manual";
  $("scan-interval").textContent = automatic ? "Cada 30 s" : "A petición";
  const result = $("scan-result");
  result.hidden = !scan.finished || scan.running;
  if (!result.hidden) {
    const time = new Date(scan.finished * 1000).toLocaleTimeString(uiLanguage(), {hour:"2-digit", minute:"2-digit"});
    result.textContent = scan.error || `Último escaneo · ${time} · ${scan.added} añadidos · ${scan.skipped} excluidos`;
  }
  $("scan-issues").hidden = !scan.errors || scan.running;
  if (scan.errors && !scan.running) {
    $("scan-issues-count").textContent = `${scan.errors} ${scan.errors === 1 ? "incidencia" : "incidencias"}`;
    const list = (scan.issues || []).map(issue => `<li>${esc(issue)}</li>`).join("");
    updateMarkup($("scan-issues-list"), list);
  }
}
$("auto-toggle").onchange = async () => {
  const value = $("auto-toggle").checked;
  $("auto-toggle").disabled = true;
  try {
    const result = await api("/automatic", "PUT", {automatic: value});
    state.settings.automatic = result.automatic;
    await refresh();
    toast(
      value
        ? "Modo automático activado"
        : "Modo automático desactivado. Los trabajos en cola continúan.",
    );
  } catch (e) {
    $("auto-toggle").checked = !value;
    toast(e.message, true);
  } finally {
    $("auto-toggle").disabled = false;
    renderScanStatus(state.settings.automatic, state.scan);
  }
};
let profileQualityBeforePerceptual = null;
function loadProfileForm(s) {
  profileQualityBeforePerceptual = null;
  ["codec", "container", "color", "quality", "resolution"].forEach(k => ($(k).value = s[k]));
  ["denoise", "deinterlace"].forEach(k => ($(k).checked = s[k]));
  for (const key of [...advancedSelects, ...imageFields]) $(key).value = s[key] ?? advancedDefaults[key];
  initInputRules(s);
  initTrackRules(s);
  $("operation").value = s.operation || "convert";
  for (const [key, fallback] of Object.entries({bitrate_reduction:30,target_mbps:10,target_gb:10}))
    $(key).value = s[key] ?? fallback;
  $("quality_mode").value = qualityChoice(s);
  $("limit_mode").value = profileLimit(s);
  chosenGpus = new Set(profileGpus(s));
  $("gpu_mode").value = chosenGpus.size ? "choose" : "auto";
  renderGpuChoices();
  $("scale_mode").value = s.scale_mode || "auto";
  $("bit_depth").value = s.bit_depth || "auto";
  $("skip_compliant").checked = s.skip_compliant || false;
  $("quality-value").value = s.quality;
  $("perceptual").checked = Boolean(s.perceptual);
  loadViewingSettings(s);
  syncQuality(); syncColor(); syncAdvanced(); syncCapabilities();
  profileDirty = false;
  $("profile-dirty").textContent = "Aplica a los próximos trabajos y reintentos.";
}
function conversionSettings() {
  const perceptual = operationMode() !== "copy" && Boolean($("perceptual").checked && !$("perceptual").disabled);
  const gpus = formGpus();
  return {
    ...state.settings, operation: operationMode(), gpus, gpu: gpus.length === 1 ? gpus[0] : "auto",
    ...Object.fromEntries(["bitrate_reduction","target_mbps","target_gb"].map(key=>[key,Number($(key).value)])),
    min_video_mbps: 0, min_saving_percent: 0,
    codec: $("codec").value, container: $("container").value, color: $("color").value,
    quality: Number($("quality").value), quality_mode: perceptual ? "disabled" : $("quality_mode").value, limit_mode: perceptual || operationMode() === "copy" ? "none" : $("limit_mode").value,
    perceptual, perceptual_trial: false,
    viewing_display: $("viewing_display").value || "uhd_living",
    screen_resolution: $("screen_resolution").value || "2160",
    screen_inches: Number($("screen_inches").value || 65),
    viewing_distance: Number($("viewing_distance").value || 3),
    bit_depth: $("bit_depth").value, skip_compliant: $("skip_compliant").checked,
    ...inputRuleValues(), ...trackRuleValues(), resolution: operationMode() === "convert" ? $("resolution").value : "original",
    scale_mode: $("scale_mode").value || "auto", ...advancedValues(),
  };
}
function savedRouting() {
  return state?.routing || {rules: [], fallback: "default"};
}
function routingProfiles(snapshot) {
  const routing = snapshot?.routing;
  const profiles = (routing?.rules || []).filter(r => r.enabled).map(r => r.settings);
  if (!routing || routing.fallback === "default") profiles.push(snapshot.settings);
  return profiles;
}
function ruleSummary(s) {
  const conditions = Object.entries(inputOptions).map(([key, options]) => {
    const selected = s[key] || options.map(o => o[0]);
    if (key === "input_extensions" && options.every(([value]) => value === ".iso" || selected.includes(value))) {
      return selected.includes(".iso") ? "Todos los formatos · ISO incluida" : "Todos los formatos de vídeo";
    }
    return selected.length === options.length ? "" : options.filter(o => selected.includes(o[0])).map(o => translate(o[1])).join(", ");
  }).filter(Boolean);
  for (const [mode, field, fallback, unit] of inputThresholds) {
    const value = s[mode] || "any";
    if (value !== "any") conditions.push(`${value === "above" ? ">" : "≤"} ${s[field] ?? fallback} ${unit}`);
  }
  const conditionText = conditions.join(" · ") || "Cualquier vídeo";
  let action = s.operation === "copy" ? "Conservar vídeo" : s.operation === "recompress" ? "Recomprimir · Rango original" : `Convertir a ${s.codec.toUpperCase()} · ${outputLabel(s)}`;
  const gpus = profileGpus(s).map(id => gpuLabel(id)).join(", ");
  if (s.operation !== "copy") action += " · " + (s.perceptual ? "Perceptual" : qualityLabels[qualityChoice(s)] || "Manual") + (limitLabel(s) ? " · " + limitLabel(s) : "") + (gpus ? " · GPU: " + gpus : "");
  return {conditions: conditionText, action};
}
function renderRouting() {
  if (!state) return;
  const routing = savedRouting();
  const skipUnmatched = routing.fallback === "skip";
  $("profile-form").hidden = skipUnmatched && !editingRule;
  $("edit-default-profile").hidden = skipUnmatched;
  const markup = routing.rules.map((r, i) => {
    const summary = ruleSummary(r.settings), selected = editingRule?.id === r.id;
    return `<article class="conversion-rule ${selected ? "selected" : ""}"><div class="rule-priority">${i + 1}</div><div class="rule-summary"><div><b data-i18n-ignore>${esc(r.name)}</b> <span class="rule-status ${r.enabled ? "enabled" : ""}">${r.enabled ? "Activa" : "Desactivada"}</span></div><small>${esc(summary.conditions)}</small><span>${esc(summary.action)}</span></div><div class="rule-actions"><button type="button" class="button secondary" data-rule-action="edit" data-id="${esc(r.id)}">Editar</button><button type="button" class="button secondary rule-arrow" aria-label="Subir ${esc(r.name)}" data-rule-action="up" data-id="${esc(r.id)}" ${i === 0 ? "disabled" : ""}>↑</button><button type="button" class="button secondary rule-arrow" aria-label="Bajar ${esc(r.name)}" data-rule-action="down" data-id="${esc(r.id)}" ${i === routing.rules.length - 1 ? "disabled" : ""}>↓</button><button type="button" class="text-button" data-rule-action="toggle" data-id="${esc(r.id)}">${r.enabled ? "Desactivar" : "Activar"}</button><button type="button" class="text-button" data-rule-action="delete" data-id="${esc(r.id)}">Eliminar</button></div></article>`;
  }).join("") || (skipUnmatched
    ? '<p class="rule-empty">Todavía no hay reglas personalizadas. Crea una regla para procesar archivos.</p>'
    : '<p class="rule-empty">Todavía no hay reglas personalizadas. Puedes crear una a partir del perfil predeterminado.</p>');
  updateMarkup($("conversion-rules-list"), markup);
  $("rule-fallback").value = routing.fallback;
}
function selectProfile(rule, isNew = false, force = false) {
  if (!state || (!force && profileDirty && !window.confirm(translate("Hay cambios sin guardar. ¿Descartar la edición?")))) return;
  editingRule = rule ? {id:rule.id, isNew} : null;
  $("rule-editor-title").textContent = rule ? (isNew ? "Nueva regla" : `Editar regla · ${rule.name}`) : "Perfil predeterminado";
  $("rule-editor-help").textContent = rule ? "Define las condiciones y los ajustes que aplicará esta regla." : "Ajustes utilizados cuando ninguna regla coincide.";
  $("rule-editor-fields").hidden = !rule;
  $("discard-rule-edit").hidden = !rule;
  $("rule-name").value = rule?.name || "";
  $("rule-enabled").checked = rule?.enabled ?? true;
  $("save-profile-label").textContent = rule ? "Guardar regla" : "Guardar perfil";
  loadProfileForm(rule?.settings || state.settings);
  renderRouting();
  if (rule) $("rule-editor-title").scrollIntoView({block:"start", behavior:"smooth"});
  if (isNew) $("rule-name").focus({preventScroll:true});
}
async function saveRouting(routing) {
  if (routingSaving) throw Error("Espera a que termine el guardado de las reglas");
  routingSaving = true;
  try {
    const saved = await api("/rules", "PUT", routing);
    routingRevision++;
    state.routing = saved;
    renderRouting();
    return saved;
  } finally { routingSaving = false; }
}
$("new-rule").onclick = () => {
  if (!state) return;
  if (savedRouting().rules.length >= 50) return toast("Se permiten hasta 50 reglas", true);
  const id = "rule-" + Date.now().toString(36) + Math.random().toString(36).slice(2, 10);
  selectProfile({id, name:"", enabled:true, settings:state.settings}, true);
};
$("edit-default-profile").onclick = () => selectProfile(null);
$("discard-rule-edit").onclick = () => selectProfile(null);
$("rule-fallback").onchange = async () => {
  const next = $("rule-fallback").value;
  const discardDefault = next === "skip" && !editingRule && profileDirty;
  if (discardDefault && !window.confirm(translate("Hay cambios sin guardar en el perfil predeterminado. ¿Descartarlos?"))) {
    renderRouting();
    return;
  }
  try {
    await saveRouting({...savedRouting(), fallback:next});
    if (discardDefault && !editingRule) selectProfile(null, false, true);
    toast("Comportamiento predeterminado guardado");
  } catch (e) { renderRouting(); toast(e.message, true); }
};
$("conversion-rules-list").onclick = (e) => {
  const button = e.target.closest("[data-rule-action]");
  if (!button) return;
  const routing = savedRouting(), rules = [...routing.rules], i = rules.findIndex(r => r.id === button.dataset.id);
  if (i < 0) return;
  const rule = rules[i], action = button.dataset.ruleAction;
  if (action === "edit") { selectProfile(rule); return; }
  busy(button, async () => {
    if (action === "delete") {
      if (!window.confirm(translate(`¿Eliminar la regla «${rule.name}»?`))) return;
      rules.splice(i, 1);
    } else if (action === "toggle") rules[i] = {...rule, enabled:!rule.enabled};
    else {
      const j = i + (action === "up" ? -1 : 1);
      if (j < 0 || j >= rules.length) return;
      [rules[i], rules[j]] = [rules[j], rules[i]];
    }
    await saveRouting({...routing, rules});
    if (editingRule?.id === rule.id && action === "delete") selectProfile(null, false, true);
    else if (editingRule?.id === rule.id && action === "toggle") $("rule-enabled").checked = !rule.enabled;
    toast("Reglas actualizadas");
  });
};
$("profile-form").onsubmit = (e) => {
  e.preventDefault();
  if (!editingRule && savedRouting().fallback === "skip") return;
  busy(e.submitter, async () => {
    if (!state) throw Error("Espera a conectar con el servidor");
    validateProfileChoice();
    const settings = conversionSettings();
    if (editingRule) {
      const name = $("rule-name").value.trim();
      if (!name) throw Error("Introduce un nombre para la regla");
      if (![settings.input_extensions, settings.input_codecs, settings.input_ranges].every(x => x.length)) throw Error("Selecciona al menos un contenedor, un códec y un rango de entrada");
      const routing = savedRouting(), rules = [...routing.rules];
      const rule = {id:editingRule.id, name, enabled:$("rule-enabled").checked, settings};
      const i = rules.findIndex(r => r.id === rule.id);
      if (i < 0) rules.push(rule); else rules[i] = rule;
      const saved = await saveRouting({...routing, rules});
      selectProfile(saved.fallback === "skip" ? null : saved.rules.find(r => r.id === rule.id), false, true);
      toast("Regla guardada");
    } else {
      state.settings = await api("/settings", "PUT", settings);
      await refresh();
      profileDirty = false;
      $("profile-dirty").textContent = "Aplica a los próximos trabajos y reintentos.";
      toast("Perfil guardado");
    }
  });
};
$("profile-form").onclick = (event) => {
  const button = event.target.closest("[data-rule-select]");
  if (!button) return;
  for (const box of document.querySelectorAll(`[data-rule="${button.dataset.ruleSelect}"]`)) box.checked = button.value === "all";
  $("profile-form").oninput();
};
$("profile-form").oninput = (event) => {
  if (event?.target?.id === "quality_mode")
    activateDisabledQuality($("quality_mode"), $("perceptual"), $("limit_mode"));
  syncInputThresholds(); syncTrackRules();
  $("quality-value").value = $("quality").value;
  syncAdvanced(); syncQuality(); syncCapabilities();
  profileDirty = true;
  $("profile-dirty").textContent = "Tienes cambios sin guardar.";
};
for (const kind of ["audio", "subtitle"]) {
  $(`${kind}_mode`).onchange = () => {
    syncTrackRules(); profileDirty = true;
    $("profile-dirty").textContent = "Tienes cambios sin guardar.";
  };
}
$("reset-filters").onclick = () => {
  for (const [key, value] of Object.entries(advancedDefaults)) {
    if (typeof value === "boolean") $(key).checked = value;
    else $(key).value = value;
  }
  syncAdvanced(); profileDirty = true;
  $("profile-dirty").textContent = "Filtros restablecidos. Guarda el perfil para aplicar los cambios.";
};
$("gpu-selector").onclick = (e) => {
  const button = e.target.closest("[data-gpu-id]");
  if (button) {
    selectedGpuId = button.dataset.gpuId;
    renderGPU(state.gpu, state.settings);
  }
};
$("gpu-selector").onchange = async (e) => {
  const id = e.target.dataset.gpuEnabled;
  if (!id) return;
  const enabled = e.target.checked;
  e.target.disabled = true;
  try {
    state.disabled_gpus = (await api("/gpu/enabled", "PUT", {gpu_id: id, enabled})).disabled_gpus;
    toast(enabled ? "La GPU vuelve a recibir trabajos" : "GPU reservada. No recibirá trabajos nuevos");
    await refresh();
  } catch (error) {
    e.target.checked = !enabled;
    toast(error.message, true);
  } finally {
    e.target.disabled = false;
    // The card may have been drawn again with its new state.
    [...document.querySelectorAll("[data-gpu-enabled]")].find(box => box.dataset.gpuEnabled === id)?.focus({preventScroll:true});
  }
};
$("max_parallel").onchange = async () => {
  const select = $("max_parallel");
  select.disabled = true;
  try {
    state.settings = await api("/settings", "PUT", {...state.settings, max_parallel: Number(select.value)});
    toast("Ajustes guardados");
    await refresh();
  } catch (e) {
    toast(e.message, true);
  } finally {
    select.disabled = false;
    renderProcessingOptions(state.gpu, state.settings);
  }
};
$("profile-gpus").oninput = (e) => {
  const box = e.target;
  if (box.dataset.gpuChoice !== undefined) chosenGpus[box.checked ? "add" : "delete"](box.value);
  renderGpuChoices();
};
$("backend").onchange = () => syncCapabilities();
function updateMetadataHelp() {
  const automatic = $("metadata_mode").value === "automatic";
  $("metadata-mode-help").textContent = automatic
    ? "HWEncoderX organiza los vídeos identificados y guarda el NFO y las imágenes. Revisa las coincidencias dudosas en Procesados."
    : "Confirma la ficha en Procesados y elige cuándo exportar los metadatos u organizar el vídeo.";
}
$("metadata_mode").onchange = updateMetadataHelp;
$("settings-form").onsubmit = (e) => {
  e.preventDefault();
  busy(e.submitter, async () => {
    if (!state) throw Error("Espera a conectar con el servidor");
    if ($("ai-key").value || $("ai-model").value.trim() !== (state.ai?.model || "") ||
        $("ai-base").value.trim() !== (state.ai?.base || "https://api.openai.com/v1")) {
      await saveAI();
    }
    if ($("metadata").checked && !state.ai_configured) {
      $("ai-settings").open = true;
      throw Error("Configura el proveedor de IA para activar la ayuda");
    }
    const telegram = state.telegram || {};
    if ($("telegram-token").value || $("telegram-chat").value.trim() !== (telegram.chat_id || "") ||
        $("telegram-enabled").checked !== Boolean(telegram.enabled) ||
        ["completed", "incidents", "review"].some(key => $("telegram-" + key).checked !== (telegram[key] ?? true))) {
      await saveTelegram();
    }
    const settings = {
      ...state.settings,
      backend: $("backend").value,
      metadata: $("metadata").checked,
      metadata_mode: $("metadata_mode").value,
    };
    delete settings.metadata_output;
    state.settings = await api("/settings", "PUT", settings);
    await refresh();
    toast("Ajustes guardados");
  });
};
$("jobs").onclick = (e) => {
  if (e.target.closest("[data-reload-jobs]")) {
    loadJobsPage(jobPages[filter]?.page || 1);
    return;
  }
  if (e.target.closest("[data-open-files]")) {
    show("files");
    return;
  }
  const detailButton = e.target.closest("[data-job-detail]");
  if (detailButton) {
    const detail = $(detailButton.dataset.jobDetail);
    if (detail) {
      detail.hidden = !detail.hidden;
      detailButton.setAttribute("aria-expanded", String(!detail.hidden));
      detailButton.textContent = detail.hidden ? "Ver detalle" : "Ocultar detalle";
    }
    return;
  }
  const b = e.target.closest("[data-action]");
  if (b)
    busy(b, async () => {
      await api(`/jobs/${b.dataset.id}/${b.dataset.action}`, "POST");
      await refresh();
    });
  const item = e.target.closest("[data-open-library]");
  if (item)
    busy(item, async () => {
      const ident = item.dataset.openLibrary;
      const group = await api(`/library/${encodeURIComponent(ident)}`);
      if (currentView === "activity" && filter === "completed") openLibrary(ident, null, "process", group);
    });
};
$("jobs").addEventListener("error", (e) => {
  if (e.target.matches?.(".completed-artwork img")) e.target.remove();
}, true);
$("files-list").onclick = (e) => {
  const button = e.target.closest("[data-enqueue]");
  if (button) {
    processFile(button.dataset.enqueue);
    return;
  }
  const row = e.target.closest("[data-file-detail]");
  if (row) openFileDetail(row.dataset.fileDetail);
};
$("close-file-detail").onclick = () => $("file-detail-dialog").close();
$("file-detail-process").onclick = () => processFile(selectedFilePath);
$("file-detail-result").onclick = async () => {
  const file = files.find(f => f.path === selectedFilePath);
  if (!file?.result || fileDialogAction) return;
  const revision = fileDetailRevision;
  fileDialogAction = "result";
  $("file-detail-title").focus({preventScroll:true});
  renderOpenFileDetail();
  try {
    await loadLibrary();
    const result = libraryData.items.flatMap(item => [item, ...item.versions]).find(item => item.id === file.result.id);
    if (!result) throw Error("El resultado no está disponible en Procesados");
    if (!$("file-detail-dialog").open || revision !== fileDetailRevision) return;
    openLibrary(result.id, $("file-detail-dialog"));
  } catch (e) { toast(e.message, true); }
  finally { fileDialogAction = ""; renderOpenFileDetail(); }
};
async function openFileComparison() {
  const file = files.find(f => f.path === selectedFilePath);
  if (!file || !fileCanPreview(file) || fileDialogAction) return;
  const revision = fileDetailRevision;
  fileDialogAction = "preview";
  $("file-detail-title").focus({preventScroll:true});
  renderOpenFileDetail();
  try {
    await openPreview(file.path, $("file-detail-dialog"), () => revision === fileDetailRevision);
  } catch (e) {
    toast(e.message, true);
  } finally { fileDialogAction = ""; renderOpenFileDetail(); }
}
$("file-detail-preview").onclick = () => openFileComparison();
function resetSession() {
  state = null;
  try { sessionStorage.removeItem(filesCacheKey); } catch {}
  location.reload();
}

$("logout").onclick = () => busy($("logout"), async () => {
  await api("/logout", "POST");
  resetSession();
});

$("login-form").onsubmit = async (e) => {
  e.preventDefault();
  const button = e.currentTarget.querySelector("button");
  if (button.disabled) return;
  button.disabled = true;
  try {
    await api("/login", "POST", {
      name: $("login-name").value.trim(),
      password: $("login-password").value,
    });
    $("login-password").value = "";
    $("login-error").textContent = "";
    $("login-dialog").close();
    await refresh();
    if (!state && $("login-dialog").open)
      $("login-error").textContent = "El navegador no ha guardado la sesión. Entra por HTTPS o revisa HWENCODERX_SECURE_COOKIES.";
    if (currentView === "files" && !filesLoading && (filesNeedRefresh() || filesError)) loadFiles();
  } catch (e) {
    $("login-error").textContent = e.message;
  } finally {
    button.disabled = false;
  }
};
$("login-dialog").addEventListener("cancel", (e) => e.preventDefault());

function renderAdmins() {
  const rows = (state.admins || []).map(name => {
    const current = name === state.user;
    return `<div class="admin-row">
      <strong data-i18n-ignore>${esc(name)}</strong>
      ${current ? '<small>Sesión actual</small>' : ""}
      <div class="admin-actions">
        <button type="button" class="text-button" data-password="${esc(name)}">Cambiar contraseña</button>
        ${current ? "" : `<button type="button" class="text-button" data-remove="${esc(name)}">Eliminar</button>`}
      </div>
    </div>`;
  });
  updateMarkup($("admin-list"), rows.join(""));
}

function editAdmin(action, name = "") {
  const adding = action === "add", removing = action === "remove";
  const form = $("admin-form");
  form.reset();
  form.dataset.action = action;
  form.dataset.name = name;
  $("admin-title").textContent = adding ? "Añadir administrador" : removing ? "Eliminar administrador" : "Cambiar contraseña";
  $("admin-target").textContent = name;
  $("admin-name-field").hidden = !adding;
  $("admin-name").disabled = !adding;
  $("admin-password-fields").hidden = removing;
  $("admin-password").disabled = $("admin-confirm").disabled = removing;
  $("admin-notice").textContent = removing ? "Se eliminará esta cuenta y se cerrarán sus sesiones."
    : adding ? "" : "El cambio de contraseña cerrará todas las sesiones de esta cuenta.";
  $("admin-error").textContent = "";
  $("admin-submit").textContent = removing ? "Eliminar" : "Guardar";
  presentModal("admin-dialog", "admin-title");
  if (!removing) $(adding ? "admin-name" : "admin-password").focus();
}

$("add-admin").onclick = () => editAdmin("add");
$("admin-list").onclick = event => {
  const {password, remove} = event.target.dataset;
  if (password) editAdmin("password", password);
  if (remove) editAdmin("remove", remove);
};
$("close-admin").onclick = () => $("admin-dialog").close();
$("admin-dialog").addEventListener("close", () => $("admin-form").reset());
$("admin-form").onsubmit = async event => {
  event.preventDefault();
  const {action, name} = event.currentTarget.dataset;
  const button = $("admin-submit"), password = $("admin-password").value;
  if (button.disabled) return;
  if (action !== "remove" && password !== $("admin-confirm").value) {
    $("admin-error").textContent = "Las contraseñas no coinciden.";
    return;
  }
  button.disabled = true;
  try {
    let result;
    if (action === "add") {
      result = await api("/admins", "POST", {name: $("admin-name").value.trim(), password});
    } else if (action === "remove") {
      result = await api("/admins/" + encodeURIComponent(name), "DELETE");
    } else {
      result = await api("/admins/" + encodeURIComponent(name) + "/password", "POST", {password});
    }
    $("admin-dialog").close();
    if (result.signed_out) return resetSession();
    if (result.admins) state.admins = result.admins;
    renderAdmins();
    toast(action === "password" ? "Contraseña actualizada." : "Cambios guardados.");
  } catch (e) {
    $("admin-error").textContent = e.message;
  } finally {
    button.disabled = false;
  }
};
const qualityLabels = {
  balanced: "Automático · Estándar",
  quality: "Automático · Calidad",
  compression: "Automático · Compresión",
  manual: "Manual",
  disabled: "Desactivado",
  bitrate_percent: "Reducción de bitrate",
  bitrate_target: "Bitrate objetivo",
  size_target: "Tamaño objetivo",
  copy: "Copia directa",
};
const inputOptions = {
  input_extensions: [
    [".mkv", "MKV"],
    [".mp4", "MP4"],
    [".m4v", "M4V"],
    [".mov", "MOV"],
    [".avi", "AVI"],
    [".mpeg", "MPEG"],
    [".mpg", "MPG"],
    [".ts", "TS"],
    [".m2ts", "M2TS"],
    [".webm", "WebM"],
    [".iso", "ISO · Blu-ray / UHD"],
  ],
  input_codecs: [
    ["h264", "H.264"],
    ["hevc", "H.265 / HEVC"],
    ["av1", "AV1"],
    ["vp9", "VP9"],
    ["vp8", "VP8"],
    ["mpeg2video", "MPEG-2"],
    ["mpeg4", "MPEG-4"],
    ["vc1", "VC-1"],
    ["prores", "ProRes"],
    ["mjpeg", "MJPEG"],
    ["other", "Otros"],
  ],
  input_ranges: [
    ["SDR", "SDR"],
    ["HDR10", "HDR10"],
    ["HDR10+", "HDR10+"],
    ["HLG", "HLG"],
    ["Dolby Vision", "Dolby Vision"],
  ],
};
const inputThresholds = [
  ["input_size_mode", "input_size_gb", 30, "GB"],
  ["input_bitrate_mode", "input_bitrate_mbps", 10, "Mbps"],
];
function syncInputThresholds() {
  for (const [mode, field] of inputThresholds) {
    const active = $(mode).value && $(mode).value !== "any";
    $(field + "_field").hidden = !active;
    $(field).disabled = !active;
    $(field).required = Boolean(active);
  }
}
function initInputRules(s) {
  for (const [mode, field, fallback] of inputThresholds) {
    $(mode).value = s[mode] || "any";
    $(field).value = s[field] ?? fallback;
  }
  syncInputThresholds();
  for (const [key, options] of Object.entries(inputOptions)) {
    $(key.replaceAll("_", "-")).innerHTML = options
      .map(
        ([v, label]) =>
          `<label><input type="checkbox" data-rule="${key}" value="${esc(v)}" ${(s[key] || options.map((o) => o[0])).includes(v) ? "checked" : ""} />${esc(label)}</label>`,
      )
      .join("");
  }
}
function inputRuleValues() {
  return {
    ...Object.fromEntries(Object.keys(inputOptions).map(key => [
      key, [...document.querySelectorAll(`[data-rule="${key}"]:checked`)].map(el => el.value),
    ])),
    ...Object.fromEntries(inputThresholds.flatMap(([mode, field, fallback]) => [
      [mode, $(mode).value || "any"], [field, Number($(field).value) || fallback],
    ])),
  };
}
const trackLanguages = [
  ["spa", "Español"],
  ["eng", "Inglés"],
  ["cat", "Catalán"],
  ["eus", "Euskera"],
  ["glg", "Gallego"],
  ["fra", "Francés"],
  ["deu", "Alemán"],
  ["ita", "Italiano"],
  ["por", "Portugués"],
  ["jpn", "Japonés"],
  ["zho", "Chino"],
  ["kor", "Coreano"],
  ["rus", "Ruso"],
  ["ara", "Árabe"],
  ["hin", "Hindi"],
  ["nld", "Neerlandés"],
  ["pol", "Polaco"],
  ["ukr", "Ucraniano"],
];
function initTrackRules(settings) {
  const common = new Set(trackLanguages.map(([code]) => code));
  for (const kind of ["audio", "subtitle"]) {
    const selected = settings[`${kind}_languages`] || [];
    $(`${kind}_mode`).value = settings[`${kind}_mode`] || "all";
    $(`${kind}-languages`).innerHTML = trackLanguages
      .map(
        ([code, name]) =>
          `<label><input type="checkbox" data-track-kind="${kind}" value="${code}" ${selected.includes(code) ? "checked" : ""} />${name}</label>`,
      )
      .join("");
    $(`${kind}-extra-languages`).value = selected
      .filter((code) => !common.has(code))
      .join(", ");
  }
  syncTrackRules();
}
function syncTrackRules() {
  for (const kind of ["audio", "subtitle"]) {
    $(`${kind}-language-fields`).hidden =
      $(`${kind}_mode`).value !== "languages";
  }
}
function trackRuleValues() {
  const values = {};
  for (const kind of ["audio", "subtitle"]) {
    const mode = $(`${kind}_mode`).value;
    const extra = $(`${kind}-extra-languages`)
      .value.split(/[\s,;]+/)
      .filter(Boolean);
    const selected = [
      ...document.querySelectorAll(`[data-track-kind="${kind}"]:checked`),
    ].map((el) => el.value);
    const languages = [...new Set([...selected, ...extra])];
    if (mode === "languages" && !languages.length)
      throw Error(
        `Selecciona al menos un idioma de ${kind === "audio" ? "audio" : "subtítulos"}.`,
      );
    values[`${kind}_mode`] = mode;
    values[`${kind}_languages`] = languages;
  }
  return values;
}
function operationMode() {
  return $("operation").value || "convert";
}
function syncOperation() {
  const mode = operationMode(), convert = mode === "convert", copy = mode === "copy";
  renderGpuChoices();
  $("conversion-codec").hidden = !convert;
  $("conversion-geometry").hidden = !convert;
  $("encoding-quality").hidden = copy;
  $("profile-color-column").hidden = copy;
  $("conversion-color-panel").hidden = !convert;
  $("recompress-preservation").hidden = mode !== "recompress";
  $("skip-compliant-row").hidden = !convert || $("limit_mode").value !== "none";
  $("profile-video-grid").classList.toggle("profile-copy", copy);
  $("profile-output-title").textContent = copy ? "Contenedor de salida" : convert ? "Salida de vídeo" : "Compresión de vídeo";
  $("profile-output-help").textContent = copy ? "Selecciona el contenedor de las pistas conservadas." : convert ? "Formato y calidad del vídeo de salida." : "Calidad y objetivo de compresión conservando el formato original.";
  $("operation-help").textContent = {
    convert: "Codifica el vídeo en el formato elegido. El audio seleccionado se copia.",
    recompress: "Vuelve a codificar el vídeo con su códec y resolución originales.",
    copy: "Mantiene el vídeo original sin recodificar, incluidos HDR y Dolby Vision. Aplica la selección de audio, subtítulos y contenedor."
  }[mode];
  if (mode === "recompress" && state) {
    const pool = preferredPool();
    $("recompress-hdr-status").textContent = pool.some(e=>e.hdr_repack_verified) && $("container").value !== "mp4"
      ? "Conservación Dolby Vision 8.1 + HDR10+ comprobada en una GPU de esta selección."
      : "La selección actual no tiene una ruta MKV verificada para conservar Dolby Vision 8.1 + HDR10+.";
  }
}
function viewingLabel(settings) {
  return ({fhd:"Full HD · 1080p", uhd_living:"4K · Distancia habitual", uhd_close:"4K · Visionado cercano"})[settings?.viewing_display || "uhd_living"] || `${settings?.screen_resolution === "1080" ? "Full HD" : "4K"} · ${settings?.screen_inches || 65}″ · ${settings?.viewing_distance || 3} m`;
}
function syncViewingSettings() {
  $("perceptual-custom-fields").hidden = $("viewing_display").value !== "custom";
}
function loadViewingSettings(s) {
  $("viewing_display").value = s.viewing_display || "uhd_living";
  $("screen_resolution").value = s.screen_resolution || "2160";
  $("screen_inches").value = s.screen_inches ?? 65;
  $("viewing_distance").value = s.viewing_distance ?? 3;
  syncViewingSettings();
}
$("viewing_display").onchange = syncViewingSettings;
function syncPerceptual() {
  const copy = operationMode() === "copy";
  const available = !copy && state?.perceptual_available !== false;
  const perceptual = $("perceptual"), quality = $("quality_mode"), limit = $("limit_mode");
  perceptual.disabled = !available;
  if (!available) perceptual.checked = false;
  const active = available && perceptual.checked;
  if (active) {
    if (!profileQualityBeforePerceptual)
      profileQualityBeforePerceptual = {quality:quality.value, limit:limit.value || "none"};
    quality.value = "disabled";
    limit.value = "none";
  } else if (profileQualityBeforePerceptual) {
    quality.value = profileQualityBeforePerceptual.quality;
    limit.value = profileQualityBeforePerceptual.limit;
    profileQualityBeforePerceptual = null;
  }
  quality.disabled = limit.disabled = copy || active;
  $("perceptual-controls").hidden = copy;
  $("perceptual-controls").classList.toggle("perceptual-selected", active);
  $("perceptual-help").textContent = state?.perceptual_available === false
    ? "Análisis perceptual no disponible en este servidor."
    : "Analiza muestras antes de convertir y ajusta la calidad según la pantalla de destino.";
  $("perceptual-display-fields").hidden = !active;
  $("perceptual-audio-help").hidden = operationMode() !== "recompress";
  const automatic = active && operationMode() === "convert";
  for (const option of $("resolution").options || []) if (option.value === "auto") option.disabled = !automatic;
  if (!automatic && $("resolution").value === "auto") $("resolution").value = "original";
  syncViewingSettings();
  return active;
}
function activateDisabledQuality(qualityControl, perceptualControl, limitControl) {
  if (qualityControl.value !== "disabled" || perceptualControl.checked || limitControl.value !== "none") return;
  if (state?.perceptual_available !== false) {
    perceptualControl.checked = true;
  } else if ([...(limitControl.options || [])].some(o => o.value === "bitrate_percent" && !o.disabled)) {
    limitControl.value = "bitrate_percent";
  }
}
function syncQuality() {
  const perceptualActive = syncPerceptual();
  const limit = $("limit_mode").value || "none", copy = operationMode() === "copy";
  const control = $("quality_mode");
  if (control.value === "disabled" && limit === "none" && !copy && !perceptualActive) control.value = "balanced";
  for (const option of control.options || []) if (option.value === "disabled") option.disabled = copy;
  const mode = control.value;
  if (perceptualActive) $("limit-mode-help").textContent = "El modo perceptual determina la reducción según su objetivo de calidad.";
  $("manual-quality").hidden = mode !== "manual";
  $("bitrate-percent-field").hidden = limit !== "bitrate_percent";
  $("bitrate-target-field").hidden = limit !== "bitrate_target";
  $("size-target-field").hidden = limit !== "size_target";
  $("quality").disabled = copy || mode !== "manual";
  for (const [field,active] of [["bitrate_reduction","bitrate_percent"],["target_mbps","bitrate_target"],["target_gb","size_target"]])
    $(field).disabled = copy || limit !== active;
  $("quality-mode-help").textContent = perceptualActive
    ? "El modo perceptual elige la calidad según las muestras y la pantalla de destino."
    : mode === "disabled"
    ? limit === "size_target"
      ? "Se reserva espacio para las pistas seleccionadas y se calcula el bitrate del vídeo para alcanzar el tamaño elegido."
      : "La GPU ajusta el bitrate variable (VBR) al objetivo elegido."
    : limit === "none"
      ? "Calidad según la GPU y el vídeo. Estándar busca una reducción significativa al convertir H.264 a HEVC. Activa el modo perceptual para adaptar la calidad mediante muestras."
      : "La GPU combina la preferencia de calidad con el objetivo de compresión. Selecciona Desactivado para usar solo el bitrate.";
}

// The comparison has its own available values. Labels come from the conversion
// profile controls so the terminology stays identical when the profile changes.
const previewFields = {
  operation: ["convert", "recompress"],
  container: ["original", "mkv", "mp4"],
  codec: ["original", "hevc", "h264", "av1"],
  bit_depth: ["auto", "8", "10"],
  viewing_display: ["fhd", "uhd_living", "uhd_close", "custom"],
  screen_resolution: ["1080", "2160"],
  resolution: ["original", "auto", "2160", "1440", "1080", "720"],
  scale_mode: ["auto", "fast", "quality", "restore"],
  quality_mode: ["balanced", "quality", "compression", "manual", "disabled"],
  limit_mode: ["none", "bitrate_percent", "bitrate_target", "size_target"],
  tone_mapping: ["bt.2390", "mobius", "reinhard"],
  color: ["preserve", "sdr", "hdr10"],
  sharpen: ["off", "light", "medium"],
};
let previewPath = "", previewInfo = null, previewGroup = null, previewData = null,
  previewFrame = 1, previewSignature = "", previewLoading = false, previewBase = null,
  previewValid = false, previewSubmitting = false, previewNeutral = false;
let previewOpenRevision = 0, previewReturn = null;
const previewClock = (seconds) => {
  const s = Math.max(0, Math.floor(Number(seconds) || 0));
  return [Math.floor(s / 3600), Math.floor(s % 3600 / 60), s % 60].map((n) => String(n).padStart(2, "0")).join(":");
};
function previewSelect(variant, key, title, choices, value) {
  const required = choices.some(([v]) => v === "") ? " required" : "";
  const options = choices.map(([v, t]) => `<option value="${esc(v)}" ${v === "" ? "disabled" : ""} ${v === value ? "selected" : ""}>${esc(t)}</option>`).join("");
  return `<label id="preview-${variant}-${key}-label" for="preview-${variant}-${key}">${esc(title)}</label><select id="preview-${variant}-${key}"${required}>${options}</select>`;
}
function previewProfileSelect(variant, key, value) {
  const profile = $(key);
  const labels = new Map(Array.from(profile.options, option => [option.value, option.text]));
  const choices = previewFields[key].map(option => [option, labels.get(option) ?? (option === "original" ? "Mantener original" : option)]);
  if (key === "operation") choices.unshift(["", "Selecciona una opción"]);
  const title = profile.labels[0].textContent.trim().replace(/\s+/g, " ");
  return previewSelect(variant, key, title, choices, value);
}
function previewNumber(variant,key,title,value,min,max,step) {
  return `<label for="preview-${variant}-${key}">${esc(title)}</label><input id="preview-${variant}-${key}" type="number" required min="${min}" max="${max}" step="${step}" value="${Number(value)}">`;
}
function previewRecompressionAllowed(info) {
  const depth = info.bit_depth || 8;
  const dynamicHDR = info.hdr === "Dolby Vision" || info.hdr10plus;
  return previewFields.codec.includes(info.codec)
    && [8,10].includes(depth) && !(info.codec === "h264" && depth === 10)
    && (info.hdr === "SDR" || info.codec === "hevc")
    && (info.hdr !== "Dolby Vision" || info.dv_profile === 8 && info.dv_compatibility_id === 1 && !info.dv_el_present)
    && state.gpu.backends.some(e => e.codecs.includes(info.codec)
      && (depth !== 10 || e.pixel_formats?.[info.codec]?.includes("p010le"))
      && (!dynamicHDR || e.hdr_repack_verified));
}
function previewVariants(profiles) {
  const cards = [...new Map(enabledEngines(state.gpu.backends).map((e) => [physicalId(e),e])).values()];
  const gpuChoices = [["auto","Automático · Cualquier GPU habilitada"],...cards.map((e) => [physicalId(e),gpuLabel(physicalId(e),e.name)])];
  if (profiles[0].gpus?.length > 1) gpuChoices.push(["profile","GPU elegidas en el perfil"]);
  $("preview-variants").innerHTML = ["target"].map((variant,i) => {
    const p = profiles[i];
    return `<fieldset class="preview-variant"><legend>Perfil de salida</legend>
      ${previewProfileSelect(variant,"operation",p.operation||"")}
      ${previewSelect(variant,"gpu","GPU de procesamiento",gpuChoices,p.gpus?.length>1?"profile":p.gpus?.[0]||"auto")}
      ${previewProfileSelect(variant,"codec",p.codec)}
      ${previewProfileSelect(variant,"container",p.container||"mkv")}
      ${previewProfileSelect(variant,"bit_depth",p.bit_depth||"auto")}
      ${previewProfileSelect(variant,"resolution",p.resolution)}
      ${previewProfileSelect(variant,"scale_mode",p.scale_mode||"auto")}
      ${previewProfileSelect(variant,"quality_mode",qualityChoice(p))}
      <label id="preview-${variant}-perceptual-row" class="check-row"><input type="checkbox" id="preview-${variant}-perceptual" ${p.perceptual_trial ? "checked" : ""} /> Análisis perceptual de la muestra</label>
      ${previewProfileSelect(variant,"viewing_display",p.viewing_display||"uhd_living")}
      <div id="preview-${variant}-custom" class="preview-adjustments">
      <div>${previewProfileSelect(variant,"screen_resolution",p.screen_resolution||"2160")}</div>
      <div>${previewNumber(variant,"screen_inches","Pulgadas",p.screen_inches??65,10,200,1)}</div>
      <div>${previewNumber(variant,"viewing_distance","Distancia (m)",p.viewing_distance??3,.3,12,.1)}</div></div>
      ${previewProfileSelect(variant,"limit_mode",profileLimit(p))}
      <div id="preview-${variant}-quality-field">${previewNumber(variant,"quality","Valor manual",p.quality,16,35,1)}</div>
      <div id="preview-${variant}-bitrate_reduction-field">${previewNumber(variant,"bitrate_reduction","Reducción (%)",p.bitrate_reduction??30,5,90,1)}</div>
      <div id="preview-${variant}-target_mbps-field">${previewNumber(variant,"target_mbps","Mbps objetivo",p.target_mbps??10,.1,200,.1)}</div>
      <div id="preview-${variant}-target_gb-field">${previewNumber(variant,"target_gb","GB objetivo (archivo completo)",p.target_gb??10,.01,200,.01)}</div>
      ${previewProfileSelect(variant,"color",p.color)}
      ${previewProfileSelect(variant,"tone_mapping",p.tone_mapping)}
      ${previewProfileSelect(variant,"sharpen",p.sharpen||"off")}
      <div id="preview-${variant}-image-adjustments" class="preview-adjustments">
      <div>${previewNumber(variant,"brightness","Brillo",p.brightness,-.1,.1,.01)}</div>
      <div>${previewNumber(variant,"contrast","Contraste",p.contrast,.8,1.2,.01)}</div>
      <div>${previewNumber(variant,"gamma","Gamma",p.gamma,.8,1.2,.01)}</div><div>${previewNumber(variant,"saturation","Saturación",p.saturation,0,1.5,.01)}</div></div>
      <small id="preview-${variant}-note" class="field-help"></small>
    </fieldset>`;
  }).join("");
  syncPreviewVariants();
}
function previewProfile(v) {
  const p = {...previewBase, backend:"auto"};
  for (const key of ["gpu", ...Object.keys(previewFields)]) p[key] = $(`preview-${v}-${key}`).value;
  p.gpus = p.gpu === "profile" ? previewBase.gpus : p.gpu === "auto" ? [] : [p.gpu];
  if (p.gpus.length > 1) p.gpu = "auto";
  p.perceptual = p.perceptual_trial = Boolean($(`preview-${v}-perceptual`).checked);
  p.screen_inches = Number($(`preview-${v}-screen_inches`).value);
  p.viewing_distance = Number($(`preview-${v}-viewing_distance`).value);
  for (const key of ["quality","brightness","contrast","gamma","saturation","bitrate_reduction","target_mbps","target_gb"]) p[key] = Number($(`preview-${v}-${key}`).value);
  if (p.operation === "recompress") {
    Object.assign(p, {codec:previewInfo.codec, bit_depth:"auto", resolution:"original", scale_mode:"auto",
      color:"preserve", denoise:false, deinterlace:false, sharpen:"off", brightness:0, contrast:1, gamma:1, saturation:1});
  }
  if (p.codec === "original") p.codec = previewInfo.codec;
  if (p.operation === "convert" && previewInfo.hdr === "SDR" && p.color === "preserve") p.color = "sdr";
  if (p.container === "original") {
    const dynamicHDR = p.color === "preserve" && (previewInfo.hdr === "Dolby Vision" || previewInfo.hdr10plus);
    p.container = !dynamicHDR && /\.mp4$/i.test(previewPath) ? "mp4" : "mkv";
  }
  return p;
}
function updatePreviewButton() {
  const running = previewData?.jobs.some(j => ["queued","running"].includes(j.state));
  $("preview-create").disabled = !previewValid || previewSubmitting || Boolean(running);
}
function syncPreviewVariants() {
  if (!previewBase || !previewInfo) return;
  const v = "target";
  const operation = $(`preview-${v}-operation`), recompressOption = [...operation.options].find(o => o.value === "recompress");
  const canRecompress = previewRecompressionAllowed(previewInfo);
  recompressOption.disabled = !canRecompress;
  const recompress = operation.value === "recompress";
  for (const key of ["codec","bit_depth","resolution","scale_mode","color","tone_mapping","sharpen"]) {
    const field = $(`preview-${v}-${key}`);
    const hidden = recompress || (operation.value !== "convert" && ["resolution", "scale_mode"].includes(key));
    field.hidden = field.disabled = hidden;
    $(`preview-${v}-${key}-label`).hidden = hidden;
  }
  $(`preview-${v}-image-adjustments`).hidden = recompress;
  for (const key of ["brightness","contrast","gamma","saturation"]) $(`preview-${v}-${key}`).disabled = recompress;
  const quality = $(`preview-${v}-quality_mode`), limit = $(`preview-${v}-limit_mode`);
  const optimizer = $(`preview-${v}-perceptual`);
  const incompatiblePerceptual = quality.value === "manual" || limit.value === "size_target" || state?.perceptual_available === false;
  optimizer.disabled = incompatiblePerceptual && !optimizer.checked;
  const active = optimizer.checked;
  const resolution = $(`preview-${v}-resolution`);
  for (const option of resolution.options || []) if (option.value === "auto") option.disabled = !active;
  const screen = $(`preview-${v}-viewing_display`);
  screen.disabled = !active;
  const custom = active && screen.value === "custom";
  $(`preview-${v}-custom`).hidden = !custom;
  for (const key of ["screen_resolution","screen_inches","viewing_distance"]) $(`preview-${v}-${key}`).disabled = !custom;
  const p = previewProfile(v);
  const gpuPool = enabledEngines(state.gpu.backends).filter(e => allowsGpu(p, physicalId(e)));
  const codec = $(`preview-${v}-codec`), depthControl = $(`preview-${v}-bit_depth`);
  for (const option of codec.options || []) option.disabled = option.value !== "original" && !gpuPool.some(e=>e.codecs.includes(option.value));
  for (const option of depthControl.options || []) if (option.value === "10") option.disabled = !gpuPool.some(e=>e.pixel_formats?.[p.codec]?.includes("p010le"));
  const depth = recompress ? String(previewInfo.bit_depth || 8) : p.bit_depth === "auto"
    ? (previewInfo.bit_depth > 8 && p.codec !== "h264" ? "10" : "8") : p.bit_depth;
  const hdrSource = previewInfo.hdr !== "SDR";
  const tone = hdrSource && p.color === "sdr";
  const preserve = hdrSource && p.color !== "sdr";
  const dynamicHDR = preserve && p.color === "preserve" && (previewInfo.hdr === "Dolby Vision" || previewInfo.hdr10plus);
  const container = $(`preview-${v}-container`);
  for (const option of container.options || []) if (option.value === "mp4") option.disabled = dynamicHDR;
  const pool = gpuPool.filter(e => e.codecs.includes(p.codec)
    && (depth !== "10" || e.pixel_formats?.[p.codec]?.includes("p010le"))
    && (!tone || e.hdr_enabled)
    && (!dynamicHDR || e.hdr_repack_verified && p.container === "mkv")
    && (!preserve || e.hdr_static_metadata || e.hdr_repack_verified && p.container === "mkv"));
  const scaling = $(`preview-${v}-scale_mode`);
  scaling.disabled = operation.value !== "convert" || p.resolution === "original";
  for (const o of scaling.options || [])
    o.disabled = ["quality","restore"].includes(o.value) && !pool.some(e=>e.scale_modes?.includes(o.value));
  const color = $(`preview-${v}-color`);
  const hdr10Source = previewInfo.hdr === "HDR10" ||
    previewInfo.hdr === "Dolby Vision" && previewInfo.dv_profile === 8 && previewInfo.dv_compatibility_id === 1 && !previewInfo.dv_el_present;
  for (const o of color.options || []) if (o.value==="hdr10") o.disabled = !hdr10Source;
  $(`preview-${v}-tone_mapping`).disabled = recompress || !tone;
  $(`preview-${v}-quality`).disabled = p.quality_mode!=="manual";
  $(`preview-${v}-quality-field`).hidden = p.quality_mode!=="manual";
  const capAvailable = pool.some(e => supportsLimit(e,p.codec,depth));
  const manualAvailable = p.limit_mode === "none" || pool.some(e => supportsCappedQuality(e,p.codec,depth));
  for (const o of quality.options || []) if (o.value === "manual") o.disabled = !manualAvailable;
  for (const o of limit.options || []) if (o.value !== "none") o.disabled = !capAvailable;
  for (const [field,mode] of [["bitrate_reduction","bitrate_percent"],["target_mbps","bitrate_target"],["target_gb","size_target"]]) {
    $(`preview-${v}-${field}`).disabled = p.limit_mode !== mode;
    $(`preview-${v}-${field}-field`).hidden = p.limit_mode !== mode;
  }

  let message = "";
  if (!["convert","recompress"].includes(operation.value)) message = "Selecciona la operación.";
  else if (recompress && !canRecompress) message = "La recompresión de este formato requiere una ruta compatible.";
  else if (p.quality_mode === "disabled" && p.limit_mode === "none" && !active)
    message = "Selecciona calidad, un objetivo de compresión o el modo perceptual.";
  else if (active && incompatiblePerceptual) message = "Revisa la combinación de calidad, objetivo de compresión y modo perceptual.";
  else if (p.resolution === "auto" && !active) message = "La resolución automática requiere el modo perceptual.";
  else if (p.color !== "sdr" && p.resolution !== "original") message = "Para cambiar la resolución, selecciona salida SDR.";
  else if (preserve && (p.codec !== "hevc" || depth !== "10")) message = "La conservación HDR requiere HEVC de 10 bits.";
  else if (p.color === "hdr10" && !hdr10Source) message = "La fuente requiere una capa HDR10 compatible.";
  else if (dynamicHDR && previewInfo.hdr === "Dolby Vision" && !hdr10Source) message = "La conservación al recomprimir Dolby Vision requiere el perfil 8.1 compatible.";
  else if (dynamicHDR && p.container !== "mkv") message = "La conservación de Dolby Vision o HDR10+ requiere MKV.";
  else if (p.codec === "h264" && depth === "10") message = "Selecciona un códec compatible con 10 bits.";
  else if (!pool.length) message = "Selecciona una GPU y formato de vídeo compatibles.";
  else if (p.limit_mode !== "none" && !capAvailable) message = "El objetivo requiere una GPU compatible con este formato.";
  else if (!manualAvailable && p.quality_mode === "manual") message = "La calidad manual con objetivo de compresión requiere una GPU compatible.";
  else if (!scaling.disabled && [...scaling.options].some(o=>o.value===scaling.value&&o.disabled))
    message = "Selecciona un reescalado compatible.";
  else if ($("preview-form").checkValidity && !$("preview-form").checkValidity())
    message = "Revisa los valores numéricos de los ajustes.";
  previewValid = !message;
  $(`preview-${v}-note`).textContent = message || `${pool.map(e=>e.id.toUpperCase()).filter((x,i,a)=>a.indexOf(x)===i).join(" / ")} · ${p.codec.toUpperCase()} · ${p.container.toUpperCase()} · ${p.resolution==="original"?"Resolución original":p.resolution==="auto"?"Resolución automática":p.resolution+"p"}`;
  updatePreviewButton();
}
function syncPreviewTime() {
  if (!previewInfo) return;
  const duration = Number($("preview-duration").value);
  $("preview-start").max = Math.max(0, Math.floor(previewInfo.duration-duration));
  if (Number($("preview-start").value)>Number($("preview-start").max)) $("preview-start").value=$("preview-start").max;
  $("preview-time").textContent = `${previewClock($("preview-start").value)} / ${previewClock(previewInfo.duration)}`;
}
function discardPreviewGroup(group) {
  if (group) api("/previews/"+encodeURIComponent(group),"DELETE").catch(()=>{});
}
function clearPreview() {
  previewOpenRevision++;
  discardPreviewGroup(previewGroup);
  previewGroup=null;previewData=null;previewSignature="";
}
function previewStart(neutral) {
  const profile = previewInfo.profile || state.settings;
  // A profile that keeps the video has nothing to compare: the operation is chosen here.
  neutral ||= profile.operation === "copy";
  const base = {...profile, gpus:profileGpus(profile), perceptual_trial:Boolean(profile.perceptual && state.perceptual_available !== false)};
  if (!base.perceptual_trial && qualityChoice(base) === "disabled" && profileLimit(base) === "none") base.quality_mode = "balanced";
  if (neutral) Object.assign(base, advancedDefaults, {
    operation:"", gpus:[], codec:"original", container:"mkv", bit_depth:"auto",
    color:"preserve", resolution:"original", scale_mode:"auto", quality_mode:"disabled",
    limit_mode:"none", perceptual:false, perceptual_trial:false, viewing_display:"uhd_living", tone_mapping:"bt.2390"});
  delete base.preview_origin;
  delete base.preview_tone_backend;
  previewBase = base;
  previewNeutral = neutral;
  $("preview-origin").textContent = neutral ? "Ajustes en blanco"
    : previewInfo.rule_name && previewInfo.rule_name !== "Perfil predeterminado" ? `Ajustes de la regla ${previewInfo.rule_name}` : "Ajustes del perfil predeterminado";
  $("preview-reset").textContent = neutral ? "Volver a los ajustes guardados" : "Empezar desde cero";
  $("preview-reset").hidden = profile.operation === "copy";
  previewVariants([base]);
}
$("preview-reset").onclick = () => previewStart(!previewNeutral);
async function openPreview(path, sourceDialog = null, stillRequested = () => true) {
  if (!state?.gpu?.ready || !state.gpu.backends.length) throw Error('Se necesita una GPU operativa.');
  if (state.gpu.backends.every(e => gpuDisabled(physicalId(e)))) throw Error("Todas las GPU están reservadas. Habilita una para probar los ajustes.");
  const revision = ++previewOpenRevision;
  const wanted = () => revision === previewOpenRevision && (!sourceDialog || sourceDialog.open && stillRequested());
  const info = await api("/preview-source?path="+encodeURIComponent(path));
  if (!wanted()) return;
  if (info.duration < 3) throw Error("El vídeo debe durar al menos tres segundos.");
  discardPreviewGroup(previewGroup);
  // Populate the hidden comparison dialog before showing it.
  previewPath = path;
  previewInfo = info;
  previewGroup = null;previewData=null;previewFrame=1;previewSignature="";
  const sourceRate = previewInfo.video_bitrate ? " · " + (previewInfo.video_bitrate/1e6).toLocaleString(uiLanguage(), {minimumFractionDigits:2,maximumFractionDigits:2}) + " Mbps vídeo" : "";
  $("preview-source").textContent = `${path} · ${previewInfo.width} × ${previewInfo.height} · ${previewInfo.hdr}${sourceRate}${previewInfo.rule_name ? " · Regla: " + previewInfo.rule_name : ""}`;
  $("preview-source-facts").textContent = "Original · " + previewTechnical(info) + " · " + (info.size != null ? size(info.size) : "—") + " · " + previewClock(info.duration);
  $("preview-results").hidden = true;
  $("preview-config").open = true;
  $("preview-status").textContent = "";
  previewValid = false;
  previewSubmitting = false;
  updatePreviewButton();
  for (const option of $("preview-duration").options) option.disabled = Number(option.value) > previewInfo.duration;
  $("preview-duration").value = String([15,10,5,3].find(n=>n<=previewInfo.duration));
  // The slider limit depends on the fragment length, so it goes before the position.
  syncPreviewTime();
  $("preview-start").value = Math.floor(previewInfo.duration*.25);
  syncPreviewTime();
  previewStart(false);
  previewReturn = sourceDialog === $("file-detail-dialog")
    ? {dialogId:"file-detail-dialog", path, scrollTop:sourceDialog.scrollTop}
    : sourceDialog === $("library-dialog") && libraryJob
      ? {dialogId:"library-dialog", id:libraryJob.id, scrollTop:sourceDialog.scrollTop, tab:libraryTab}
      : null;
  $("preview-back").hidden = !previewReturn;
  presentModal("preview-dialog", "preview-title", sourceDialog);
}
function verifiedLimitText(job) {
  const limit = job.resolved?.compression_limit;
  if (typeof limit?.verified !== "boolean") return "";
  const measured = limit.max_bytes != null ? `${size(limit.actual_bytes)} de ${size(limit.max_bytes)}` : `${comparisonNumber(limit.actual_bitrate / 1e6)} de ${comparisonNumber(limit.max_bitrate / 1e6)} Mbps`;
  const scope = limit.scope === "scene" && limit.mode === "size_target" ? " · presupuesto de vídeo de la muestra" : "";
  const adjustment = job.resolved.limit_attempt > 1 ? ` · ${job.resolved.limit_attempt} intentos` : "";
  return `${limit.verified ? "Objetivo alcanzado" : "Objetivo no alcanzado"} · ${measured}${scope}${adjustment}`;
}
const measuredBitrates = new Map(), bitrateRequests = new Set();
function savedBitrates(job) {
  const measured = measuredBitrates.get(job.id) || job.info?.video_bitrates;
  if (measured) return measured;
  const input = job.info, result = input?.output, savings = input?.stream_savings?.video;
  if (job.kind !== "sample" && savings && input.duration && result?.duration &&
      [input, result].every(i => i.streams?.filter(s => s.codec_type === "video").length === 1))
    return {original: savings.input*8/input.duration, result: savings.output*8/result.duration, scope:"full"};
  return null;
}
function requestBitrates(job) {
  const saved = savedBitrates(job);
  if (measuredBitrates.has(job.id) || saved?.original != null && saved?.result != null || bitrateRequests.has(job.id)) return;
  bitrateRequests.add(job.id);
  api("/library/"+encodeURIComponent(job.id)+"/bitrate").then(values => {
    measuredBitrates.set(job.id, values);
  }).catch(() => {
    measuredBitrates.set(job.id, {original:null,result:null});
  }).finally(() => {
    bitrateRequests.delete(job.id);
    for (const side of ["original", "result"]) {
      const libraryField=$("library-bitrate-"+side+"-"+job.id);
      if (libraryField) libraryField.textContent=comparisonBitrate(job,side);
      const field = $(`preview-bitrate-${side}-${job.id}`);
      if (field) field.textContent = comparisonBitrate(job, side);
    }
  });
}
function previewTechnical(info) {
  return [info.codec?.toUpperCase(), info.width && info.height ? `${info.width} × ${info.height}` : "",
    info.hdr10plus ? info.hdr === "Dolby Vision" ? "Dolby Vision + HDR10+" : "HDR10+" : info.hdr,
    info.bit_depth ? `${info.bit_depth} bits` : "", info.fps ? `${Number(info.fps.toFixed(3))} FPS` : ""].filter(Boolean).join(" · ");
}
const comparisonNumber = (value, digits = 2) => Number.isFinite(value)
  ? value.toLocaleString(uiLanguage(), {maximumFractionDigits:digits}) : "—";
function comparisonChange(original, result) {
  if (!(original > 0) || !Number.isFinite(result)) return null;
  const percent = 100 * (result-original) / original;
  return {percent, text: Math.abs(percent)<.05 ? "Sin cambio apreciable" :
    `${comparisonNumber(Math.abs(percent),1)} % ${percent>0?"más":"menos"}`};
}
function comparisonBitrate(job, side) {
  const values = savedBitrates(job);
  if (!values) return job.state==="completed" ? "Calculando…" : "—";
  const value = values[side];
  if (value == null) return "—";
  const rate = (value/1e6).toLocaleString(uiLanguage(), {minimumFractionDigits:2,maximumFractionDigits:2})+" Mbps";
  if(side==="original" && values.scope==="original_full") return rate+" · archivo completo";
  const change = side==="result" && values.scope==="scene" ? comparisonChange(values.original,values.result) : null;
  return change ? rate+" · "+change.text : rate;
}
function comparisonSpecs(info, bytes, job, side, full = false) {
  const hdr = info.hdr10plus ? info.hdr==="Dolby Vision" ? "Dolby Vision + HDR10+" : "HDR10+" : info.hdr;
  const codec = ({h264:"H.264",hevc:"HEVC",av1:"AV1"})[info.codec] || info.codec?.toUpperCase();
  const video = [codec,hdr,info.bit_depth?`${info.bit_depth} bits`:""].filter(Boolean).join(" · ");
  const geometry = [info.width&&info.height?`${info.width} × ${info.height}`:"",info.fps?`${comparisonNumber(info.fps,3)} FPS`:""].filter(Boolean).join(" · ");
  const duration = Number.isFinite(info.duration) ? full ? previewClock(info.duration) : comparisonNumber(info.duration,1)+" s" : "—";
  const rows = [
    ["Vídeo",video||"—"],["Resolución",geometry||"—"],
    [full?"Tamaño del archivo":"Tamaño de muestra",Number.isFinite(bytes)?size(bytes).replace(".",","):"—"],
    ["Duración",duration]
  ];
  return `<dl class="comparison-specs">${rows.map(([label,value])=>`<dt>${esc(label)}</dt><dd>${esc(value)}</dd>`).join("")}
    <dt>Bitrate de vídeo</dt><dd id="preview-bitrate-${side}-${esc(job.id)}">${esc(comparisonBitrate(job,side))}</dd></dl>`;
}
function comparisonQuality(resolved) {
  const fixed=!resolved?.perceptual && Boolean(resolved?.quality_measurement);
  const analysis=resolved?.perceptual || resolved?.quality_measurement, sample=analysis?.selected;
  if (!sample) return fixed && analysis?.error ? '<section class="comparison-outcome"><strong>Medición VMAF no disponible</strong></section>' : "";
  const failed=sample.passed===false;
  const display=analysis.display;
  const raster=display?.analysis_height?
    `${display.analysis_width} × ${display.analysis_height}` : display?.height?
    `${Math.floor(display.height*16/9)} × ${display.height}` : "";
  const status=failed?"Por debajo del objetivo de calidad":sample.passed===true?"Dentro del objetivo de calidad":"Calidad estimada";
  const adapted=Number.isFinite(analysis.target_reference_ceiling);
  const mean=Number.isFinite(sample.worst_drop)&&Number.isFinite(analysis.target_drop)
    ? adapted ? `Pérdida media frente al original de ${comparisonNumber(sample.worst_drop)} puntos en la escena más exigente.` :
      `Pérdida media estimada de ${comparisonNumber(sample.worst_drop)} puntos en la escena más exigente (máximo ${comparisonNumber(analysis.target_drop)}).` : "";
  const displayGoal=adapted ? `Objetivo VMAF de la prueba · ${comparisonNumber(Math.min(analysis.target_reference_ceiling,sample.goal_reference??analysis.target_reference_ceiling)-analysis.target_drop)} puntos o más. Resultado VMAF medio · ${comparisonNumber(sample.score)}.` : "";
  const largerAtTarget=analysis.candidates?.some(c=>c.passed===true && c.bytes>=c.source_bytes);
  const compromise=failed&&analysis.savings_goal_met===true ? largerAtTarget
    ? "El ajuste que alcanzó el objetivo ocupaba igual o más que el original. Se muestra la alternativa que más se acerca y reduce espacio."
    : "Se ha elegido el mejor ajuste medido que reduce el espacio." : "";
  const frames=Number.isFinite(sample.worst_p95_drop)&&Number.isFinite(analysis.target_p95_drop)
    ? adapted ? `Pérdida frente al original en los peores fotogramas de ${comparisonNumber(sample.worst_p95_drop)} puntos.` :
      `Pérdida en los peores fotogramas de ${comparisonNumber(sample.worst_p95_drop)} puntos (máximo ${comparisonNumber(analysis.target_p95_drop)}).` : "";
  return `<section class="comparison-outcome ${failed?"comparison-warning":sample.passed===true?"comparison-good":""}">
    <strong>${esc(fixed?"Calidad medida · "+status:status)}</strong>
    ${raster?`<p>Resolución de análisis · ${esc(raster)}${display?.analysis_upscaled?" · Simulación de pantalla":""}</p>`:""}
    ${displayGoal?`<p>${esc(displayGoal)}</p>`:""}
    ${mean?`<p>${esc(mean)}</p>`:""}
    ${compromise?`<p>${esc(compromise)}</p>`:""}
    ${frames && (sample.goal_worst_p95_drop??sample.worst_p95_drop)>analysis.target_p95_drop?`<p>${esc(frames)}</p>`:""}
    <details class="comparison-detail"><summary>Ver métricas VMAF</summary>
      <dl class="comparison-specs">
        <dt>VMAF original</dt><dd>${esc(comparisonNumber(sample.reference))}</dd>
        <dt>VMAF resultado</dt><dd>${esc(comparisonNumber(sample.score))}</dd>
        ${frames?`<dt>Pérdida en peores fotogramas</dt><dd>${esc(comparisonNumber(sample.worst_p95_drop))} puntos${adapted?"":" / máx. "+esc(comparisonNumber(analysis.target_p95_drop))}</dd>`:""}
        ${adapted?`<dt>Margen de calidad evaluado</dt><dd>${esc(comparisonNumber(sample.goal_worst_drop))} / máx. ${esc(comparisonNumber(analysis.target_drop))} puntos</dd><dt>Margen en peores fotogramas</dt><dd>${esc(comparisonNumber(sample.goal_worst_p95_drop))} / máx. ${esc(comparisonNumber(analysis.target_p95_drop))} puntos</dd>`:""}
        <dt>Análisis</dt><dd>${esc(comparisonNumber(analysis.scene_count))} muestras · ${esc(comparisonNumber(analysis.seconds,1))} s</dd>
      </dl>
    </details>
  </section>`;
}
function originalPreviewCard(job) {
  const reference = job.info?.preview_original, info = reference || job.info || previewInfo || {};
  const src = "/api/previews/"+encodeURIComponent(job.id)+"/original";
  const ready = job.state === "completed" && reference;
  const offset = reference?.preview_offsets?.[previewFrame];

  return `<article class="preview-result"><header><b>Original</b><span class="job-badge">Referencia</span></header>
    ${ready && offset!=null ? `<a class="preview-image" href="${src}/frame/${previewFrame}" target="_blank" rel="noopener"><img src="${src}/frame/${previewFrame}" alt="Fotograma original"></a><small>Fragmento +${previewClock(offset)} · pulsa la imagen para ampliar</small>` : `<div class="preview-placeholder">${ready ? "Fragmento original disponible para descargar" : ["queued","running"].includes(job.state) ? "Preparando referencia original…" : "Referencia del archivo original"}</div>`}
    ${ready&&reference.preview_playback?`<video controls preload="metadata" src="${src}/video" class="preview-video" data-preview-player hidden></video>`:""}
    ${comparisonSpecs(info,reference?.size??job.input_size,job,"original",!reference)}
    ${ready?`<div class="preview-actions"><a class="button secondary" href="${src}/download">Descargar original</a></div>`:""}</article>`;
}
function renderComparison(data, force=false) {
  const signature = JSON.stringify([previewFrame,data.jobs.map(j=>[j.id,j.state,j.progress,j.detail,j.analysis,j.info?.preview_offsets,j.info?.preview_original])]);
  if (!force && signature===previewSignature) return;
  const wasComplete=previewData?.jobs.every(j=>j.state==="completed");
  previewSignature=signature;previewData=data;
  $("preview-results").hidden=false;
  const complete=data.jobs.every(j=>j.state==="completed");
  if(complete&&!wasComplete) $("preview-config").open=false;
  const job=data.jobs[0], reference=job.info?.preview_original;
  const frames=job.info?.preview_offsets?.length || reference?.preview_offsets?.length;
  $("preview-frame-buttons").innerHTML=frames ? [0,1,2].map(n=>`<button type="button" class="button secondary ${n===previewFrame?"active":""}" data-preview-frame="${n}" aria-pressed="${n===previewFrame}">${n+1}</button>`).join(""):"";
  if(complete&&(reference?.preview_playback||job.info?.preview_playback)) {
    const label = reference?.preview_playback && job.info?.preview_playback ? "Reproducir ambos" : reference?.preview_playback ? "Reproducir original" : "Reproducir resultado";
    $("preview-frame-buttons").innerHTML+= `<button type="button" class="button secondary" data-preview-play="${label}">${label}</button>`;
  }
  const p=job.settings,r=job.resolved||{},offset=job.info?.preview_offsets?.[previewFrame],
    ready=job.state==="completed",src="/api/previews/"+encodeURIComponent(job.id),
    time=offset!=null?previewClock(offset):"";
  const change=ready?comparisonChange(reference?.size,job.output_size):null;
  const ordinaryAutomatic=["balanced","quality","compression"].includes(p.quality_mode||"balanced")
    && (!(p.perceptual||p.perceptual_trial)||r.perceptual_skipped);
  const failed=!ordinaryAutomatic&&(r.perceptual||r.quality_measurement)?.selected?.passed===false;
  const negligible=change && Math.abs(change.percent)<1;
  const warning=Boolean(change && change.percent>=1 || failed);
  const outputCard=`<article class="preview-result"><header><b>Resultado</b><span class="job-badge ${esc(job.state)}">${esc(labels[job.state])}</span></header>
    ${ready&&offset!=null?`<a class="preview-image" href="${src}/frame/${previewFrame}" target="_blank" rel="noopener"><img src="${src}/frame/${previewFrame}" alt="Fotograma convertido a ${time}"></a><small>Fragmento +${time} · pulsa la imagen para ampliar</small>`:ready?`<div class="preview-placeholder">${esc(job.info?.preview_error?"Fotogramas no disponibles; descarga la muestra.":"Muestra disponible para descargar. La comparación de fotogramas utiliza SDR.")}</div>`:`<div class="preview-placeholder">${job.state === "running" ? jobProgress(job) : `<progress max="100" value="${Number(job.progress)||0}"></progress>`}<small>${esc(job.detail)}</small></div>`}
    ${ready&&job.info?.preview_playback?`<video controls preload="metadata" src="${src}/video" class="preview-video" data-preview-player hidden></video>`:""}
    ${ready?comparisonSpecs(job.info?.output||{},job.output_size,job,"result"):""}
    ${change?`<div class="comparison-outcome ${negligible?"":change.percent>0?"comparison-warning":"comparison-good"}"><strong>${esc(negligible?"Tamaño prácticamente igual · "+change.text:"La muestra ocupa "+change.text)}</strong></div>`:""}
    ${!ordinaryAutomatic&&(ready||job.state==="skipped")?comparisonQuality(r):""}
    ${ready&&r.preview_analysis_fallback?`<p class="muted">Sin un ajuste perceptual concluyente. Muestra generada con el perfil seleccionado.</p>`:""}
    <div class="preview-facts comparison-profile">
      <span>GPU · ${esc(jobGpu(job)||p.gpu)}</span>
      <span>Operación · ${p.operation==="recompress"?"Recompresión":"Conversión"}</span>
      <span>Perfil · ${esc(r.label||qualityLabels[p.quality_mode]||p.quality_mode)}${r.value!=null?" · valor "+esc(r.value):""}</span>
      ${ready&&p.operation!=="recompress"&&["light","medium"].includes(p.sharpen)?`<span>Enfoque · ${p.sharpen==="light"?"Suave":"Medio"}</span>`:""}
      ${ready?`<details class="comparison-detail"><summary>Ver ajustes utilizados</summary>
        <dl class="comparison-specs">
          ${!ordinaryAutomatic&&r.perceptual?.initial_quality!=null?`<dt>Calidad inicial</dt><dd>${esc(r.perceptual.initial_quality)}</dd>`:""}
          ${r.value!=null?`<dt>Valor de calidad del motor</dt><dd>${esc(r.value)}</dd>`:""}
          ${r.bitrate?`<dt>Bitrate configurado</dt><dd>${esc(comparisonNumber(r.bitrate/1e6))} Mbps</dd>`:""}
          ${r.cq_maxrate?`<dt>Pico de bitrate CQ</dt><dd>${esc(comparisonNumber(r.cq_maxrate/1e6))} Mbps</dd>`:""}
          <dt>Reescalado</dt><dd>${esc(({original:"Original",fast:"Rápido",quality:"Alta calidad",restore:"Restauración",auto:"Automático"})[r.scale_mode||p.scale_mode||"auto"]||"Automático")}</dd>
          <dt>Rango de salida</dt><dd>${esc(p.operation==="recompress"||p.color==="preserve"?"Rango original":p.color==="sdr"?"SDR":"HDR10")}</dd>
        </dl></details>`:""}
    </div>
    ${ready&&verifiedLimitText(job)?`<div class="preview-facts"><span>${esc(verifiedLimitText(job))}</span></div>`:""}
    ${ready?`<div class="preview-actions comparison-actions ${warning?"comparison-actions-three":""}"><a class="button secondary" href="/api/library/${job.id}/video">Descargar muestra</a>
      ${warning?`<button type="button" class="button primary" data-preview-adjust>Cambiar ajustes</button>`:""}
      <button type="button" class="button ${warning?"secondary":"primary"}" data-preview-apply="${esc(job.id)}" title="Procesar con estos ajustes">Procesar</button></div>`:job.state==="skipped"?`<div class="preview-actions"><button type="button" class="button primary" data-preview-adjust>Cambiar ajustes</button></div>`:""}
    </article>`;
  $("preview-cards").innerHTML=originalPreviewCard(job)+outputCard;
  if (job.state === "completed") requestBitrates(job);
  $("preview-status").textContent=complete?(data.jobs.some(j=>j.resolved?.hdr_metadata_verified)?"Comparación HDR preparada · inicio en el fotograma clave anterior":"Comparación preparada"):data.jobs.some(j=>["queued","running"].includes(j.state))?state?.queue?.waiting&&data.jobs.every(j=>j.state!=="running")?state.queue.waiting:"Generando muestras…":"Revisa los resultados.";
  updatePreviewButton();
}
async function refreshPreview() {
  if (!previewGroup || !$("preview-dialog").open || previewLoading || !previewData?.jobs.some(j=>["queued","running"].includes(j.state))) return;
  previewLoading=true;
  const group=previewGroup, revision=previewOpenRevision;
  try {
    const data=await api("/previews/"+group);
    if (previewGroup===group && revision===previewOpenRevision && $("preview-dialog").open) renderComparison(data);
  } catch(e) {
    if (revision===previewOpenRevision && $("preview-dialog").open) $("preview-status").textContent=e.message;
  }
  finally {previewLoading=false;}
}
$("preview-form").oninput=(event)=>{
  if (event?.target?.id === "preview-target-quality_mode")
    activateDisabledQuality($("preview-target-quality_mode"), $("preview-target-perceptual"), $("preview-target-limit_mode"));
  syncPreviewTime();syncPreviewVariants();
};
$("preview-form").onsubmit=(event)=>{
  event.preventDefault();
  if (!previewValid || previewSubmitting || $("preview-create").disabled) return;
  previewSubmitting=true;
  const revision = previewOpenRevision;
  busy($("preview-create"), async()=>{
    const variants = [previewProfile("target")];
    const data=await api("/previews","POST",{path:previewPath,start:Number($("preview-start").value),duration:Number($("preview-duration").value),profiles:variants});
    if (revision!==previewOpenRevision||!$("preview-dialog").open) {
      discardPreviewGroup(data.id);
      return;
    }
    discardPreviewGroup(previewGroup);
    previewGroup=data.id;previewFrame=1;previewSignature="";
    renderComparison(data);await refresh();
  }).finally(()=>{
    if (revision===previewOpenRevision) {
      previewSubmitting=false;
      updatePreviewButton();
    }
  });
};
$("preview-frame-buttons").onclick=(e)=>{
  const play=e.target.closest("[data-preview-play]");
  if(play){
    const videos=[...$("preview-cards").querySelectorAll("[data-preview-player]")];
    const show = videos.every(v=>v.hidden);
    for(const video of videos){
      const image=video.closest(".preview-result").querySelector(".preview-image");
      if(image) image.hidden=show;
      video.hidden=!show;
      if(show){
        video.currentTime=previewData.jobs[0].info?.preview_offsets?.[previewFrame]||0;
        video.play().catch(()=>toast("El navegador no admite este códec. Descarga la muestra.",true));
      }else video.pause();
    }
    play.textContent=show?"Volver a fotogramas":play.dataset.previewPlay;
    return;
  }
  const button=e.target.closest("[data-preview-frame]");
  if(button&&previewData){previewFrame=Number(button.dataset.previewFrame);renderComparison(previewData,true);}
};
$("preview-cards").onclick=(e)=>{
  if(e.target.closest("[data-preview-adjust]")){
    $("preview-config").open=true;
    $("preview-dialog").scrollTop=0;
    return;
  }
  const button=e.target.closest("[data-preview-apply]");
  if(button) busy(button,async()=>{
    await api("/previews/"+button.dataset.previewApply+"/apply","POST");
    toast("Conversión completa añadida con el perfil seleccionado");
    $("preview-dialog").close();await refresh();show("activity");
  });
};
$("preview-back").onclick = () => {
  const target = previewReturn;
  const dialog = $("preview-dialog");
  if (!target || !dialog.open) return;
  previewOpenRevision++;
  if (target.dialogId === "file-detail-dialog") openFileDetail(target.path, dialog);
  else openLibrary(target.id, dialog, target.tab);
  const previous = $(target.dialogId);
  if (previous.open) previous.scrollTop = target.scrollTop;
  else dialog.close();
};
$("close-preview").onclick=()=>$("preview-dialog").close();
$("preview-dialog").addEventListener("close",()=>{if (!$("preview-dialog").open) clearPreview();});
globalThis.addEventListener?.("pagehide",()=>{
  if (previewGroup) fetch("/api/previews/"+encodeURIComponent(previewGroup),{method:"DELETE",keepalive:true}).catch(()=>{});
});
setInterval(refreshPreview,2500);
let libraryData = { items: [], summary: {} },
  libraryList = false,
  libraryJob = null,
  libraryModalGroup = null,
  loadingLibrary = false,
  librarySignature = "";
async function loadLibrary(refresh=false) {
  if (loadingLibrary) return;
  const language = uiLanguage();
  loadingLibrary = true;
  try {
    const data = await api("/library"+(refresh?"?refresh=true":""));
    if (language !== uiLanguage()) return;
    libraryData = data;
    renderLibrary();
    if (libraryJob && $("library-dialog").open) {
      const group = data.items.find(item => item.id === libraryJob.id || item.versions.some(v => v.id === libraryJob.id));
      const current = group && [group, ...group.versions].find(item => item.id === libraryJob.id);
      if (current && JSON.stringify(current.metadata) !== JSON.stringify(libraryJob.metadata)) {
        libraryJob = current;
        libraryModalGroup = group;
        $("library-detail-title").textContent = current.metadata.title;
        renderLibraryMetadata(current);
      }
    }
  } catch (e) {
    toast(e.message, true);
  } finally {
    loadingLibrary = false;
    if (language !== uiLanguage()) loadLibrary();
  }
}
globalThis.addEventListener?.("hwencoderx-language", () => {
  if (currentView === "library" || $("library-dialog").open) loadLibrary();
  if (currentView === "files") renderFiles();
  if (state) renderState();
});
const libraryCategories={movie:"Películas",tv:"Series",documentary:"Documentales",personal:"Vídeos personales"};
let librarySeriesKey=null, librarySeason=null;
function libraryCategory(item) {
  return item.metadata.category || (item.metadata.media_type==="tv"?"tv":"movie");
}
function isLibraryEpisode(item) {
  return item.metadata.media_type==="tv" && item.metadata.episode!=null;
}
function seriesKey(item) {
  if (item.metadata.tmdb_id) return libraryCategory(item) + "|tmdb|" + item.metadata.tmdb_id;
  const title=item.metadata.title.normalize("NFD").replace(/[\u0300-\u036f]/g,"").toLowerCase().replace(/[^a-z0-9]+/g," ").trim();
  return libraryCategory(item)+"|"+title+"|"+(item.metadata.year||"");
}
function episodeNumber(m) {
  return `S${String(m.season??0).padStart(2,"0")}E${String(m.episode??0).padStart(2,"0")}`;
}
function artworkMarkup(url) {
  return icon("film")+(url?`<img src="${esc(url)}" alt="" loading="lazy">`:"");
}
function libraryCard(item, episode=false) {
  const m=item.metadata, category=libraryCategory(item);
  const title=episode?(m.episode_title||episodeNumber(m)):m.title;
  const subtitle=[episode?(m.episode_title?episodeNumber(m):null):m.year,episode&&m.aired?m.aired:null].filter(Boolean).join(" · ");
  const personal=category==="personal", artwork=episode?item.still||item.artwork:personal||item.has_poster?item.artwork:null;
  const saving=item.reduction>0?`−${item.reduction_percent} % · ${size(item.reduction)}`:item.reduction<0?`+${Math.abs(item.reduction_percent)} % · ${size(-item.reduction)}`:"";
  const savingLabel=saving?`${saving} ${item.reduction>0?"menos":"más"}`:"";
  return `<button class="media-card ${episode?"media-card-landscape":personal?"media-card-personal":""}" data-library-id="${esc(item.id)}" title="${esc(title)}" data-i18n-ignore-title>
    <div class="media-artwork">${artworkMarkup(artwork)}${!item.available?`<span class="media-status">NO DISPONIBLE</span>`:""}</div>
    <div class="media-copy"><h3 data-i18n-ignore>${esc(title)}</h3><p>${esc(subtitle)}</p>
    <small class="media-card-detail ${item.reduction>0?"media-reduction":""}" title="${esc(savingLabel)}" aria-label="${esc(savingLabel)}">${esc(saving)}</small></div>
  </button>`;
}
function seriesCard(key,episodes) {
  const first=episodes.find(i=>i.has_poster&&i.artwork)||episodes[0], m=first.metadata;
  const seasons=new Set(episodes.map(i=>i.metadata.season)).size;
  const detail=`${seasons} ${seasons===1?"temporada":"temporadas"} · ${episodes.length} ${episodes.length===1?"episodio":"episodios"}`;
  return `<button class="media-card" data-library-series="${esc(key)}" title="${esc(m.title)}" data-i18n-ignore-title><div class="media-artwork">${artworkMarkup(first.has_poster?first.artwork:null)}</div>
    <div class="media-copy"><h3 data-i18n-ignore>${esc(m.title)}</h3><p>${esc(m.year||"")}</p><small class="media-card-detail" title="${esc(detail)}" aria-label="${esc(detail)}">${seasons} temp. · ${episodes.length} ep.</small></div></button>`;
}
function sortedLibraryItems(items,sort) {
  if (sort==="saving") return items.sort((a,b)=>(b.reduction||0)-(a.reduction||0));
  if (sort==="title") return items.sort((a,b)=>a.metadata.title.localeCompare(b.metadata.title,uiLanguage()));
  return items;
}
function seasonLabel(season) {
  return season===0?"Especiales":`Temporada ${season}`;
}
function seasonCard(season, episodes) {
  const first=episodes.find(i=>i.season_artwork)||episodes.find(i=>i.has_poster&&i.artwork)||episodes[0];
  const cover=first.season_artwork||(first.has_poster?first.artwork:null);
  const count=new Set(episodes.map(i=>i.metadata.episode)).size;
  return `<button type="button" class="media-card season-card" data-library-season="${season}" title="${esc(seasonLabel(season))}">
    <div class="media-artwork">${artworkMarkup(cover)}<span class="season-count">${count}</span></div>
    <div class="media-copy"><h3>${esc(seasonLabel(season))}</h3><p>${count} ${count===1?"episodio":"episodios"}</p></div></button>`;
}
function renderSeries(items) {
  const episodes=items.filter(i=>isLibraryEpisode(i)&&seriesKey(i)===librarySeriesKey);
  if (!episodes.length) {librarySeriesKey=null;librarySeason=null;return null;}
  const m=episodes[0].metadata, seasons=[...new Set(episodes.map(i=>i.metadata.season??0))].sort((a,b)=>a-b);
  if (!seasons.includes(librarySeason)) librarySeason=null;
  const title=esc(m.title)+(m.year?" ("+esc(m.year)+")":"");
  const seasonItems=season=>episodes.filter(i=>(i.metadata.season??0)===season).sort((a,b)=>a.metadata.episode-b.metadata.episode);
  const heading=`<div class="library-series-heading"><button type="button" class="button secondary" ${librarySeason===null?"data-library-back":"data-library-back-season"}>${librarySeason===null?"Volver a la biblioteca":"Volver a temporadas"}</button><h2 data-i18n-ignore>${title}</h2><h3>${librarySeason===null?"Temporadas":esc(seasonLabel(librarySeason))}</h3></div>`;
  return heading+(librarySeason===null?seasons.map(season=>seasonCard(season,seasonItems(season))).join(""):seasonItems(librarySeason).map(i=>libraryCard(i,true)).join(""));
}
function renderCatalogProgress() {
  const progress=libraryData.catalog_refresh||{}, running=progress.state==="running";
  const button=$("refresh-library"), status=$("library-catalog-progress");
  button.textContent=state.catalog_configured?"Actualizar metadatos":"Actualizar";
  button.disabled=running;
  status.hidden=!progress.state||progress.state==="idle";
  status.textContent=running?`Identificando archivos · ${progress.completed||0} de ${progress.total||0}`:
    progress.state==="error"?progress.detail||"No se pudieron actualizar los metadatos":
    progress.total?`${progress.matched} fichas actualizadas · ${progress.total-progress.matched} pendientes de revisión`:"";
  if (!status.textContent) status.hidden=true;
}
function renderLibrary() {
  renderCatalogProgress();
  const q = $("library-search").value.toLowerCase(), kind=$("library-kind").value||"all", sort=$("library-sort").value;
  const sum=libraryData.summary;
  $("library-summary").innerHTML=
    `<div><small>VÍDEOS COMPLETOS</small><b>${sum.count||0}</b></div><div><small>${sum.reduction_bytes<0?"INCREMENTO NETO":"REDUCCIÓN NETA"}</small><b>${size(Math.abs(sum.reduction_bytes||0))}</b></div><div><small>SALIDAS GENERADAS</small><b>${size(sum.output_bytes||0)}</b></div><p>Originales conservados.<br>La reducción es ahorro potencial; no se ha liberado espacio.</p>`;
  const available=libraryData.items.filter(i=>i.kind!=="sample" && (kind==="missing"?!i.available:i.available));
  const items=sortedLibraryItems(available.filter(i=>{
    const category=libraryCategory(i);
    const matches=`${i.metadata.title} ${i.metadata.episode_title||""} ${i.source}`.toLowerCase().includes(q);
    return matches&&(kind==="all"||kind==="missing"||(kind==="unmatched"&&i.metadata_status!=="matched"&&category!=="personal")||category===kind);
  }),sort);
  let html=librarySeriesKey?renderSeries(available):null;
  if (html===null) {
    html=Object.entries(libraryCategories).map(([category,label])=>{
      const categoryItems=items.filter(i=>libraryCategory(i)===category);
      if (!categoryItems.length) return "";
      const series=new Map();
      for (const item of categoryItems.filter(isLibraryEpisode)) {
        const key=seriesKey(item);
        if (!series.has(key)) series.set(key,[]);
        series.get(key).push(item);
      }
      const rendered=new Set();
      const cards=categoryItems.map(item=>{
        if (!isLibraryEpisode(item)) return libraryCard(item);
        const key=seriesKey(item);
        if (rendered.has(key)) return "";
        rendered.add(key);
        return seriesCard(key,series.get(key));
      }).join("");
      return `<h2 class="library-group-title">${label}</h2>${cards}`;
    }).join("")||empty("Todavía no hay resultados","Los vídeos procesados aparecerán aquí.");
  }
  if (html!==librarySignature) {
    $("library-items").innerHTML=html;
    librarySignature=html;
  }
  $("library-items").classList.toggle("list-view",libraryList);
}
function perceptualText(resolved) {
  if (resolved?.perceptual_audio_only) return "Se conservó el vídeo original y se filtró el audio.";
  if (resolved?.perceptual_skipped) return "Calidad habitual · Resolución original inferior a la pantalla seleccionada";
  const p = resolved?.perceptual, selected = p?.selected;
  if (!selected) return "";
  const resolution = selected.resolution === "original" ? "Resolución original" : selected.resolution + "p";
  const number = value => Number.isFinite(value) ? value.toLocaleString(uiLanguage(), { maximumFractionDigits: 2 }) : "—";
  const loss = (measured, target, label) => Number.isFinite(measured) && Number.isFinite(target)
    ? `${label} · ${number(measured)} puntos de pérdida (máx. ${number(target)})`
    : "";
  const status = selected.passed === false ? "Pérdida perceptual superior al objetivo de calidad" :
    selected.passed === true ? "Calidad dentro del objetivo" : "";
  return [
    status,
    Number.isFinite(p.initial_quality) && Number.isFinite(resolved.value) ? `Valor de calidad inicial → final ${p.initial_quality} → ${resolved.value}` : "",
    p.target_reference_ceiling ? `Pérdida real ${number(selected.worst_drop)} puntos · Objetivo VMAF ${number(p.display_target_score)}` : loss(selected.worst_drop, p.target_drop, "Escena más exigente"),
    loss(selected.goal_worst_p95_drop ?? selected.worst_p95_drop, p.target_p95_drop, "Margen en los peores fotogramas"),
    `VMAF original → resultado ${number(selected.reference)} → ${number(selected.score)}`,
    p.range, resolution, `${p.scene_count} ${p.scene_count === 1 ? "muestra" : "muestras"}`,
    p.size_scope === "sampled_scenes" && p.scene_offsets_seconds?.length ? "Posiciones aproximadas · " + p.scene_offsets_seconds.map(previewClock).join(", ") : "",
    `${number(p.seconds)} s`
  ].filter(Boolean).join(" · ");
}
let libraryTab="info";
function setLibraryTab(tab) {
  libraryTab=tab==="process"?"process":"info";
  for (const name of ["info","process"]) {
    const active=name===libraryTab;
    const panel=$("library-"+name+"-panel");
    panel.hidden=!active;
    if (active) {
      panel.scrollTop=0;
      if (name==="info") $("library-info-body").scrollTop=0;
    }
    const button=$("library-tab-"+name);
    button.classList.toggle("active",active);
    button.setAttribute?.("aria-selected",String(active));
    button.tabIndex=active?0:-1;
  }
  if (libraryTab==="process" && libraryJob) requestBitrates(libraryJob);
}
function libraryDate(value) {
  if (!/^\d{4}-\d{2}-\d{2}$/.test(value||"")) return "";
  const date=new Date(value+"T00:00:00Z");
  return Number.isNaN(date.getTime())?"":new Intl.DateTimeFormat(uiLanguage(),{dateStyle:"long",timeZone:"UTC"}).format(date);
}
function libraryDisplayName(code,type) {
  if (!code) return "";
  try {return new Intl.DisplayNames([uiLanguage()],{type}).of(code)||code;} catch {return code;}
}
function libraryCast(j) {
  const cast=j.metadata.cast||[];
  if (!cast.length) return "";
  return `<section class="library-cast-section"><h3>Reparto</h3><div class="library-cast-grid" aria-label="Reparto de ${esc(j.metadata.title)}">${cast.map((actor,index)=>{
    const initials=actor.name.trim().split(/\s+/).slice(0,2).map(part=>Array.from(part)[0]).join("");
    const url=actor.profile_path?`/api/library/${encodeURIComponent(j.id)}/cast/${index}`:null;
    return `<article class="library-cast-card" data-i18n-ignore><div class="library-cast-photo"><span aria-hidden="true">${esc(initials)}</span>${url?`<img src="${esc(url)}" alt="" loading="lazy" decoding="async">`:""}</div><h4 title="${esc(actor.name)}">${esc(actor.name)}</h4>${actor.role?`<p title="${esc(actor.role)}">${esc(actor.role)}</p>`:""}</article>`;
  }).join("")}</div></section>`;
}
function renderLibraryMetadata(j) {
  const m=j.metadata, personal=libraryCategory(j)==="personal";
  const episode=isLibraryEpisode(j), rating=episode?m.episode_rating??m.rating:m.rating;
  const votes=episode&&m.episode_rating!=null?m.episode_vote_count:m.vote_count;
  const duration=m.runtime?m.runtime+" min":j.info.output?.duration?Math.round(j.info.output.duration/60)+" min":"";
  const tags=[m.year,duration,translate(libraryCategories[libraryCategory(j)])].filter(Boolean);
  const trailer=episode?m.episode_trailer_url||m.trailer_url:m.trailer_url;
  const safeTrailer=typeof trailer==="string"&&/^https:\/\/www\.youtube\.com\/watch\?v=[A-Za-z0-9_-]{11}$/.test(trailer);
  const trailerLink=$("library-trailer");
  trailerLink.hidden=personal||!safeTrailer;
  if (!trailerLink.hidden) trailerLink.href=trailer;
  else trailerLink.removeAttribute?.("href");
  const facts=[
    ["Título original",m.original_title&&m.original_title!==m.title?m.original_title:""],
    [episode?"Emisión":"Estreno",libraryDate(episode?m.aired:m.premiered)],
    ["País",(m.country_codes||[]).map(code=>libraryDisplayName(code,"region")).join(", ")],
    ["Idioma original",libraryDisplayName(m.original_language,"language")],
    ["Dirección",(m.directors||[]).join(", ")],
    ["Creación",(m.creators||[]).join(", ")],
    ["Productoras",(m.studios||[]).join(", ")]
  ].filter(([,value])=>value);
  const artwork=episode?j.still||j.artwork:personal||j.has_poster?j.artwork:null;
  const episodeLandscape=episode&&(j.still||!j.has_poster);
  const pendingDisc = j.settings?._iso?.action === "convert" && j.metadata_status === "unmatched";
  $("library-metadata").innerHTML=`<div class="library-info-overview ${episodeLandscape?"library-episode-overview":personal?"library-personal-overview":""}">
      <div class="library-info-artwork ${episodeLandscape?"episode":personal?"personal":""}">${artworkMarkup(artwork)}</div>
      <div class="library-info-copy">
        ${pendingDisc ? '<p class="library-episode-title">Identificación pendiente · Revisa la ficha de este título</p>' : ""}
        ${episode?`<p class="library-episode-title" data-i18n-ignore>${esc(episodeNumber(m))}${m.episode_title?" · "+esc(m.episode_title):""}</p>`:""}
        <p class="library-info-tags">${tags.map(esc).join(" · ")}</p>
        ${!personal&&Number.isFinite(rating)&&rating>0?`<div class="library-rating"><span aria-hidden="true">★</span><strong>${comparisonNumber(rating,1)}</strong><span class="library-rating-scale"> / 10</span>${m.provider?`<small>${esc(m.provider)}${votes>0?` · ${votes.toLocaleString(uiLanguage())} votos`:""}</small>`:""}</div>`:""}
        ${!personal&&m.genres?.length?`<div class="library-genres" data-i18n-ignore>${m.genres.map(genre=>`<span>${esc(genre)}</span>`).join("")}</div>`:""}
        ${!personal&&m.tagline?`<p class="library-tagline" data-i18n-ignore>${esc(m.tagline)}</p>`:""}
        ${!personal&&m.plot?`<section class="library-synopsis"><h3>Sinopsis</h3><p class="library-plot" data-i18n-ignore>${esc(m.plot)}</p></section>`:""}
        ${!personal&&facts.length?`<dl class="library-info-facts">${facts.map(([label,value])=>`<div><dt>${esc(label)}</dt><dd>${esc(value)}</dd></div>`).join("")}</dl>`:""}
      </div>
    </div>${personal?"":libraryCast(j)}`;
}
$("library-tab-info").onclick=()=>setLibraryTab("info");
$("library-tab-process").onclick=()=>setLibraryTab("process");
for (const tab of ["info","process"]) {
  $("library-tab-"+tab).addEventListener("keydown",event=>{
    if (event.key==="ArrowLeft"||event.key==="ArrowRight") {
      event.preventDefault();
      const next=tab==="info"?"process":"info";
      setLibraryTab(next);
      $("library-tab-"+next).focus();
    }
  });
}
function openLibrary(ident, sourceDialog = null, tab = "info", detailGroup = null) {
  const contains = group => group && (group.id === ident || group.versions.some(v => v.id === ident));
  const group = detailGroup || libraryData.items.find(contains) || (contains(libraryModalGroup) ? libraryModalGroup : null);
  if (!group) return;
  libraryJob = [group, ...group.versions].find(i => i.id === ident);
  if (!libraryJob) return;
  libraryModalGroup = group;
  const j = libraryJob,
    m = j.metadata,
    r = j.resolved || {};
  $("library-detail-title").textContent = m.title;
  renderLibraryMetadata(j);
  const original=j.info||{}, output=original.output||{}, settings=j.settings||{};
  const operation = r.video_processing === "copy" ? "copy" : settings.operation;
  const finalStreams=output.streams||[];
  const describeTracks=kind=>finalStreams.filter(stream=>stream.codec_type===kind).map(stream=>{
    const flags=[];
    if (stream.disposition?.default) flags.push("predeterminado");
    if (stream.disposition?.forced) flags.push("forzado");
    return `${(stream.codec_name||"?").toUpperCase()} (${[stream.tags?.language||"sin idioma",...flags].map(translate).join(" · ")})`;
  });
  const removedTracks=kind=>Math.max(0,(original.streams||[]).filter(s=>s.codec_type===kind).length-finalStreams.filter(s=>s.codec_type===kind).length);
  const trackDetails=(kind,title)=>{
    const tracks=describeTracks(kind), removed=removedTracks(kind);
    const note=[kind==="audio"&&tracks.length?"Copia sin transcodificar":null,removed?`${removed} ${kind==="audio"?"excluida(s)":"excluido(s)"}`:null].filter(Boolean).join(" · ");
    return `<div class="processing-track"><h4>${title}</h4>${output.streams?tracks.length?`<ul>${tracks.map(t=>`<li>${esc(t)}</li>`).join("")}</ul>`:"<p>Sin pistas</p>":"<p>Sin datos registrados</p>"}${output.streams&&note?`<small>${esc(note)}</small>`:""}</div>`;
  };
  const codecName=codec=>({h264:"H.264",hevc:"HEVC",av1:"AV1"})[codec]||codec?.toUpperCase()||"—";
  const range=info=>info.hdr10plus?info.hdr==="Dolby Vision"?"Dolby Vision + HDR10+":"HDR10+":info.hdr||"—";
  const resolution=info=>info.width&&info.height?`${info.width} × ${info.height}`:"—";
  const depth=info=>info.bit_depth?`${info.bit_depth} bits`:"—";
  const fps=info=>info.fps?`${comparisonNumber(info.fps,3)} FPS`:"—";
  const extension=path=>path?.split(".").pop()?.toUpperCase()||"—";
  const outputCodec=output.codec||(settings.operation&&settings.operation!=="convert"?original.codec:settings.codec);
  const videoRows=[
    ["Códec",codecName(original.codec),codecName(outputCodec)],
    ["Resolución",resolution(original),resolution(output)],
    ["Rango dinámico",range(original),outputLabel(settings,original)||"—"],
    ["Profundidad",depth(original),depth({...output,bit_depth:output.bit_depth||r.bit_depth})],
    ["Fotogramas",fps(original),fps(output)],
    ["Contenedor",extension(j.source),(settings.container||extension(j.output)).toUpperCase()]
  ];
  const profile=[r.label||qualityLabels[settings.quality_mode]||"Manual",r.nvenc_preset?.toUpperCase(),r.value!=null?`valor ${r.value}`:r.bitrate?`VBR ${comparisonNumber(r.bitrate/1e6)} Mbps`:null].filter(Boolean).join(" · ");
  const limit=verifiedLimitText(j)||(settings.limit_mode&&settings.limit_mode!=="none"?"Sin verificación registrada":"Desactivado");
  const processRows=[
    ["Operación",{copy:"Copia directa",recompress:"Recompresión",convert:"Conversión"}[operation]||"Conversión"],
    ["Perfil",profile],
    ["GPU",jobGpu(j)||"—"],
    ["Motor",j.backend?.toUpperCase()||"—"],
    ["Objetivo de compresión",limit],
    ["Regla de conversión",settings._rule_name||"Sin regla registrada"]
  ];
  if (r.iso_size_notice) processRows.push(["Resultado",r.iso_size_notice]);
  if (r.skipped_tracks) processRows.push(["Audio y subtítulos",r.skipped_tracks]);
  if (r.iso_analysis_fallback) processRows.push(["Análisis perceptual","Se aplicó Priorizar calidad sin una medición completa."]);
  const factRows=items=>items.map(([label,value])=>`<dt>${esc(label)}</dt><dd>${esc(value)}</dd>`).join("");
  const measured=original.performance || {};
  const performanceRows=operation === "copy" ? [] : [
    ["Tiempo de codificación", finiteMetric(measured.encode_seconds) !== null ? previewClock(measured.encode_seconds) : null],
    ["FPS medios de codificación", finiteMetric(measured.average_fps) !== null ? `${metricText(measured.average_fps)} FPS` : null],
    ["Fotogramas codificados", finiteMetric(measured.frames) !== null ? metricText(measured.frames,0) : null],
  ].filter(([,value])=>value!==null);
  const performanceMarkup=performanceRows.length ? `<details class="processing-paths"><summary>Rendimiento de codificación</summary><dl class="processing-settings">${factRows(performanceRows)}</dl></details>` : "";
  const savingsRows=Object.entries({video:"Vídeo",audio:"Audio",subtitle:"Subtítulos"}).map(([kind,label])=>{
    const bytes=original.stream_savings?.[kind];
    if (!bytes) return `<tr><th scope="row">${label}</th><td colspan="3" class="processing-unmeasured">Sin datos registrados</td></tr>`;
    return `<tr><th scope="row">${label}</th><td>${size(bytes.input)}</td><td>${size(bytes.output)}</td><td class="${bytes.reduction>0?"processing-positive":""}">${bytes.reduction<0?"+":"−"}${size(Math.abs(bytes.reduction))}</td></tr>`;
  }).join("");
  const versions=[group,...group.versions];
  const versionsMarkup=versions.length>1?`<details class="result-versions processing-paths"><summary>Versiones conservadas (${versions.length})</summary>${versions.map(v=>`<button class="text-button" data-version="${esc(v.id)}">${esc(qualityLabels[v.settings.quality_mode]||"Manual")} · ${esc(jobGpu(v)||v.backend||"GPU")} · ${size(v.output_size)}${v.id===j.id?" · seleccionada":""}</button>`).join("")}</details>`:"";
  const reductionLabel=j.reduction>0?"Ahorro":j.reduction<0?"Incremento":"Variación";
  const percent=Number.isFinite(j.reduction_percent)?`${comparisonNumber(Math.abs(j.reduction_percent),1)} %`:"—";
  const perceptual=(["balanced","quality","compression"].includes(settings.quality_mode||"balanced") && !(settings.perceptual||settings.perceptual_trial||settings._fixed_perceptual))?"":perceptualText(r);
  $("library-detail").innerHTML=`<div class="processing-body">
    <div class="processing-status"><span class="job-badge completed">${operation === "copy" ? "Copia verificada" : operation === "recompress" ? "Recompresión verificada" : "Conversión verificada"}</span><span>${j.finished&&j.started?`Tiempo · ${previewClock(j.finished-j.started)}`:"Tiempo · —"}</span></div>
    <div class="processing-summary"><div><small>Original</small><strong>${size(j.input_size)}</strong></div><div><small>Resultado</small><strong>${size(j.output_size)}</strong></div><div class="${j.reduction>0?"processing-positive":""}"><small>${reductionLabel}</small><strong>${size(Math.abs(j.reduction||0))}</strong><span>${percent}</span></div></div>
    <div class="processing-grid">
      <section class="processing-panel"><h3>Vídeo</h3><table class="processing-table"><thead><tr><th scope="col">Propiedad</th><th scope="col">Original</th><th scope="col">Resultado</th></tr></thead><tbody>${videoRows.map(([label,a,b])=>`<tr><th scope="row">${esc(label)}</th><td>${esc(a)}</td><td>${esc(b)}</td></tr>`).join("")}<tr><th scope="row">Bitrate</th><td id="library-bitrate-original-${esc(j.id)}">${esc(comparisonBitrate(j,"original"))}</td><td id="library-bitrate-result-${esc(j.id)}">${esc(comparisonBitrate(j,"result"))}</td></tr></tbody></table></section>
      <section class="processing-panel"><h3>Ajustes aplicados</h3><dl class="processing-settings">${factRows(processRows)}</dl>${perceptual?`<details class="processing-perceptual"><summary>Análisis perceptual</summary><p>${esc(perceptual)}</p></details>`:""}</section>
      <section class="processing-panel"><h3>Ahorro por tipo de pista</h3><table class="processing-table processing-savings"><thead><tr><th scope="col">Pista</th><th scope="col">Original</th><th scope="col">Resultado</th><th scope="col">Variación</th></tr></thead><tbody>${savingsRows}</tbody></table></section>
      <section class="processing-panel"><h3>Pistas de salida</h3>${trackDetails("audio","Audio")}${trackDetails("subtitle","Subtítulos")}</section>
    </div>
    ${performanceMarkup}
    <details class="processing-paths"><summary>Archivos</summary><dl class="processing-settings">${factRows([["Entrada",j.source],["Salida",j.output||"—"]])}</dl></details>
    ${versionsMarkup}
  </div><div class="result-actions">${j.available?`<a class="button secondary" href="/api/library/${esc(j.id)}/video">Descargar archivo</a>`:""}<button class="button secondary" id="library-reconvert">Procesar nuevamente</button><button class="button secondary" data-library-preview="${esc(j.source)}">Probar ajustes</button></div>`;
  $("library-detail").onclick = (e) => {
    const preview = e.target.closest("[data-library-preview]");
    if (preview) {
      const current = libraryJob.id;
      $("library-detail-title").focus({preventScroll:true});
      busy(preview, () => openPreview(preview.dataset.libraryPreview, $("library-dialog"), () => libraryJob?.id === current));
      return;
    }
    const button = e.target.closest("[data-version]");
    if (button) openLibrary(button.dataset.version,null,"process",libraryModalGroup);
  };
  $("library-reconvert").onclick = () =>
    busy($("library-reconvert"), async () => {
      await api(`/jobs/${j.id}/reconvert`, "POST");
      $("library-dialog").close();
      show("activity");
      await refresh();
      toast(
        "Nueva conversión en cola. Los resultados anteriores se conservan.",
      );
    });
  $("catalog-query").value = m.title;
  $("catalog-year").value = m.year || "";
  $("catalog-type").value = m.media_type || "movie";
  $("catalog-season").value = m.season ?? "";
  $("catalog-episode").value = m.episode ?? "";
  $("catalog-results").innerHTML = "";
  $("catalog-tools").open = false;
  const exportable=j.metadata_status==="matched"||libraryCategory(j)==="personal";
  $("library-export").disabled=!exportable||!j.available;
  $("library-organize").disabled=!j.available;
  $("library-export-note").textContent=exportable?"":"Identifica el vídeo para exportar su ficha.";
  $("catalog-config-note").hidden=Boolean(state.catalog_configured);
  $("catalog-search-button").disabled=!state.catalog_configured;
  $("catalog-ai").hidden=!state.ai_configured||!state.settings.metadata||!state.catalog_configured;
  setLibraryTab(tab);
  presentModal("library-dialog", "library-detail-title", sourceDialog);
}
async function searchCatalog(useAI = false) {
  if (!libraryJob) return;
  $("catalog-results").textContent = "Buscando…";
  const data = await api(`/library/${libraryJob.id}/search`, "POST", {
    query: $("catalog-query").value,
    media_type: $("catalog-type").value,
    year: $("catalog-year").value ? Number($("catalog-year").value) : null,
    use_ai: useAI,
  });
  $("catalog-query").value = data.query;
  $("catalog-results").innerHTML = data.results.length
    ? data.results
        .map(
          (r) =>
            `<button class="catalog-candidate" data-match="${r.id}" data-type="${r.media_type}"><b data-i18n-ignore>${esc(r.title)} ${esc(r.year)}</b><span data-i18n-ignore>${esc(r.plot.slice(0, 240))}</span><small>Confirmar esta ficha · TMDB ${r.id}</small></button>`,
        )
        .join("")
    : "No se encontraron coincidencias. Revisa el título, tipo o año.";
}
$("refresh-library").onclick = () => busy($("refresh-library"),async()=>{
  await loadLibrary(true);
  if (state.catalog_configured) {
    libraryData.catalog_refresh=await api("/library/identify","POST",{});
    renderCatalogProgress();
  }
});
function resetLibraryNavigation() {
  librarySeriesKey=null;librarySeason=null;
  renderLibrary();
}
$("library-search").oninput = resetLibraryNavigation;
$("library-kind").onchange = resetLibraryNavigation;
$("library-sort").onchange = renderLibrary;
$("library-layout").onclick = () => {
  libraryList = !libraryList;
  $("library-layout").textContent = libraryList
    ? "Vista de carátulas"
    : "Vista de lista";
  $("library-layout").setAttribute("aria-pressed", String(libraryList));
  renderLibrary();
};
$("library-items").onclick = (e) => {
  if(e.target.closest("[data-library-back-season]")) {librarySeason=null;renderLibrary();return;}
  if(e.target.closest("[data-library-back]")) {resetLibraryNavigation();return;}
  const series=e.target.closest("[data-library-series]");
  if(series) {librarySeriesKey=series.dataset.librarySeries;librarySeason=null;renderLibrary();return;}
  const season=e.target.closest("[data-library-season]");
  if(season) {librarySeason=Number(season.dataset.librarySeason);renderLibrary();return;}
  const b = e.target.closest("[data-library-id]");
  if (b) openLibrary(b.dataset.libraryId);
};
$("library-items").addEventListener("error",event=>{if(event.target.tagName==="IMG")event.target.hidden=true;},true);
$("library-metadata").addEventListener("error",event=>{if(event.target.tagName==="IMG")event.target.hidden=true;},true);
$("close-library").onclick = () => $("library-dialog").close();
$("gpu-capabilities-help").onclick = () => $("gpu-help-dialog").showModal();
$("close-gpu-help").onclick = () => $("gpu-help-dialog").close();
$("catalog-search-form").onsubmit = (e) => {
  e.preventDefault();
  busy(e.submitter, () => searchCatalog());
};
$("catalog-ai").onclick = () =>
  busy($("catalog-ai"), () => searchCatalog(true));
$("catalog-results").onclick = (e) => {
  const b = e.target.closest("[data-match]");
  if (b)
    busy(b, async () => {
      const id = libraryJob.id;
      await api(`/library/${id}/match`, "POST", {
        id: Number(b.dataset.match),
        media_type: b.dataset.type,
        season: $("catalog-season").value
          ? Number($("catalog-season").value)
          : null,
        episode: $("catalog-episode").value
          ? Number($("catalog-episode").value)
          : null,
      });
      await loadLibrary();
      openLibrary(id);
      toast("Ficha y carátula actualizadas");
    });
};
$("library-export").onclick = () =>
  busy($("library-export"), async () => {
    const r = await api(`/library/${libraryJob.id}/export`, "POST");
    toast("Metadatos exportados: " + r.file);
  });
$("catalog-personal").onclick = () => busy($("catalog-personal"),async()=>{
  if (!libraryJob) return;
  const id=libraryJob.id;
  await api(`/library/${id}/personal`,"POST",{
    title:$("catalog-query").value,
    year:$("catalog-year").value?Number($("catalog-year").value):null
  });
  await loadLibrary();openLibrary(id);
  toast("Ficha personal guardada");
});
$("library-organize").onclick=()=>busy($("library-organize"),async()=>{
  if(!libraryJob) return;
  const id=libraryJob.id;
  const result=await api(`/library/${id}/organize`,"POST");
  await loadLibrary();openLibrary(id);
  toast("Salida organizada: "+result.path);
});
function renderProviderStatus() {
  const telegram = state.telegram || {};
  const status = (id, connected, text) => {
    $(id).textContent = text;
    $(id).classList.toggle("connected", Boolean(connected));
  };
  status("catalog-status", state.catalog_configured, state.catalog_configured ? "TMDB configurado" : "Configura el acceso a TMDB");
  $("catalog-settings").hidden = Boolean(state.catalog_configured);
  $("test-providers").hidden = !state.catalog_configured;
  status("ai-status", state.ai_configured, state.ai_configured ? "Proveedor configurado · " + (state.ai?.model || "IA") : "Proveedor pendiente de configurar");
  const flags = telegram.enabled ? "Avisos activos" : telegram.configured ? "Avisos desactivados" : "Bot pendiente de configurar";
  status("telegram-status", telegram.enabled, [flags, telegram.enabled && telegram.last].filter(Boolean).join(" · "));
  $("test-ai").disabled = !state.ai_configured;
  $("test-telegram").disabled = !telegram.configured;
  $("ai-key").placeholder = state.ai_configured ? "Deja en blanco para conservar la clave" : "";
  $("telegram-token").placeholder = telegram.configured ? "Deja en blanco para conservar el token" : "";
}
let modelRequest;
function showAIModels(models) {
  const select = $("ai-model-select");
  const current = $("ai-model").value.trim();
  const manual = !$("ai-model").hidden;
  const last = select.lastElementChild;
  while (select.children.length > 2) select.children[1].remove();
  if (current && !manual && !models.includes(current)) models = [current, ...models];
  for (const id of models) {
    const option = document.createElement("option");
    option.value = id;
    option.textContent = id;
    option.setAttribute("data-i18n-ignore", "");
    select.insertBefore(option, last);
  }
  if (manual) last.selected = true;
  else select.value = current;
}

function resetAIModels() {
  modelRequest?.abort();
  $("ai-model-status").textContent = "";
  $("refresh-models").disabled = false;
  showAIModels([]);
}

async function loadAIModels() {
  resetAIModels();
  const base = $("ai-base").value.trim().replace(/\/+$/, "");
  const key = $("ai-key").value.trim();
  const status = $("ai-model-status");
  if (!base || (!key && (!state.ai_configured || base !== state.ai?.base))) {
    status.textContent = "Introduce la URL y la clave de API para consultar los modelos.";
    return;
  }
  const controller = new AbortController();
  modelRequest = controller;
  $("refresh-models").disabled = true;
  status.textContent = "Consultando modelos…";
  try {
    const {models} = await api("/providers/ai/models", "POST", {base, key}, {signal: controller.signal});
    if (controller.signal.aborted) return;
    showAIModels(models);
    status.textContent = models.length ? "" : "No hay modelos disponibles. Introduce el nombre manualmente.";
  } catch {
    if (!controller.signal.aborted) {
      status.textContent = "No se pudo consultar la lista de modelos. Introduce el nombre manualmente.";
    }
  } finally {
    if (!controller.signal.aborted) $("refresh-models").disabled = false;
  }
}

$("ai-settings").ontoggle = () => {
  if ($("ai-settings").open) loadAIModels();
};
$("ai-base").oninput = resetAIModels;
$("ai-key").oninput = resetAIModels;
$("ai-key").onchange = loadAIModels;
$("refresh-models").onclick = loadAIModels;
$("ai-model-select").onchange = () => {
  const select = $("ai-model-select");
  const input = $("ai-model");
  input.hidden = select.selectedOptions[0] !== select.lastElementChild;
  if (input.hidden) input.value = select.value;
  else input.focus();
};

async function saveAI() {
  const base = $("ai-base").value.trim().replace(/\/+$/, "");
  const model = $("ai-model").value.trim();
  if (!base || !model) throw Error("Introduce la URL y el modelo de IA");
  await api("/providers/ai", "PUT", {base, model, key:$("ai-key").value.trim()});
  $("ai-key").value = "";
  $("ai-base").value = base;
  state.ai = {base, model};
  state.ai_configured = true;
  renderProviderStatus();
}
async function saveTelegram() {
  const chat_id = $("telegram-chat").value.trim();
  if (!chat_id) throw Error("Introduce el ID del chat de Telegram");
  state.telegram = await api("/providers/telegram", "PUT", {
    token:$("telegram-token").value.trim(), chat_id, enabled:$("telegram-enabled").checked,
    completed:$("telegram-completed").checked, incidents:$("telegram-incidents").checked,
    review:$("telegram-review").checked,
  });
  $("telegram-token").value = "";
  renderProviderStatus();
}
$("save-ai").onclick = () => busy($("save-ai"), async () => {
  await saveAI();
  toast("Proveedor de IA guardado");
});
$("save-telegram").onclick = () => busy($("save-telegram"), async () => {
  await saveTelegram();
  toast("Configuración de Telegram guardada");
});
$("test-ai").onclick = () => busy($("test-ai"), async () => {
  await api("/providers/ai/test", "POST");
  toast("Conexión con la IA verificada");
});
$("test-telegram").onclick = () => busy($("test-telegram"), async () => {
  const result = await api("/providers/telegram/test", "POST");
  toast(result.photo ? "Bienvenida con logo enviada" : "Bienvenida enviada sin imagen", !result.photo);
});
$("test-providers").onclick = () => busy($("test-providers"), async () => {
  const r = await api("/providers/test?catalog_only=1", "POST");
  toast(r.catalog.ok ? "TMDB conectado" : r.catalog.detail || "TMDB sin configurar", !r.catalog.ok);
});
$("save-catalog-key").onclick = () =>
  busy($("save-catalog-key"), async () => {
    if (!$("catalog-key").value.trim())
      throw Error("Introduce la clave de TMDB");
    await api("/providers/catalog", "PUT", {
      key: $("catalog-key").value.trim(),
    });
    $("catalog-key").value = "";
    await refresh();
    toast("Clave guardada en el servidor. Puedes comprobar la conexión.");
  });

// A bounded, browser-session history of real samples from /api/state.
let performanceHistory = [],
  performancePaused = false;
const gpuChartColors = [
  "chart-gpu-0",
  "chart-gpu-1",
  "chart-gpu-2",
  "chart-gpu-3",
  "chart-gpu-4",
  "chart-gpu-5",
  "chart-gpu-6",
  "chart-gpu-7",
];
const resourceGpuColors = [
  "chart-gpu-1",
  "chart-gpu-2",
  "chart-gpu-3",
  "chart-gpu-4",
  "chart-gpu-5",
  "chart-gpu-6",
  "chart-gpu-7",
  "chart-gpu-8",
];
const finiteMetric = (value) =>
  typeof value === "number" && Number.isFinite(value) ? value : null;
const metricText = (value, decimals = 1) =>
  finiteMetric(value) === null
    ? "—"
    : value.toLocaleString(uiLanguage(), { maximumFractionDigits: decimals });
function gpuLoad(device, processes, running) {
  const id = physicalId(device),
    own = processes.filter((p) => p.gpu_id === id);
  const global = finiteMetric(device.utilization_percent);
  const video = own.flatMap((p) =>
    ["Video", "Codificación", "Decodificación"]
      .map((key) => finiteMetric(p.engines?.[key]))
      .filter((v) => v !== null),
  );
  const active = own.length > 0 || running.some((j) => j.gpu_id === id);
  return {
    load: global ?? (video.length ? Math.max(...video) : active ? null : 0),
    global: global !== null,
  };
}
function performanceSnapshot(s) {
  const gpu = s.gpu;
  const running = s.jobs.filter((j) => j.state === "running");
  const live = s.performance?.live || [];
  const compatible = new Set(usableEngines(s).map(physicalId));
  const capacity = parallelCapacity(compatible.size);
  const devices = [
    ...new Map(
      [...(gpu.hardware?.devices || []), ...gpu.backends].map((d) => [
        physicalId(d),
        gpu.hardware?.devices?.find((h) => physicalId(h) === physicalId(d)) ||
          d,
      ]),
    ).values(),
  ];
  const perGpu = {},
    gpuLoads = {};
  for (const device of devices) {
    const id = physicalId(device);
    gpuLoads[id] = gpuLoad(device, gpu.processes || [], running);
    const active = running.filter((j) => j.gpu_id === id);
    const metrics = active.map((j) => live.find((p) => p.job_id === j.id));
    perGpu[id] = metrics.some((p) => finiteMetric(p?.fps) === null)
      ? null
      : metrics.reduce((sum, p) => sum + p.fps, 0);
  }
  const values = running.map((j) => live.find((p) => p.job_id === j.id));
  const total = values.some((p) => finiteMetric(p?.fps) === null)
    ? null
    : values.reduce((sum, p) => sum + p.fps, 0);
  const speed = values.some((p) => finiteMetric(p?.speed) === null)
    ? null
    : values.reduce((sum, p) => sum + p.speed, 0);
  return {
    devices,
    compatible,
    running,
    live,
    capacity,
    total,
    speed,
    perGpu,
    gpuLoads,
    system: s.performance?.system || {},
  };
}
function recordPerformance(s, snapshot) {
  if (performancePaused || !s.performance?.sampled_at) return;
  const t = s.performance.sampled_at * 1000;
  if (
    performanceHistory.length &&
    t <= performanceHistory[performanceHistory.length - 1].t
  )
    return;
  performanceHistory.push({
    t,
    total: snapshot.total,
    perGpu: snapshot.perGpu,
    gpuLoads: snapshot.gpuLoads,
    active: snapshot.running.length,
    capacity: snapshot.capacity,
    cpu: finiteMetric(snapshot.system.cpu_percent),
    ram:
      snapshot.system.memory_limit_mib > 0 &&
      snapshot.system.memory_used_mib != null
        ? (snapshot.system.memory_used_mib / snapshot.system.memory_limit_mib) *
          100
        : null,
  });
  performanceHistory = performanceHistory
    .filter((p) => p.t >= t - 300000)
    .slice(-180);
}
function lineChart(
  series,
  height = 178,
  integer = false,
  fixedMax = null,
  width = 800,
) {
  const left = 42,
    right = 10,
    top = 10,
    bottom = 27;
  const maxTime =
    performanceHistory[performanceHistory.length - 1]?.t || Date.now();
  const start = maxTime - 300000;
  const readings = series.flatMap((line) =>
    performanceHistory
      .map((p) => finiteMetric(line.value(p)))
      .filter((v) => v !== null),
  );
  const peak = Math.max(0, ...readings);
  const axisMax =
    fixedMax ??
    (integer
      ? Math.max(1, Math.ceil(peak))
      : Math.max(10, Math.ceil(peak / 10) * 10));
  const x = (t) =>
    left +
    Math.max(0, Math.min(1, (t - start) / 300000)) * (width - left - right);
  const y = (v) =>
    height -
    bottom -
    Math.max(0, Math.min(1, v / axisMax)) * (height - top - bottom);
  const ticks = integer
    ? [...new Set([0, Math.round(axisMax / 2), axisMax])]
    : [0, axisMax / 2, axisMax];
  const grid = ticks
    .map(
      (value) =>
        `<line class="grid-line" x1="${left}" x2="${width - right}" y1="${y(value)}" y2="${y(value)}"/><text x="${left - 7}" y="${y(value) + 4}" text-anchor="end">${metricText(value, 0)}</text>`,
    )
    .join("");
  const gaps = [];
  const paths = series
    .map((line) => {
      const segments = [];
      let current = [],
        last = null;
      for (const point of performanceHistory) {
        const val = finiteMetric(line.value(point));
        if (val === null || (last !== null && point.t - last > 10000)) {
          if (current.length) segments.push(current);
          current = [];
        }
        if (val !== null) current.push([x(point.t), y(val)]);
        last = point.t;
      }
      if (current.length) segments.push(current);
      // Draw missing intervals at the axis without treating them as readings.
      let previousEnd = left;
      for (const points of segments) {
        const firstX = points[0][0];
        if (firstX > previousEnd) gaps.push([previousEnd, firstX]);
        previousEnd = points[points.length - 1][0];
      }
      if (previousEnd < width - right) gaps.push([previousEnd, width - right]);
      return segments
        .map((points) =>
          points.length === 1
            ? `<circle class="${line.color}" cx="${points[0][0]}" cy="${points[0][1]}" r="3" fill="currentColor"/>`
            : `<polyline class="${line.color}" points="${points.map((p) => p.join(",")).join(" ")}"/>`,
        )
        .join("");
    })
    .join("");
  const missing = [];
  for (const [from, to] of gaps.sort((a, b) => a[0] - b[0])) {
    const last = missing[missing.length - 1];
    if (last && from <= last[1]) last[1] = Math.max(last[1], to);
    else missing.push([from, to]);
  }
  const baseline = missing.length ? `<path class="chart-missing" d="${missing.map(([from, to]) => `M ${from} ${y(0)} H ${to}`).join(" ")}"/>` : "";
  return `<svg viewBox="0 0 ${width} ${height}" preserveAspectRatio="none" aria-hidden="true">${grid}${baseline}${paths}${(width < 500 ? [0, 180, 300] : [0, 60, 120, 180, 240, 300]).map((seconds) => `<text x="${x(start + seconds * 1000)}" y="${height - 7}" text-anchor="${seconds === 0 ? "start" : seconds === 300 ? "end" : "middle"}">${seconds === 300 ? "Ahora" : `-${5 - seconds / 60} min`}</text>`).join("")}</svg>`;
}
function vitalRing(title, value, percent, note, accent = false, unit = "") {
  const valid = finiteMetric(percent),
    circumference = 2 * Math.PI * 36;
  const dash =
    valid === null
      ? 0
      : (Math.max(0, Math.min(100, valid)) * circumference) / 100;
  return `<div class="vital"><div class="vital-ring"><svg viewBox="0 0 84 84" aria-hidden="true"><circle class="ring-bg" cx="42" cy="42" r="36"/>${dash > 0 ? `<circle class="ring-fill${accent ? " accent" : ""}" cx="42" cy="42" r="36" transform="rotate(-90 42 42)" stroke-dasharray="${dash} ${circumference}"/>` : ""}</svg><strong>${esc(value)}${unit ? `<span class="vital-unit">${esc(unit)}</span>` : ""}</strong></div><b>${esc(title)}</b><small>${esc(note)}</small></div>`;
}
function gpuMemoryRing(label, used, total, kind) {
  const percent = finiteMetric(used) === null ? null : (100 * used) / total;
  const reading = percent === null ? "—" : `${metricText(percent, 0)}%`;
  const usedText = percent === null ? "—" : gpuMemorySize(used);
  return vitalRing(label, reading, percent, `${usedText} / ${gpuMemorySize(total)} · ${kind}`);
}
function renderActivityHardware(s, current) {
  const slots = gpuSlots(), busy = slots.filter(slot => slot.state === "busy").length;
  const usable = slots.filter(slot => ["idle", "busy"].includes(slot.state) && !gpuDisabled(slot.gpu_id)).length;
  $("activity-gpu-state").textContent = usable
    ? `${usable === 1 ? "1 GPU disponible" : `${usable} GPU disponibles`} · ${busy} en uso`
    : !s.gpu.checked_at ? "Comprobando GPU…" : slots.length && slots.every(slot => gpuDisabled(slot.gpu_id)) ? "Todas las GPU están reservadas" : "GPU no disponible";
  updateMarkup($("activity-gpu-devices"), slots.map(slot => {
    const id = slot.gpu_id, status = slotStatus(slot), label = gpuLabel(id);
    const jobBackends = current.running.filter(job => job.gpu_id === id).map(job => job.backend).filter(Boolean);
    const engines = [...new Set(jobBackends.length ? jobBackends : s.gpu.backends.filter(engine => physicalId(engine) === id).map(engine => engine.id))];
    const facts = [...engines.map(engine => engine.toUpperCase()), current.perGpu[id] > 0 ? metricText(current.perGpu[id]) + " FPS" : ""].filter(Boolean).join(" · ");
    if (status.key === "ready" && s.gpu.checked_at && !current.compatible.has(id) && !status.note) status.note = "Fuera del perfil";
    return `<article class="activity-gpu-device ${status.key}">
      <span class="activity-gpu-icon">${icon("chip")}</span>
      <div class="activity-gpu-name"><strong title="${esc(label)}">${esc(label)}</strong>${facts ? `<small>${esc(facts)}</small>` : ""}${slotDetail(status)}</div>
      <span class="activity-device-status"><i aria-hidden="true"></i>${status.text}</span>
    </article>`;
  }).join(""));
}
function renderPerformance(s) {
  const current = performanceSnapshot(s);
  recordPerformance(s, current);
  const ready = new Set(s.gpu.backends.map(physicalId));
  renderActivityHardware(s, current);
  if ($("view-gpu").hidden) return;
  $("performance-live").textContent = performancePaused
    ? "Gráficas en pausa"
    : "En directo · 2,5 s";
  $("throughput-kpis").innerHTML = [
    [metricText(current.total), "FPS totales"],
    [
      current.speed === null ? "—" : `${metricText(current.speed, 2)}×`,
      current.live.some((p) => p.speed_estimated)
        ? "Velocidad combinada (estimada)"
        : "Velocidad combinada",
    ],
    [current.running.length, "Trabajos en proceso"],
  ]
    .map(
      ([v, label]) =>
        `<div class="performance-kpi"><strong>${esc(v)}</strong><small>${esc(label)}</small></div>`,
    )
    .join("");
  const series = [
    { label: "Total", color: "chart-total", value: (p) => p.total },
    ...current.devices.map((d, i) => ({
      label: gpuLabel(physicalId(d), d.name || d.vendor),
      color: gpuChartColors[i % gpuChartColors.length],
      value: (p) => p.perGpu[physicalId(d)],
    })),
  ];
  $("throughput-chart").innerHTML = lineChart(
    series,
    178,
    false,
    null,
    $("throughput-chart").clientWidth || 800,
  );
  $("throughput-legend").innerHTML = series
    .map(
      (line) => `<span><i class="${line.color}"></i>${esc(line.label)}</span>`,
    )
    .join("") + '<span><i class="chart-missing"></i>Sin medición</span>';
  const parallel = ready.size > 1;
  $("gpu-monitor-grid").classList.toggle("single-gpu", !parallel);
  $("processing-title").textContent = parallel
    ? "Procesamiento paralelo"
    : "Procesamiento GPU";
  $("processing-description").textContent = parallel
    ? gpuUsage()
    : ready.size
      ? "Una conversión a la vez en la GPU operativa."
      : "Esperando una GPU operativa.";
  $("performance-slot-count").textContent = parallel
    ? `${current.running.length} / ${Math.max(current.capacity, current.running.length)} plazas activas`
    : current.running.length
      ? "Conversión activa"
      : "Sin conversiones activas";
  $("slots-chart").hidden = !parallel;
  $("slots-legend").hidden = !parallel;
  $("performance-slots").innerHTML =
    current.devices
      .map((d) => {
        const id = physicalId(d),
          job = current.running.find((j) => j.gpu_id === id),
          live = current.live.find((p) => p.job_id === job?.id);
        const slot = gpuSlot(id);
        const status = slot && slotStatus(slot);
        const label = job
          ? live
            ? "Procesando"
            : "Preparando"
          : status && status.key !== "ready"
            ? status.text
            : current.compatible.has(id)
              ? "Libre"
              : "Fuera del perfil";
        const name = gpuLabel(id, d.name || d.vendor);
        const progress = Math.max(0, Math.min(100, Number(job?.progress) || 0));
        return `<article class="performance-slot${job ? " active" : ""}"><div class="slot-top"><b>${esc(name)}</b><span class="slot-state">${label}</span></div>${job ? `<p class="slot-job" data-i18n-ignore title="${esc(job.source)}">${esc(job.source)}</p>` : ""}<progress class="slot-meter" max="100" value="${progress}" aria-label="Progreso del trabajo en ${esc(name)}"></progress><div class="slot-progress"><span>${job ? `${metricText(progress)} %` : "—"}</span><span>${live && finiteMetric(live.fps) !== null ? `${metricText(live.fps)} FPS` : job ? "Preparando / verificando" : "Sin trabajo"}</span>${live && finiteMetric(live.speed) !== null ? `<span>${live.speed_estimated ? "≈" : ""}${metricText(live.speed, 2)}×</span>` : ""}</div></article>`;
      })
      .join("") ||
    '<p class="field-help">No se han detectado dispositivos.</p>';
  if (parallel)
    $("slots-chart").innerHTML = lineChart(
      [
        { color: "chart-active", value: (p) => p.active },
        { color: "chart-capacity", value: (p) => p.capacity },
      ],
      104,
      true,
      null,
      $("slots-chart").clientWidth || 800,
    );
  const sys = current.system,
    vitals = [];
  if (finiteMetric(sys.cpu_percent) !== null || sys.cpu_cores != null)
    vitals.push(
      vitalRing(
        "CPU",
        sys.cpu_percent == null ? "—" : `${metricText(sys.cpu_percent, 0)}%`,
        sys.cpu_percent,
        sys.cpu_cores
          ? `${metricText(sys.cpu_cores)} núcleos asignados`
          : "Contenedor",
        true,
      ),
    );
  if (sys.memory_used_mib != null) {
    const used = sys.memory_used_mib;
    const limit = sys.memory_limit_mib;
    const percent = limit > 0 ? (used / limit) * 100 : null;
    const allocated = limit > 0
      ? (limit >= 1024 ? `${metricText(limit / 1024, 2)} GiB` : `${metricText(limit)} MiB`)
      : "—";
    const inGiB = used >= 1024;
    vitals.push(
      vitalRing(
        "RAM",
        metricText(inGiB ? used / 1024 : used, inGiB ? 1 : 0),
        percent,
        `RAM asignada: ${allocated}`,
        false,
        inGiB ? "GiB" : "MiB",
      ),
    );
  }
  $("performance-vitals").innerHTML =
    vitals.join("") ||
    '<p class="field-help">Esperando lecturas de recursos.</p>';
  $("gpu-resource-groups").innerHTML = current.devices
    .map((d) => {
      const id = physicalId(d),
        name = d.vendor || d.name,
        own = (s.gpu.processes || []).filter((p) => p.gpu_id === id),
        active = own.length > 0 || current.running.some((j) => j.gpu_id === id);
      const utilization = current.gpuLoads[id],
        load = utilization.load;
      const loadNote = utilization.global
        ? "Uso global de la GPU"
        : "Motor de vídeo";
      const gpuVital = vitalRing(
        "GPU",
        load === null ? "—" : `${metricText(load, 0)}%`,
        load,
        loadNote,
        true,
      );

      const totalMemory = finiteMetric(d.memory_total_mib),
        usedMemory = finiteMetric(d.memory_used_mib);
      let memoryVital;
      if (totalMemory > 0) {
        memoryVital = gpuMemoryRing("Memoria GPU", usedMemory, totalMemory, "VRAM");
      } else {
        const measuredMemory = own.map((p) => finiteMetric(p.gpu_memory_mib));
        const memory =
          measuredMemory.length && measuredMemory.every((v) => v !== null)
            ? measuredMemory.reduce((sum, v) => sum + v, 0)
            : active
              ? null
              : 0;
        const shared = d.memory_type === "Compartida con el sistema";
        memoryVital = vitalRing(
          "Memoria GPU",
          memory === null
            ? "—"
            : metricText(memory >= 1024 ? memory / 1024 : memory, 1),
          null,
          shared ? "Compartida" : "Asignada",
          false,
          memory === null ? "" : memory >= 1024 ? "GiB" : "MiB",
        );
      }
      const gttVital = d.gtt_total_mib > 0
        ? gpuMemoryRing("RAM compartida (GTT)", d.gtt_used_mib, d.gtt_total_mib, "GTT")
        : "";
      return `<section class="resource-group resource-device"><h3>${esc(name)}</h3><p class="resource-device-name">${esc(gpuLabel(id, d.name || d.vendor))}</p><div class="performance-vitals">${gpuVital}${memoryVital}${gttVital}</div></section>`;
    })
    .join("");
  const resourceSeries = [
    { label: "CPU (%)", color: "chart-total", value: (p) => p.cpu },
    { label: "RAM (%)", color: "chart-gpu-0", value: (p) => p.ram },
    ...current.devices.map((d, i) => ({
      label: `${gpuLabel(physicalId(d), d.name || d.vendor)} (${current.gpuLoads[physicalId(d)].global ? "GPU" : "vídeo"} %)`,
      color: resourceGpuColors[i % resourceGpuColors.length],
      value: (p) => {
        const sample = p.gpuLoads?.[physicalId(d)];
        return sample?.global === current.gpuLoads[physicalId(d)].global
          ? sample.load
          : null;
      },
    })),
  ];
  $("resources-chart").innerHTML = lineChart(
    resourceSeries,
    128,
    false,
    100,
    $("resources-chart").clientWidth || 440,
  );
  $("resources-legend").innerHTML = resourceSeries
    .map(
      (line) => `<span><i class="${line.color}"></i>${esc(line.label)}</span>`,
    )
    .join("") + '<span><i class="chart-missing"></i>Sin medición</span>';
  $("resource-system-note").textContent =
    sys.memory_cache_mib != null
      ? "CPU y RAM · sin caché inactiva"
      : "CPU y RAM asignadas";
}
$("performance-pause").onclick = () => {
  performancePaused = !performancePaused;
  $("performance-pause").setAttribute(
    "aria-pressed",
    String(performancePaused),
  );
  $("performance-pause").textContent = performancePaused
    ? "Reanudar gráficas"
    : "Pausar gráficas";
  if (state) renderPerformance(state);
};

if (globalThis.location) {
  showAddress();
  addEventListener("popstate", showAddress);
}
refresh();
setInterval(() => {
  if (!document.hidden && !$("login-dialog").open) refresh();
}, 2500);
document.addEventListener("visibilitychange", () => {
  if (!document.hidden && !$("login-dialog").open) refresh();
});
