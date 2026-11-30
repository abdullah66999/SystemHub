import React, { useId } from 'react';

export function AppleSwitch({ checked, onChange, label, sublabel, disabled = false }) {
  const id = useId();
  return (
    <label
      htmlFor={id}
      className={`flex items-center justify-between gap-3 py-2 px-3 rounded-2xl transition-colors ${
        disabled ? 'opacity-50 cursor-not-allowed' : 'cursor-pointer hover:bg-[var(--glass-subtle)]'
      }`}
    >
      <div className="flex flex-col min-w-0">
        <span className="text-[13.5px] font-medium text-[var(--text-primary)] leading-snug">{label}</span>
        {sublabel && <span className="text-[11.5px] text-[var(--text-secondary)] truncate">{sublabel}</span>}
      </div>
      <input
        id={id}
        type="checkbox"
        role="switch"
        checked={Boolean(checked)}
        disabled={disabled}
        onChange={(e) => onChange(e.target.checked)}
        {...{ switch: '' }}
      />
    </label>
  );
}
