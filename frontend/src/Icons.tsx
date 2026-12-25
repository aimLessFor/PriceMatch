const icons = {
  download:"M12 3v12m-5-5 5 5 5-5M4 16v4h16v-4",
  moon: "M20.7 14A9 9 0 0 1 10 3.3 9 9 0 1 0 20.7 14Z",
  sun: "M17 12a5 5 0 1 1-10 0 5 5 0 1 1 10 0ZM12 1v2m0 18v2M1 12h2m18 0h2M4.2 4.2l1.5 1.5M18.3 18.3l1.5 1.5M4.2 19.8l1.5-1.5M18.3 5.7l1.5-1.5",
  next: "m9 6 6 6-6 6",
  arrow: "M4 12h16m-7-7 7 7-7 7",
  lock: "M7 10V7a5 5 0 1 1 10 0v3M5 10h14v11H5zM12 14v3",
  trend: "M3 5v15h18M6 14l5-5 4 3 6-8",
  person: "M16 8a4 4 0 1 1-8 0 4 4 0 1 1 8 0ZM4 21a8 7 0 0 1 16 0",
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
      <rect width="36" height="36" rx="11" fill="#1268fa" />
      <path
        fill="#fff"
        fillRule="evenodd"
        d="M7 11Q7 7 11 7H22Q29 7 29 14Q29 21 22 21H14L7 29ZM20 13a2.1 2.1 0 1 0 4.2 0 2.1 2.1 0 1 0-4.2 0"
      />
      <path d="M14 28 18 24H26L22 28Z" fill="#9cedff" />
    </svg>
  );
}
