// Layered contours at the lower edge of the search page.
export default function Aurora() {
  return (
    <svg className="aurora" viewBox="0 0 1440 460" preserveAspectRatio="none" aria-hidden="true">
      <defs>
        <linearGradient id="glass" x2="0" y2="1">
          <stop stopColor="var(--ice)" stopOpacity=".94" />
          <stop offset=".025" stopColor="#5fbdff" stopOpacity=".8" />
          <stop offset=".15" stopColor="#427afa" stopOpacity=".44" />
          <stop offset=".49" stopColor="#2d67ff" stopOpacity=".12" />
          <stop offset="1" stopColor="#5151ff" stopOpacity="0" />
        </linearGradient>
        <linearGradient id="iris" x1="1" x2=".05" y1=".15" y2=".51">
          <stop stopColor="#538dff" stopOpacity=".35" />
          <stop offset=".25" stopColor="#7355fd" stopOpacity=".5" />
          <stop offset=".55" stopColor="#8ae3ff" stopOpacity=".12" />
          <stop offset="1" stopColor="#008bff" stopOpacity=".53" />
        </linearGradient>
        <linearGradient id="mist" x2="0" y2="1">
          <stop stopColor="white" />
          <stop offset=".48" stopColor="white" />
          <stop offset=".95" stopOpacity="0" stopColor="white" />
        </linearGradient>
        <mask id="fade">
          <rect width="1440" height="460" fill="url(#mist)" />
        </mask>
      </defs>
      <g mask="url(#fade)">
        <path
          d="M-50 24 C220 43 328 373 807 254 S1216 45 1500 96 V490H-50Z"
          fill="url(#glass)"
          opacity=".42"
        />
        <path
          d="M-50 42 C280 82 407 430 885 245 S1247 106 1500 62 V490H-50Z"
          fill="url(#iris)"
          opacity=".65"
        />
        <path d="M-50 185 C260 -24 523 397 860 286 S1230 52 1490 20 V480H-50Z" fill="url(#glass)" />
        <path
          d="M-50 120 C210 300 500 302 830 203 S1220 381 1500 113 V480H-50Z"
          fill="url(#glass)"
          opacity=".7"
        />
        <path
          d="M-50 304 C265 -45 553 436 1000 239 S1270 160 1480 193 V480H-50Z"
          fill="url(#iris)"
          stroke="var(--ice)"
          strokeOpacity=".7"
        />
        {Array.from({ length: 34 }, (_, i) => (
          <path
            key={i}
            d={[
              "M-40",
              195 + i * 5,
              "C318",
              -125 + i * 12,
              398,
              536 - i * 7,
              845,
              251 + i * 2,
              "S1220",
              391 - i * 8,
              1500,
              75 + i * 5,
            ].join(" ")}
            fill="none"
            stroke="var(--ice)"
            strokeWidth=".85"
            opacity={0.49 - i * 0.012}
          />
        ))}
      </g>
    </svg>
  );
}
