import { useState } from "react";
import { currentTheme, setTheme } from "./theme";

export function useThemeSwitch() {
  const [theme, setShown] = useState(currentTheme);
  const next = theme === "dark" ? "light" : "dark";
  function switchTheme() {
    setTheme(next);
    setShown(next);
  }
  return { next, switchTheme };
}

// A circle, half filled; the choice is kept in this browser only.
export function ThemeSwitch() {
  const { next, switchTheme } = useThemeSwitch();
  return (
    <button
      className="icon-button theme-switch"
      type="button"
      aria-label={`Switch to ${next} mode`}
      title={`Switch to ${next} mode`}
      onClick={switchTheme}
    >
      <span aria-hidden="true" />
    </button>
  );
}
