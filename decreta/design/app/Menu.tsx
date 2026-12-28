import { useEffect, useRef, useState, type FocusEvent, type KeyboardEvent as ReactKeyboardEvent, type ReactNode } from "react";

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
      // In a dialog, Escape would close that too, and lose what was typed in it.
      event.preventDefault();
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

  // Safari does not focus a button that is pressed: focus goes nowhere, or to what is around the
  // list, such as its dialog. Neither is leaving it.
  function closeWhenFocusLeaves(event: FocusEvent) {
    const next = event.relatedTarget;
    if (isOpen && next && !box.current?.contains(next) && !next.contains(box.current)) close();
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

/** What is typed above a list to find an option in it, or to add one it does not have. */
function useOptionSearch<T extends string>(options: readonly T[], nameOf: (option: T) => string) {
  const [typed, setTyped] = useState("");
  const query = typed.trim().toLowerCase();
  const same = options.find((option) => nameOf(option).toLowerCase() === query);
  const shown = options.filter((option) => nameOf(option).toLowerCase().includes(query));
  const added = query && !same ? (typed.trim() as T) : null;
  // Enter takes the option of that name, else the first found, and adds one only when there is none.
  return { typed, setTyped, shown, added, onEnter: query ? same ?? shown[0] ?? added : null };
}

type OptionSearchProps = { hint: string; typed: string; onType: (typed: string) => void; onEnter: () => void };

function OptionSearch({ hint, typed, onType, onEnter }: OptionSearchProps) {
  return (
    <input
      className="search"
      type="search"
      aria-label={hint}
      placeholder={hint}
      value={typed}
      autoFocus
      onChange={(event) => onType(event.target.value)}
      onKeyDown={(event) => {
        if (event.key !== "Enter") return;
        event.preventDefault();
        onEnter();
      }}
    />
  );
}

function AddOption({ name, onAdd }: { name: string; onAdd: () => void }) {
  return <button className="choice" type="button" onClick={onAdd}><span>Add “{name}”</span></button>;
}

type SelectProps<T extends string> = {
  label: string;
  options: readonly T[];
  nameOf?: (option: T) => string;
  // Null while nothing is chosen; `none` is shown then.
  chosen: T | null;
  none?: string;
  isFixed?: boolean;
  title?: string;
  // With it, the list has a box to search it, showing these words, where a new option can be added.
  addHint?: string;
  onChoose: (chosen: T) => void;
};

/** A drop-down where one option is chosen, which closes it. The arrow keys move between them. */
export function Select<T extends string>({ label, options, nameOf = (option) => option, chosen, none, isFixed, title, addHint, onChoose }: SelectProps<T>) {
  const { typed, setTyped, shown, added, onEnter } = useOptionSearch(options, nameOf);
  const { isOpen, close, box, button } = useDropdown(() => setTyped(""));
  const current = chosen === null ? none : nameOf(chosen);
  function choose(option: T) {
    close();
    button.ref.current?.focus();
    if (option !== chosen) onChoose(option);
  }
  function openWithArrows(event: ReactKeyboardEvent) {
    if (isOpen || (event.key !== "ArrowDown" && event.key !== "ArrowUp")) return;
    event.preventDefault();
    button.onClick();
  }
  function moveWithArrows(event: ReactKeyboardEvent<HTMLElement>) {
    const step = { ArrowDown: 1, ArrowUp: -1 }[event.key];
    if (!step) return;
    event.preventDefault();
    const all = [...event.currentTarget.querySelectorAll("button")];
    const from = all.indexOf(event.target as HTMLButtonElement);
    // From the search box, down goes to the first and up to the last.
    all[from < 0 && step < 0 ? all.length - 1 : (from + step + all.length) % all.length]?.focus();
  }
  return (
    <div className="select" {...box}>
      <button className="dropdown" type="button" aria-label={`${label}: ${current}`} aria-haspopup="listbox" disabled={isFixed} title={title} onKeyDown={openWithArrows} {...button}>
        {chosen === null ? <span className="none-chosen">{none}</span> : current}
      </button>
      {isOpen && (
        <div className="select-options" onKeyDown={moveWithArrows}>
          {addHint && <OptionSearch hint={addHint} typed={typed} onType={setTyped} onEnter={() => onEnter !== null && choose(onEnter)} />}
          <div role="listbox" aria-label={label}>
            {shown.map((option, index) => (
              <button
                key={option}
                className="choice"
                type="button"
                role="option"
                aria-selected={option === chosen}
                autoFocus={!addHint && (chosen === null ? index === 0 : option === chosen)}
                onClick={() => choose(option)}
              >
                <span>{nameOf(option)}</span>
              </button>
            ))}
          </div>
          {addHint && added && <AddOption name={added} onAdd={() => choose(added)} />}
        </div>
      )}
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
  // With it, the list has a box to search it, showing these words, where a new option can be added.
  addHint?: string;
  onChoose: (chosen: T[]) => void;
  onClosed?: () => void;
};

/** A drop-down where any number of options can be ticked; it stays open while they are. Closed, it
    names the one chosen, or counts several, such as "3 teams". */
export function MultiSelect<T extends string>({ label, many, options, nameOf = (option) => option, chosen, none = "None", whenEmpty, addHint, onChoose, onClosed }: MultiSelectProps<T>) {
  const { typed, setTyped, shown, added, onEnter } = useOptionSearch(options, nameOf);
  const { isOpen, box, button } = useDropdown(() => {
    setTyped("");
    onClosed?.();
  });
  function toggle(option: T) {
    onChoose(options.filter((each) => (each === option) !== chosen.includes(each)));
  }
  function add(option: T | null) {
    if (option !== null && !chosen.includes(option)) onChoose([...chosen, option]);
    setTyped("");
  }
  const names = chosen.map(nameOf);
  return (
    <div className="select" {...box}>
      <button className="dropdown" type="button" aria-label={`${label}: ${names.join(", ") || none}`} {...button}>
        {names.length > 1 ? `${names.length} ${many}` : names[0] ?? <span className="none-chosen">{none}</span>}
      </button>
      {isOpen && (
        <div className="select-options" role="group" aria-label={label}>
          {addHint && <OptionSearch hint={addHint} typed={typed} onType={setTyped} onEnter={() => add(onEnter)} />}
          {shown.map((option) => (
            <label className="choice" key={option}>
              <input type="checkbox" checked={chosen.includes(option)} onChange={() => toggle(option)} />
              <span>{nameOf(option)}</span>
            </label>
          ))}
          {addHint && added && <AddOption name={added} onAdd={() => add(added)} />}
          {!options.length && whenEmpty && <p className="hint">{whenEmpty}</p>}
        </div>
      )}
    </div>
  );
}
