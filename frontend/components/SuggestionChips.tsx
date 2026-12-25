"use client";

interface SuggestionChipsProps {
  chips: string[];
  disabled?: boolean;
  onSelect: (text: string) => void;
}

export default function SuggestionChips({
  chips,
  disabled,
  onSelect,
}: SuggestionChipsProps) {
  if (!chips || chips.length === 0) return null;

  return (
    <div className="mt-2 flex flex-wrap gap-2">
      {chips.map((chip) => (
        <button
          key={chip}
          type="button"
          disabled={disabled}
          onClick={() => onSelect(chip)}
          className="rounded-full border border-zinc-300 bg-white px-3 py-1 text-xs font-medium hover:bg-zinc-100 disabled:opacity-50 dark:border-zinc-700 dark:bg-zinc-900 dark:hover:bg-zinc-800"
        >
          {chip}
        </button>
      ))}
    </div>
  );
}
