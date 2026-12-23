const icons = {
  search: "M20.5 20.5 16 16 M18 10.5a7.5 7.5 0 1 1-15 0 7.5 7.5 0 1 1 15 0Z",
  filters:
    "M3 7h3m5 0h10M3 17h10m5 0h3M11 7a2.5 2.5 0 1 1-5 0 2.5 2.5 0 1 1 5 0ZM18 17a2.5 2.5 0 1 1-5 0 2.5 2.5 0 1 1 5 0Z",
  out: "M10 4H5a2 2 0 0 0-2 2v12a2 2 0 0 0 2 2h5m5-13 5 5-5 5m5-5H8",
  bookmark: "M6 3.5h12a1 1 0 0 1 1 1v16L12 16l-7 4.5v-16a1 1 0 0 1 1-1Z",
  link: "M6 18 18 6M7 6h11v11",
  down: "m6 9 6 6 6-6",
  up: "m6 15 6-6 6 6",
  clock: "M21 12a9 9 0 1 1-18 0 9 9 0 0 1 18 0ZM12 7v5l3 2",
  grid: "M3 3h7v7H3zM14 3h7v7h-7zM3 14h7v7H3zM14 14h7v7h-7z",
  admin: "M12 2 4 5v6q0 7 8 11 8-4 8-11V5zM8 11l3 3 5-5",
  check: "M5 12l4 4 10-10",
  close: "m6 6 12 12M6 18 18 6",
  back: "M20 12H4m7-7-7 7 7 7",
};
export function Icon({
  name,
  size = 18,
  solid = false,
}: {
  name: keyof typeof icons;
  size?: number;
  solid?: boolean;
}) {
  return (
    <svg
      aria-hidden="true"
      width={size}
      height={size}
      viewBox="0 0 24 24"
      fill={solid ? "currentColor" : "none"}
      stroke="currentColor"
      strokeWidth="1.85"
      strokeLinecap="round"
      strokeLinejoin="round"
    >
      <path d={icons[name]} />
    </svg>
  );
}
export function Mark() {
  return (
    <svg width="35" height="35" viewBox="0 0 36 36" aria-hidden="true">
      <rect width="36" height="36" rx="11" fill="#5345df" />
      <path
        fill="#fff"
        fillRule="evenodd"
        d="M7 11Q7 7 11 7H22Q29 7 29 14Q29 21 22 21H14L7 29ZM20 13a2.1 2.1 0 1 0 4.2 0 2.1 2.1 0 1 0-4.2 0"
      />
      <path d="M14 28 18 24H26L22 28Z" fill="#a2ffe5" />
    </svg>
  );
}
export function Tags() {
  return (
    <svg viewBox="0 0 340 190" className="tag-art" aria-hidden="true">
      <defs>
        <linearGradient id="lilac" x2="0.8" y2="1">
          <stop stopColor="#948cff" />
          <stop offset="1" stopColor="#493bd1" />
        </linearGradient>
        <linearGradient id="ice" x2="0.8" y2="1">
          <stop stopColor="#feffff" />
          <stop offset="1" stopColor="#c8c3ff" />
        </linearGradient>
        <path
          id="tag-shape"
          fillRule="evenodd"
          d="M-59-38H12Q18-38 23-34L57-6Q64 0 57 7L23 34Q18 38 12 38H-59Q-72 38-72 25V-25Q-72-38-59-38ZM30 0a6 6 0 1 0 12 0 6 6 0 1 0-12 0Z"
        />
      </defs>
      <g fill="none" stroke="#afa8fc" strokeWidth="1.2">
        <ellipse cx="176" cy="96" rx="165" ry="43" transform="rotate(-16 176 96)" opacity=".55" />
        <ellipse cx="176" cy="91" rx="162" ry="51" transform="rotate(18 176 91)" opacity=".38" />
      </g>
      <g transform="translate(217,70) rotate(23)">
        <use href="#tag-shape" y="5" fill="#b0a7f8" />
        <use href="#tag-shape" fill="url(#ice)" stroke="#fff" />
        <path stroke="#968ef8" strokeWidth="6" strokeLinecap="round" d="M-46-9H4M-46 5H-8M-46 18H-19" />
      </g>
      <g transform="translate(147,102) rotate(-29)">
        <use href="#tag-shape" y="6" fill="#4034bb" />
        <use href="#tag-shape" fill="url(#lilac)" stroke="#a397ff" />
        <path
          stroke="#fff"
          strokeWidth="5.6"
          strokeLinecap="round"
          fill="none"
          d="M-34 18-7-18M-26-11a6.5 6.5 0 1 1-13 0 6.5 6.5 0 1 1 13 0ZM-2 11a6.5 6.5 0 1 1-13 0 6.5 6.5 0 1 1 13 0Z"
        />
      </g>
      <path
        d="M179 83C211 83 234 12 188 14C170 14 164 30 166 48"
        fill="none"
        stroke="#6255d9"
        strokeWidth="3"
        strokeLinecap="round"
      />
      <g fill="#7964fe">
        <path d="M75 26Q76 40 90 41Q76 42 75 56Q74 42 60 41Q74 40 75 26M266 134Q267 145 278 146Q267 147 266 158Q265 147 254 146Q265 145 266 134" />
        <circle cx="301" cy="68" r="4" />
      </g>
    </svg>
  );
}
