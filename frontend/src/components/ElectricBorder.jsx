import { useId } from 'react';

export default function ElectricBorder() {
  const filter = useId();
  return <svg aria-hidden="true" className="electric-border">
    <defs><filter id={filter} x="-10%" y="-30%" width="120%" height="160%">
      <feTurbulence type="fractalNoise" baseFrequency=".025 .065" numOctaves="2" seed="7" result="noise">
        <animate attributeName="baseFrequency" values=".025 .065;.034 .082;.025 .065" dur="4s" repeatCount="indefinite" />
      </feTurbulence>
      <feDisplacementMap in="SourceGraphic" in2="noise" scale="3" xChannelSelector="R" yChannelSelector="G" />
    </filter></defs>
    <rect x="4" y="4" rx="22" style={{ width: 'calc(100% - 8px)', height: 'calc(100% - 8px)' }} filter={'url(#' + filter + ')'} />
  </svg>;
}
