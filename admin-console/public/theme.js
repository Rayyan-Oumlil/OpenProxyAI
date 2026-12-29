try {
  const theme = localStorage.getItem("opai-theme");
  if (theme === "dark" || theme === "light") document.documentElement.setAttribute("data-theme", theme);
} catch {
  // Storage is blocked: the system theme applies.
}
