import { useState } from "react";
import { currentTheme, setTheme } from "./theme";

// A circle, half filled; the choice is kept in this browser only.
export function ThemeSwitch() {
  const [theme, setShown] = useState(currentTheme);
  const next = theme === "dark" ? "light" : "dark";
  return (
    <button
      className="icon-button theme-switch"
      type="button"
      aria-label={`Switch to ${next} mode`}
      title={`Switch to ${next} mode`}
      onClick={() => {
        setTheme(next);
        setShown(next);
      }}
    >
      <span aria-hidden="true" />
    </button>
  );
}
