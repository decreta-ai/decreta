import { useEffect, useRef, useState, type FocusEvent, type ReactNode } from "react";

/** A button that opens a list under it. A press or focus elsewhere, or Escape, closes the list. */
function useDropdown(onClosed?: () => void) {
  const [isOpen, setIsOpen] = useState(false);
  const box = useRef<HTMLDivElement>(null);
  const button = useRef<HTMLButtonElement>(null);

  function close() {
    setIsOpen(false);
    onClosed?.();
  }

  // Listens afresh on every render, so `close` always works with the latest choices.
  useEffect(() => {
    if (!isOpen) return;
    function closeFromOutside(event: PointerEvent) {
      if (!box.current?.contains(event.target as Node)) close();
    }
    function closeOnEscape(event: KeyboardEvent) {
      if (event.key !== "Escape") return;
      close();
      button.current?.focus();
    }
    document.addEventListener("pointerdown", closeFromOutside);
    document.addEventListener("keydown", closeOnEscape);
    return () => {
      document.removeEventListener("pointerdown", closeFromOutside);
      document.removeEventListener("keydown", closeOnEscape);
    };
  });

  // Safari focuses nothing when a button is pressed, so only focus that went somewhere counts.
  function closeWhenFocusLeaves(event: FocusEvent) {
    if (isOpen && event.relatedTarget && !box.current?.contains(event.relatedTarget)) close();
  }

  return {
    isOpen,
    close,
    box: { ref: box, onBlur: closeWhenFocusLeaves },
    button: { ref: button, "aria-expanded": isOpen, onClick: () => (isOpen ? close() : setIsOpen(true)) },
  };
}

type MenuProps = { label: string; face?: ReactNode; children: ReactNode };

/** A button that opens a list of actions; choosing one closes it. It shows "…" unless given a face. */
export function Menu({ label, face, children }: MenuProps) {
  const { isOpen, close, box, button } = useDropdown();
  return (
    <div className="menu" {...box}>
      <button className={face ? "menu-face" : "icon-button"} type="button" aria-label={label} {...button}>
        {face ?? <>&#8943;</>}
      </button>
      {isOpen && <div className="menu-items" onClick={close}>{children}</div>}
    </div>
  );
}

type MultiSelectProps<T extends string> = {
  label: string;
  // What several are called, such as "teams".
  many: string;
  options: T[];
  nameOf?: (option: T) => string;
  chosen: T[];
  // Shown when none is chosen, and when there is nothing to choose.
  none?: string;
  whenEmpty?: string;
  onChoose: (chosen: T[]) => void;
  onClosed?: () => void;
};

/** A drop-down where any number of options can be ticked; it stays open while they are. Closed, it
    names the one chosen, or counts several, such as "3 teams". */
export function MultiSelect<T extends string>({ label, many, options, nameOf = (option) => option, chosen, none = "None", whenEmpty, onChoose, onClosed }: MultiSelectProps<T>) {
  const { isOpen, box, button } = useDropdown(onClosed);
  function toggle(option: T) {
    onChoose(options.filter((each) => (each === option) !== chosen.includes(each)));
  }
  const names = chosen.map(nameOf);
  return (
    <div className="multi-select" {...box}>
      <button className="dropdown" type="button" aria-label={`${label}: ${names.join(", ") || none}`} {...button}>
        {names.length > 1 ? `${names.length} ${many}` : names[0] ?? <span className="none-chosen">{none}</span>}
      </button>
      {isOpen && (
        <div className="multi-select-options" role="group" aria-label={label}>
          {options.map((option) => (
            <label className="choice" key={option}>
              <input type="checkbox" checked={chosen.includes(option)} onChange={() => toggle(option)} />
              <span>{nameOf(option)}</span>
            </label>
          ))}
          {!options.length && <p className="hint">{whenEmpty}</p>}
        </div>
      )}
    </div>
  );
}
