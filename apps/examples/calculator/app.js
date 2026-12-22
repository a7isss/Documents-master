const [a,b] = document.querySelectorAll("input");
document.querySelector("form").onsubmit = e => {
  e.preventDefault();
  const x = a.valueAsNumber, y = b.valueAsNumber;
  const n = {"×":x*y,"÷":x/y,"+":x+y,"−":x-y}[document.querySelector("select").value];
  document.querySelector("output").value = Number.isFinite(n) ? n : "غير معرّف";
};
