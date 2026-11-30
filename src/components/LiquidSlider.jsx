import React from 'react';

export function LiquidSlider({ value, min = 0, max = 100, step = 1, onChange, label, valueText }) {
  const num = Number(value ?? min);
  return (
    <input
      type="range"
      className="liquid-slider"
      min={min}
      max={max}
      step={step}
      value={num}
      aria-label={label}
      aria-valuetext={valueText || String(num)}
      style={{
        '--attr-min': min,
        '--attr-max': max,
        '--control-value': num,
      }}
      onChange={(e) => onChange(Number(e.target.value))}
    />
  );
}
