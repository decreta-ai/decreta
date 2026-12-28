import { choose, usePreferences } from "./preferences";

export function useThemeSwitch() {
  const { theme } = usePreferences();
  const next = theme === "dark" ? "light" : "dark";
  return { next, switchTheme: () => choose({ theme: next }) };
}

// A circle, half filled.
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
