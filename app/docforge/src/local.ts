// Local requests never contain provider settings or conversation history.
const node = (id: string) => document.getElementById(id) as HTMLInputElement;
const labels: Record<string, [string, string]> = {
  number: ["عنوان الخلية", "القيمة الجديدة"],
  replace: ["النص الحالي", "النص الجديد"],
  search: ["عبارة البحث", ""],
};

export function localAction() {
  return node("local-action").value;
}

export function setAction(action: string, first = "", second = "") {
  node("local-action").value = action;
  node("local-first").value = first;
  node("local-second").value = second;
}

export function showLocal(enabled: boolean) {
  node("local-tools").hidden = !enabled;
  const action = localAction();
  const [first, second] = labels[action] ?? ["", ""];
  node("local-a").hidden = !first;
  node("local-b").hidden = !second;
  node("label-a").textContent = first;
  node("label-b").textContent = second;
  node("local-first").dir = node("local-second").dir = action === "number" ? "ltr" : "auto";
  node("local-first").placeholder = action === "number" ? "B2" : "جدة";
  node("local-second").placeholder = action === "number" ? "165000" : "الرياض";
  node("local-help").textContent = ({
    command: "مثال «عدّل B2 إلى 91» أو «ابحث عن جدة» أو «افحص الاتجاه»",
    search: "يبحث في النص القابل للقراءة في ملفات Office وPDF. حتى 12 ملفًا.",
    audit: "فحص بنية واتجاه النص في Word وPowerPoint دون تعديل. حتى 12 ملفًا.",
    replace: "يستبدل نصًا فريدًا في مستند Word ويحفظ نسخة مستقلة.",
    number: "خلية رقمية في مصنف Excel بورقة واحدة. استخدم % للنسب فقط.",
  } as Record<string,string>)[action];
}

export function localRequest(samples = false) {
  const action = samples ? "samples" : localAction();
  const a = node("local-first").value;
  const b = node("local-second").value;
  const text = node("task-text").value.trim();
  const value = action === "number" ? {cell:a,value:b} : action === "replace" ? {old:a,new:b} :
    action === "search" ? {query:a} : action === "command" ? {text} : {};
  const prompt = ({number:"تعديل " + a + " إلى " + b, replace:"استبدل «" + a + "» ب«" + b + "»",
    search:"ابحث عن " + a, audit:"فحص اتجاه النص", samples:"تجربة ملفات الكاتب", command:text} as Record<string,string>)[action];
  if (Object.values(value).some(v => !v.trim())) throw Error("أكمل الحقول المطلوبة أولًا.");
  return {prompt, payload:JSON.stringify({action,...value})};
}
