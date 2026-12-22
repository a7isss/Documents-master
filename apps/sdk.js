(() => {
  const call = (method, payload = {}) =>
    window.__TAURI_INTERNALS__.invoke("app_request", { method, payload });
  window.docforge = Object.freeze({
    files: {
      readSelected: () => call("files.readSelected"),
      saveDocument: blocks => call("files.saveAs", { blocks, format: "docx" }),
      saveAs: (text, format = "txt") => call("files.saveAs", { text, format })
    },
    camera: { recognize: image => call("camera", { image }) },
    ai: {
      provider: () => call("ai.provider"),
      generate: (system, input) => call("ai.generate", { system, input })
    }
  });
})();
