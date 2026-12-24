// EasyEDA loads handlers from the SDK's global export object.
var edaEsbuildExportName = (() => {
  function activate() {}

  function openWorkshop() {
    eda.sys_Window.open('http://127.0.0.1:8765/', ESYS_WindowOpenTarget.BLANK);
  }

  return { activate, openWorkshop };
})();
