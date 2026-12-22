(() => {
  const inch = document.getElementById("inch");
  const mm = document.getElementById("mm");
  const summary = document.querySelector("output");

  function update(source, target) {
    const text = source.value.trim()
      .replace(/[٠-٩۰-۹]/g, digit => digit.charCodeAt(0) & 15)
      .replace(/[٫,]/g, ".");
    const valid = /^(?:\d+\.?\d*|\.\d+)$/.test(text);
    source.setAttribute("aria-invalid", String(Boolean(text) && !valid));
    target.removeAttribute("aria-invalid");
    if (!valid) {
      target.value = "";
      summary.textContent = text ? "أدخل عددًا موجبًا أو صفرًا." : "";
      return;
    }
    const result = source === inch ? Number(text) * 25.4 : Number(text) / 25.4;
    target.value = Number(result.toPrecision(12)).toLocaleString("en-US", {
      useGrouping: false, maximumSignificantDigits: 12
    });
    const sign = Number(target.value) === result ? "=" : "≈";
    summary.textContent = source === inch
      ? `${text} in ${sign} ${target.value} mm`
      : `${text} mm ${sign} ${target.value} in`;
  }

  inch.addEventListener("input", () => update(inch, mm));
  mm.addEventListener("input", () => update(mm, inch));
  document.querySelector("button").addEventListener("click", () => {
    inch.value = "1";
    update(inch, mm);
    inch.select();
  });
})();
