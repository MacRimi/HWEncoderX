const viewing = document.querySelector("[data-viewing]");
if (viewing) {
  const inches = viewing.querySelector("[name=inches]");
  const distance = viewing.querySelector("[name=distance]");
  const format = new Intl.NumberFormat(document.documentElement.lang, {
    minimumFractionDigits: 2, maximumFractionDigits: 2
  });
  const update = () => {
    const height = inches.valueAsNumber * 0.0254 * 9 / Math.hypot(16, 9);
    const ratio = distance.valueAsNumber / height;
    viewing.querySelector("[data-inches]").textContent = inches.value;
    viewing.querySelector("[data-meters]").textContent = format.format(distance.valueAsNumber);
    viewing.querySelector("[data-height]").textContent = format.format(height);
    viewing.querySelector("[data-distance]").textContent = format.format(distance.valueAsNumber);
    viewing.querySelector("[data-ratio]").textContent = format.format(ratio);
    const model = ratio < 2.25 ? "1.5H" : "3H";
    viewing.querySelector("[data-model]").textContent = model === "3H" ? model : (document.documentElement.lang === "en" ? "1.5H" : "1,5H");
    viewing.querySelector("[data-target]").textContent = model === "3H" ? "6 / 9" : "3 / 6";
  };
  viewing.addEventListener("input", update);
  update();
}
