"use client";

import { useState, type ReactNode } from "react";

export function Tabs({ items }: { items: Array<{ label: string; content: ReactNode }> }) {
  const [selected, setSelected] = useState(0);
  const active = items[selected];
  return (
    <section>
      <div role="tablist" aria-label="Sections" className="tab-list">
        {items.map((item, index) => (
          <button
            type="button"
            role="tab"
            aria-selected={selected === index}
            id={`tab-${index}`}
            aria-controls={`panel-${index}`}
            key={item.label}
            onClick={() => setSelected(index)}
          >{item.label}</button>
        ))}
      </div>
      <div role="tabpanel" id={`panel-${selected}`} aria-labelledby={`tab-${selected}`}>
        {active?.content}
      </div>
    </section>
  );
}
