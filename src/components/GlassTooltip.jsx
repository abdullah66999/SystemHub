import React, { useId } from 'react';
import { HelpCircle } from 'lucide-react';

export function GlassTooltip({ title, text, label = 'Что это делает?', compact = false }) {
  const tipId = useId();
  const anchorName = `--tip-${tipId.replace(/[^a-zA-Z0-9_-]/g, '')}`;

  return (
    <span className="inline-flex items-center align-middle shrink-0" onClick={(e) => e.stopPropagation()}>
      <button
        type="button"
        aria-label={label}
        aria-expanded="false"
        style={{ anchorName }}
        {...{
          interestfor: tipId,
          popovertarget: tipId,
          popovertargetaction: 'toggle',
        }}
        className={`${
          compact ? 'w-4 h-4' : 'w-5 h-5'
        } rounded-full inline-flex items-center justify-center text-[var(--text-tertiary)] hover:text-[#007AFF] hover:bg-[var(--glass-subtle)] transition-colors cursor-help`}
      >
        <HelpCircle className={compact ? 'w-3 h-3' : 'w-3.5 h-3.5'} />
      </button>

      <div
        id={tipId}
        role="tooltip"
        style={{ positionAnchor: anchorName }}
        {...{ popover: 'hint' }}
        className="glass-tooltip liquid-glass-strong rounded-2xl px-3.5 py-2.5 max-w-[270px] text-left"
      >
        {title && <div className="text-[12.5px] font-semibold text-[var(--text-primary)] mb-0.5">{title}</div>}
        <div className="text-[12px] leading-relaxed text-[var(--text-secondary)] font-normal">{text}</div>
      </div>
    </span>
  );
}
